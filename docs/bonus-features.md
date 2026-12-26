# Bonus Features & Verification Status (Phase 9)

| Feature | Status | Notes |
| --- | --- | --- |
| **9A — Progressive Web App (PWA)** | Implemented & build-verified | Valid `manifest.webmanifest`, Pavilion SVG icon, versioned `sw.js` caching static shell only (never `/api/`, `/ws`, auth, chat, or AI). Browser install prompt / standalone launch not run in headless env. |
| **9B — Offline Pocket Scorecard** | Implemented & build-verified | Atomic IndexedDB snapshot (`pocketScorecard.ts`) with schema version guard, bounded to 30 recent balls, zero tokens/private data. Falls back to cached snapshot when offline and reconnects via `?since=<cachedSeq>`. |
| **9C — Voice Ask the Match** | Implemented & build-verified | Browser-native Web Speech API (`en-IN`, `hi-IN`, `pa-IN`) with feature detection, explicit click-to-listen, editable transcript before submit, unmount cleanup, and optional `speechSynthesis` Read Aloud. Live mic test not run in headless env. |
| **9D — Wicket Push Notifications** | Partially scaffolded (SW click handler only) | Service worker handles safe same-origin `notificationclick`. Full VAPID Web Push subscription storage & sender are deferred until VAPID keys and push egress policy are configured. |
| **9E — Redis Pub/Sub & Two-Instance Scaling** | Blueprint & adapter scaffold | `RedisEventDistributor` interface (`app/realtime/redis_bus.py`) and `docker-compose.multi.yml` (MongoDB `rs0` + Redis + dedicated simulator + `api-a` + `api-b`). Live two-instance Redis run was not executed in this environment (single-instance 10/50/100-client WS tests were executed and verified in Phase 4). |
| **9F — Admin Match Control Diagnostics** | Implemented & integration-tested | `GET /api/admin/diagnostics` (strictly `require_admin`, zero secret/PII leaks) and `/admin/control` React dashboard displaying real measured process-local and DB counts. |
| **G2 — The Innings in 3** | Implemented & integration-tested | Persistent idempotent 3-highlight innings summaries (`GET /api/matches/{id}/summaries`) with `AI Summary` vs `Deterministic Fallback` labeling. |

## Security Notes
- `sw.js` explicitly bypasses `/api/` and `/ws` so live scores and authenticated responses are never cached by the service worker.
- `pocketScorecard.ts` stores public match state only (no JWTs, emails, passwords, or private picks).
- `GET /api/admin/diagnostics` enforces server-side `require_admin` (`401`/`403`) and never leaks connection strings, secrets, or PII.
