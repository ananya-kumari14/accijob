# Architectural & Security Decisions (Phase 2)

1. **Authoritative Role Lookup in MongoDB**
   - JWTs contain only `sub` (user ID), `iat`, and `exp`. They do **not** embed `role`.
   - Every protected request loads the user from MongoDB to get the authoritative `role`. This prevents stale privilege claims if a user's role changes or an account is removed.

2. **Argon2 Off the Event Loop**
   - Argon2id password hashing is intentionally CPU/memory intensive. Both hashing and verification run via `asyncio.to_thread(...)` so FastAPI's event loop stays responsive under concurrent logins.

3. **Client Token Storage (`sessionStorage`)**
   - The frontend stores the JWT in `sessionStorage` and sends it in the `Authorization: Bearer <token>` header.
   - Tokens are never placed in URLs, query parameters, or logs.
   - *Trade-off:* `sessionStorage` limits exposure to the current tab session and clears when the tab closes, while still surviving refreshes for session restoration. An `HttpOnly; Secure; SameSite` cookie would provide stronger XSS protection for a same-site production deployment.

4. **Database-Enforced Uniqueness**
   - Duplicate email checks rely on the unique MongoDB index on normalized `email` rather than check-then-insert logic, preventing concurrent race conditions (`AUTH-16`).

5. **In-Memory Auth Rate Limiter**
   - Phase 2 uses a lightweight sliding-window rate limiter in memory (single Uvicorn worker). It will be upgraded to Redis in Phase 10 for horizontal scaling.

6. **Explicit Admin Seed CLI**
   - There is no public endpoint for admin creation. `python -m app.core.seed_admin` reads credentials from environment variables, is idempotent, and refuses to silently promote an existing fan account.

## Phase 3 Decisions

7. **Permanent `demo` Match ID with Rolling `cycleId` and Monotonic `seq`**
   - When innings 2 ends, the match resets score/wickets/player stats for `cycleId + 1` while keeping `_id="demo"`, `lastSeq`, and all historical `balls`/`overs` documents intact.

8. **Pure Cricket Engine Separation**
   - All cricket math and transition invariants live in `app/services/cricket_engine.py` with zero FastAPI or MongoDB imports, making all 25 scoring rules deterministically unit-testable.

9. **Outbox Disabled Until Consumers Exist**
   - `commit_next_ball(..., outbox_enabled=False)` supports writing durable `jobs` atomically, but defaults to `False` in Phase 3 to avoid accumulating unconsumed job documents before Phase 4/7 workers are enabled.

10. **Honest Temporary Polling**
    - The frontend uses sequential ~3s REST polling (`useMatchPolling`) labeled explicitly as polling until Phase 4 replaces it with WebSockets.
