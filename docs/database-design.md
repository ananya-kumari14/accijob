# Database Design (Phase 3)

- **Database:** `krikbuzz` (MongoDB replica set required for multi-document transactions).

## Collections

### `users` (Phase 2)
- `_id`, `name`, `email`, `passwordHash`, `role`, `createdAt`
- Index: `uniq_users_email` (unique ascending on `email`)

### `matches`
Authoritative current match snapshot (`_id: "demo"`):
- `cycleId`, `isSimulated`, `teamA`, `teamB`, `battingTeam`, `bowlingTeam`, `innings`, `runs`, `wickets`, `legalBalls`, `lastSeq`, `maxOvers`, `target`, `isFreeHit`, `strikerId`, `nonStrikerId`, `nextBatterIndex`, `bowlerId`, `playerStats` (bounded to current cycle), `inningsHistory` (bounded to completed innings of current cycle), `lastResult`, `status`, `version`, `updatedAt`.

### `balls`
Immutable ball-by-ball history (never deleted across cycles or restarts):
- `_id`, `matchId`, `cycleId`, `seq`, `innings`, `over`, `legalBallsBefore`, `batterId`, `bowlerId`, `runsOffBat`, `extraRuns`, `extraType`, `totalRuns`, `isLegal`, `isWicket`, `dismissalType`, `dismissedPlayerId`, `scoreAfter`, `commentary`, `commentaryStatus` (`"template"`), `createdAt`.
- Indexes:
  - `uniq_balls_match_seq` (unique on `{ matchId: 1, seq: 1 }`)
  - `idx_balls_match_cycle_innings_over` (on `{ matchId: 1, cycleId: 1, innings: 1, over: 1 }`)

### `overs`
Over lifecycle guard for future atomic predictions:
- `matchId`, `cycleId`, `innings`, `over`, `status` (`open | locked | completed | void`), `legalBalls`, `totalRuns`, `firstSeq`, `lastSeq`, `version`, `settledAt`.
- Index: `uniq_overs_match_cycle_innings_over` (unique on `{ matchId: 1, cycleId: 1, innings: 1, over: 1 }`).

### `jobs`
Minimal transactional outbox table prepared for Phases 4 & 7:
- `type`, `eventKey`, `payload`, `status`, `attempts`, `nextAttemptAt`, `leaseUntil`, `createdAt`.
- Indexes:
  - `uniq_jobs_event_key` (unique on `{ eventKey: 1 }`)
  - `idx_jobs_status_next_attempt` (on `{ status: 1, nextAttemptAt: 1 }`)

## Why Transactions + Unique Indexes Are Necessary

Without transactions, a failure between inserting into `balls` and updating `matches` would cause the scoreboard and ball history to diverge permanently. Without the unique `(matchId, seq)` index and optimistic version check, concurrent writers across processes could allocate duplicate sequence numbers. Together, they guarantee atomic, gap-free, strictly monotonic commits.
