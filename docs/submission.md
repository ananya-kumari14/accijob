# Submission Summary — Krikbuzz Live

- **Project:** Krikbuzz Live — *Never Miss a Ball*
- **Description:** Mobile-first, real-time cricket match centre with persistent ball-by-ball replay, atomic over predictions, live leaderboard, moderated fan chat, and grounded AI features.
- **GitHub Repository:** `[PENDING — add repository URL]`
- **Public Application URL:** `[PENDING — deploy using backend/Dockerfile & frontend/Dockerfile]`
- **Public API URL:** `[PENDING — same-origin via frontend/nginx.conf or separate backend URL]`
- **Demo Video URL:** `[PENDING — record using docs/demo-script.md]`

## Technology Stack
React 19, Vite, TypeScript, Tailwind CSS · Python 3.12+, FastAPI, Uvicorn · MongoDB 7+ Replica Set (PyMongo Async) · Native WebSockets · Gemini REST adapter · Docker.

## Verified Features
- **M1 Auth & RBAC:** Argon2id hashing, signed JWT, authoritative DB role check, fan/admin separation, idempotent admin seed CLI.
- **M2 Cricket Engine & Always-Live Simulator:** Pure T20 scoring engine (`demo` match ID, rolling `cycleId`, non-resetting `seq`, 2.5s monotonic interval, max 2.5012s measured).
- **M3 Native WebSockets & Ordered Replay:** `/ws?matchId=demo&since=<seq>`, race-condition-safe buffer+watermark replay, bounded per-client queues, slow-client isolation.
- **M4 Atomic Predictions & Leaderboard:** Shared `overs` document write guard, cycle-aware unique index, idempotent settlement, derived aggregation leaderboard, community sentiment revealed post-lock.
- **M5 Fan Chat & Moderation:** Atomic 5/10s global MongoDB sliding-window rate limiter, fail-closed AI moderation adapter, prompt-injection safeguards, cursor pagination, **The Fan Stand** UI.
- **M6 Grounded AI:** Persistent `ai_jobs` commentary worker with factual validator & fallback, **MatchLens AI** `POST /api/matches/:id/ask` with verified `asOfSeq` evidence, 3-highlight **Innings in 3** summaries.
- **M7 UX & Bonus:** **Digital Cricket Pavilion** design system, mobile bottom tabs, PWA manifest & scoped `sw.js`, IndexedDB **Pocket Scorecard**, Voice Ask the Match, admin-only **Match Control** (`/admin/control`).

## Evidence
- **109/109 backend pytest tests passed** against real MongoDB replica set `rs0` in `7.46s`.
- **10/50/100-client live WebSocket load tests** (single host): `0` missing, `0` duplicate, `0` out-of-order, `100%` reconnect recovery, **max latency `7.58ms` (50 clients) / `10.75ms` (100 clients)**.
- **40/40 AI grounding & adversarial evaluation cases passed**.
- **Frontend production build passed** (`dist/assets/index-*.js` ~`102.45 kB` gzip).

## Honest Limitations
- No public cloud URL is deployed yet (awaiting hosting account & credentials).
- Live Gemini API calls require setting `GEMINI_API_KEY` in production `.env`.
- Two-instance Redis scaling (`docker-compose.multi.yml`) is scaffolded but not executed live in this environment.
- Full VAPID Web Push sender is deferred (SW click handler scaffolded).
