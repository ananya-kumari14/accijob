# Operational Runbook — Krikbuzz Live

## Common Incidents & Recovery

- **Simulator stopped:** Check `/api/admin/diagnostics` (`simulator.running`). Restart the single backend/simulator process (`docker compose restart backend`). Sequence numbers persist in MongoDB (`matches.lastSeq`) and never reset.
- **MongoDB connectivity failure:** Verify replica set status (`rs.status()`), check `MONGODB_URI`, and confirm firewall/Atlas IP allowlist. Failed transactions roll back cleanly without phantom balls.
- **Redis connectivity failure (multi-instance):** Live fan-out degrades while MongoDB remains authoritative. Restart Redis and call `reconcile_missed_publications()` or let clients reconnect via `/ws?matchId=demo&since=<lastSeq>`.
- **AI commentary backlog / quota exceeded:** Live scores, WebSockets, and simulator continue unaffected; deliveries show factual fallback commentary (`commentarySource: "fallback"`). Inspect `ai.pendingCommentaryJobs` in `/api/admin/diagnostics`.
- **Prediction settlement stalled:** Restarting the API triggers `PredictionRepository.recover_unsettled_overs("demo")`, idempotently settling/voiding any missed completed or void overs without double-counting points.
- **Health check failing:** Verify `GET /api/health` returns `{"status":"ok"}`. Inspect container logs (credentials are never logged).
- **Rollback:** Redeploy the previous Git image tag without dropping MongoDB collections; all schemas and indexes are additive and restart-safe.
