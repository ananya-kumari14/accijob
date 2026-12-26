# Realtime Architecture & Scalability Analysis (Phase 4)

## Native WebSocket Contract

Endpoint: `/ws?matchId=<id>&since=<seq>` (public, native WebSockets — no Socket.IO).

### Ball Message Envelope
```json
{
  "type": "ball",
  "seq": 105,
  "matchId": "demo",
  "cycleId": 1,
  "innings": 1,
  "over": 17,
  "legalBallsBefore": 102,
  "batterId": "ind_4",
  "bowlerId": "aus_9",
  "runsOffBat": 4,
  "extraRuns": 0,
  "extraType": null,
  "totalRuns": 4,
  "isLegal": true,
  "isWicket": false,
  "dismissalType": null,
  "dismissedPlayerId": null,
  "scoreAfter": {
    "cycleId": 1,
    "innings": 1,
    "battingTeam": "IND",
    "bowlingTeam": "AUS",
    "runs": 148,
    "wickets": 4,
    "legalBalls": 103,
    "overs": "17.1",
    "runRate": 8.62,
    "target": null
  },
  "commentary": "FOUR! D. Rao punches D. Price to the boundary.",
  "commentaryStatus": "template",
  "createdAt": "2026-12-26T15:34:25.123456+00:00",
  "serverDispatchedAt": "2026-12-26T15:34:25.125100+00:00"
}
```

### Non-Ball Control Messages
Control messages never use `type: "ball"` and never contain a top-level `seq`:
- `{"type":"replay_complete","matchId":"demo","replayedCount":4,"lastSeq":105,"mode":"live"}`
- `{"type":"error","code":"MATCH_NOT_FOUND","message":"Match 'x' not found."}`

## Race-Condition-Safe Reconnect Replay Protocol

```mermaid
sequenceDiagram
    participant C as Client (lastApplied=100)
    participant WS as /ws & WebSocketHub
    participant DB as MongoDB (demo)
    participant SIM as Simulator

    C->>WS: Connect /ws?matchId=demo&since=100
    WS->>WS: register() in mode="replaying", create replay_buffer
    WS->>DB: get_balls_since("demo", 100)
    Note over SIM,WS: seq=103 commits during DB read!
    SIM->>DB: commit seq=103
    SIM->>WS: broadcast_ball_doc(seq=103)
    WS->>WS: mode=="replaying" -> append seq=103 to replay_buffer
    DB-->>WS: watermark=102, returns [101, 102]
    WS->>C: enqueue [101, 102] (last_sent_seq=102)
    Note over WS: Synchronous drain + flip (ZERO awaits!)
    WS->>C: drain buffer -> enqueue seq=103 (dedup <= last_sent_seq)
    WS->>WS: mode="live", last_sent_seq=103
    WS->>C: enqueue replay_complete (replayedCount=3, lastSeq=103)
    SIM->>DB: commit seq=104
    SIM->>WS: broadcast_ball_doc(seq=104)
    WS->>C: enqueue seq=104 (live mode)
```

### Edge-Case Guarantees
- **Ball arrives during DB replay:** Buffered in `replay_buffer` because registration happens *before* capturing the DB watermark.
- **Multiple balls arrive during replay:** Buffered in order, sorted by `seq`, deduplicated against `last_sent_seq`, then drained synchronously.
- **Ball appears in both DB and buffer:** Dropped silently by `if seq <= conn.last_sent_seq: continue`.
- **Client disconnects during replay:** `finally: await hub.unregister(conn)` removes connection and cancels writer task cleanly.
- **Server restart:** Clients retain `lastAppliedSeq`, reconnect with `?since=<lastAppliedSeq>`, and replay from MongoDB.
- **Duplicate event publication:** Ignored by both server (`seq <= last_sent_seq`) and client (`seq <= lastSeqRef.current`).
- **No missed deliveries / future cursor:** `get_balls_since` returns `[]`; client receives `replay_complete` with `replayedCount: 0` and enters `live` mode.

## Delivery Guarantees

The system provides **at-least-once durable storage in MongoDB**, **ordered replay recovery**, and **effectively-once application** on clients via sequence-based deduplication. It does **not** claim exactly-once raw network delivery.

## Horizontal Scaling Plan (Future Phase 10)

- **One active ball producer** (leader-elected or dedicated simulator process).
- **MongoDB** remains the durable authoritative history for replay and gap recovery.
- **Redis pub/sub** distributes newly committed balls across stateless FastAPI/Uvicorn instances.
- Each backend instance keeps its own local `WebSocketHub`.
- **Why Redis pub/sub alone is insufficient:** Redis pub/sub is fire-and-forget. If a subscriber disconnects or restarts during a publish, those messages are lost permanently. MongoDB replay (`?since=<seq>`) closes that gap.

## 100,000 Concurrent Fans — Bottleneck & Theoretical Estimate

Assuming **100,000 concurrent connections**, **1 KB JSON event every 3 seconds**:

| Metric | Theoretical Estimate (100k fans) |
| --- | --- |
| Aggregate event egress | `100,000 × 1 KB / 3 s ≈ 33.3 MB/s` (~**267 Mbps** sustained, plus TCP/TLS overhead ~300–350 Mbps) |
| Peak burst (if all pushed inside 100 ms) | `~1 GB/s` (~**8 Gbps**) |
| Per-connection memory (OS TCP buffers + Python asyncio task/queue ~64–128 KB) | `~6.4 – 12.8 GB` RAM |
| OS file descriptors (`ulimit -n`) | `≥ 120,000` (needs `nofile` & ephemeral port tuning) |
| Mass reconnect spike (50k reconnects in 5 s) | `10,000` MongoDB replay queries/sec — would overwhelm a single replica set without caching/CDN |

### Measured Single-Instance Local Benchmarks (Phase 4)
See `docs/benchmarks/ws_load_{10,50,100}.json` (single Mac host, Uvicorn `--workers 1`, MongoDB `rs0`, `1.0s` simulator interval, 20% reconnecting clients):
- **10 clients:** `80/80` received, `0` missing/dup/OOO, max latency `2.28ms`.
- **50 clients:** `500/500` received, `0` missing/dup/OOO, max latency `7.58ms`.
- **100 clients:** `1000/1000` received, `0` missing/dup/OOO, max latency `10.75ms`.

### Smallest Changes to Scale Beyond One Instance
1. **Redis pub/sub** fan-out across 5–10 FastAPI/Go/Node WebSocket edge nodes (or managed pub/sub).
2. **Read-through cache** (Redis sorted set / ring buffer of the last ~200 balls per match) to absorb mass reconnect storms before hitting MongoDB.
3. **Load balancer with WebSocket upgrades & jittered client backoff** (already implemented in `useMatchWebSocket.ts`).
