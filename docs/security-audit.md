# Security Audit Summary (Phase 10)

## Verified Controls
- **Passwords & JWT:** Argon2id hashing off the event loop (`asyncio.to_thread`); explicit `HS256` JWT validation with `sub`, `iat`, `exp`; authoritative role fetched from MongoDB on every protected request.
- **RBAC:** Public signup forces `role="fan"`. `POST /api/matches/{id}/simulate` and `GET /api/admin/diagnostics` enforce `require_admin` (`401` unauth, `403` fan).
- **Predictions:** Shared `overs` document atomic write guard + unique `(userId, matchId, cycleId, innings, over)` index prevent duplicates and post-lock writes.
- **Chat & Moderation:** Atomic single-document MongoDB sliding-window rate limiter (`5/10s` globally across matches); charged before AI moderation; fail-closed (`503`) on provider outage; abusive/injection blocked (`422`), never persisted or broadcast; plain-text React rendering (zero `dangerouslySetInnerHTML`).
- **MatchLens AI:** Read-only allowlisted deterministic tools; zero LLM-generated MongoDB queries or Python code execution; prompt-injection & secret probes explicitly refused.
- **Service Worker & Offline Cache:** `sw.js` excludes `/api/` and `/ws`; IndexedDB `pocketScorecard.ts` stores public match state only (zero tokens/PII).

## Residual Risks
- `sessionStorage` JWT storage reduces persistence vs. `localStorage`, though `HttpOnly; Secure; SameSite` cookies remain preferable for same-site production hosting.
- Auth rate limiter is in-memory (single worker); move to Redis/MongoDB in multi-instance deployments.
- WebSocket `Origin` allowlist should be tightened explicitly for production domains.
- Live Gemini moderation efficacy against novel adversarial phrasing cannot be verified until `GEMINI_API_KEY` is configured.
