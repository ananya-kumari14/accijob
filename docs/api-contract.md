# API Contract (Phases 2–3)

## Phase 2 Endpoints (Preserved)
- `GET /api/health` -> `{"status":"ok"}`
- `POST /api/auth/signup` -> `201` `{ token, user }`
- `POST /api/auth/login` -> `200` `{ token, user }`
- `GET /api/auth/me` -> `200` `user` (Bearer JWT required)

## Phase 3 Match Endpoints

### `GET /api/matches` (Public)
Returns `{"matches": [...]}` containing `demo` with:
`id`, `cycleId`, `status`, `isSimulated`, `teamA`, `teamB`, `battingTeam`, `bowlingTeam`, `innings`, `maxOvers`, `isFreeHit`, `score` (`runs`, `wickets`, `overs`, `legalBalls`, `runRate`), `lastSeq`, `striker`, `nonStriker`, `bowler`, `lastResult`, `updatedAt`, and during innings 2: `target` and `chase` (`target`, `remainingRuns`, `remainingBalls`, `requiredRunRate`).

### `GET /api/matches/{id}/balls?since={seq}` (Public)
- Defaults `since` to `0`.
- Captures the authoritative upper `watermark = match.lastSeq` at request start.
- Returns `{"balls": [...]}` containing every committed delivery with `since < seq <= watermark` in ascending `seq` order.
- Future cursor (`since >= watermark`) returns `{"balls": []}`.
- Negative or malformed `since` returns `422`.
- Unknown `matchId` returns `404`.

### `GET /api/matches/{id}/scorecard` (Public)
Returns match identity, cycle, innings scores, batting & bowling statistics, extras breakdown, current partnership, chase info, current innings `overs`, `lastResult`, and `lastSeq`. Returns `404` for unknown match.

### `POST /api/matches/{id}/simulate` (Admin Only)
- Missing/invalid token -> `401 Unauthorized`.
- Valid `fan` token -> `403 Forbidden`.
- Unknown match -> `404 Not Found`.
- Valid `admin` token -> `200 OK` with `{ seq, delivery, match }`. Uses the exact same lock and MongoDB transaction as the background simulator.
