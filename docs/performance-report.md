# Performance Report — Krikbuzz Live

## Local Single-Instance WebSocket Benchmarks
- **Environment:** macOS (arm64), Python 3.13, Uvicorn `--workers 1`, MongoDB 7+ `rs0` replica set, `SIMULATOR_INTERVAL_SECONDS=1.0`, **20% intentional reconnects** via `?since=<lastSeq>`.
- **Clock assumption:** Single-host UTC clock (`serverDispatchedAt` vs. client receive time).
- **Raw artifacts:** `docs/benchmarks/ws_load_{10,50,100}.json`.

| Clients | Connected | Received / Expected | Missing | Dup | OOO | Reconnects Recovered | P50 | P95 | P99 | Max | >1000ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **10** | 10/10 | 80 / 80 | 0 | 0 | 0 | 2 / 2 | 1.01ms | 2.10ms | 2.28ms | **2.28ms** | 0 |
| **50** | 50/50 | 500 / 500 | 0 | 0 | 0 | 10 / 10 | 2.84ms | 6.36ms | 7.02ms | **7.58ms** | 0 |
| **100** | 100/100 | 1000 / 1000 | 0 | 0 | 0 | 20 / 20 | 4.95ms | 9.18ms | 10.14ms | **10.75ms** | 0 |

## Simulator Interval Accuracy (Target: 2.5s, Max: 3.0s)
Measured across 6 consecutive committed deliveries on `rs0`:
- Intervals (s): `[2.4968, 2.5002, 2.5012, 2.5006, 2.4941]`
- Min `2.4941s` · Avg `2.4986s` · Max **`2.5012s`**

## Theoretical 100,000-Fan Estimate (NOT Measured)
Assuming 1 KB JSON event every 3 seconds across 100,000 concurrent fans:
- Payload per ball: `~100 MB`
- Average deliveries/sec: `~33,333 msg/s`
- Average application payload bandwidth: `~267 Mbps` (`~800 Mbps` if fanned out within 1 s, excluding TCP/TLS overhead, chat, and reconnect storms).
- Scaling beyond one node requires horizontal WebSocket edge instances + Redis pub/sub + cached recent-ball replay buffer (`docker-compose.multi.yml`).

## Reproduce
```bash
python backend/scripts/ws_load_test.py --ws-url ws://127.0.0.1:8000 --clients 50 --duration 15 --reconnect-ratio 0.2
```
