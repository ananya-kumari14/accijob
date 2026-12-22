# Architecture — Krikbuzz Live (Phase 3)

## Overview

Krikbuzz Live is a **modular monolith** built with FastAPI (backend), MongoDB via PyMongo Async (database), and React + Vite + TypeScript + Tailwind CSS (frontend).

## Phase 3 Components

```text
React Frontend (/match public, /dashboard authenticated)
  └── useMatchPolling (sequential ~3s REST polling, incremental ?since=seq)
        │
        ▼ HTTP/JSON
FastAPI Backend (SINGLE Uvicorn worker)
  ├── api/health.py        -> GET /api/health
  ├── api/auth.py          -> POST /api/auth/signup, /login, GET /api/auth/me
  ├── api/matches.py       -> GET /api/matches, /balls, /scorecard, POST /simulate (admin)
  ├── services/
  │     ├── auth.py        -> Signup & login orchestration
  │     ├── cricket_engine.py -> Pure deterministic T20 scoring rules
  │     └── simulator.py   -> Managed asyncio loop + per-match asyncio.Lock
  └── repositories/
        ├── users.py       -> Unique email index & user persistence
        └── matches.py     -> Multi-document transactions for ball commits & over lifecycle
```

## Cricket Rules & Simplifications

- Simulated T20 (`India` vs `Australia`, fixed fictional 11-player rosters, `isSimulated: true`).
- Weighted outcome probabilities (`dot` 30%, `single` 32%, `two` 8%, `three` 1.5%, `four` 11.5%, `six` 5.5%, `wide` 3%, `noball` 1.5%, `bye` 1%, `legbye` 1.5%, `wicket` 4.5%).
- Free-hit rule: no-ball sets `isFreeHit=true` until the next legal delivery; during a free hit, only `run_out` dismissals are allowed.
- Supported dismissals: `caught`, `bowled`, `lbw` (credited to bowler) and `run_out` (not credited to bowler).
- Ties are recorded as `"tie"` with no super over.
- No artificial innings break; simulator keeps delivering at the target 2.5s cadence.
- Bowler rotation caps every bowler at 4 overs (or `min(4, maxOvers)`) per innings and avoids consecutive overs by the same bowler.

## Single-Worker Simulator & Lock Discipline

- `MatchSimulator` starts once inside FastAPI `lifespan` when `SIMULATOR_ENABLED=true` and cancels cleanly on shutdown.
- Run Uvicorn with `--workers 1` so only one automatic simulator runs.
- An `asyncio.Lock` serializes local automatic and manual `POST /api/matches/{id}/simulate` calls.
- **Why an `asyncio.Lock` alone is insufficient:** across multiple backend instances, each process has its own lock. Global correctness is therefore enforced at the database layer using MongoDB multi-document transactions, optimistic `version` checks on `matches`, and the unique `(matchId, seq)` index on `balls`.

## Transactional Event Outbox

- `MatchRepository.enqueue_outbox_job` writes idempotent `jobs` documents (`eventKey` unique index) inside the ball-commit transaction.
- In Phase 3, `outbox_enabled` defaults to `False` so unconsumed jobs do not accumulate indefinitely before Phase 4 (WebSocket dispatch) and Phase 7 (AI commentary workers) enable consumers.

## Temporary REST Polling vs. Future WebSockets

- `frontend/src/hooks/useMatchPolling.ts` polls sequentially every 3 seconds with zero overlapping requests and incremental `?since={lastSeq}` fetches.
- In Phase 4, this hook will be replaced by a native WebSocket hook connecting to `/ws?matchId=demo&since={lastSeq}` with catch-up buffering and deduplication.
