# Architecture — Krikbuzz Live

## Overview

Krikbuzz Live is a **modular monolith** built with FastAPI (backend), MongoDB via PyMongo Async (database), and React + Vite + TypeScript + Tailwind CSS (frontend). No microservices, Kafka, Kubernetes, Celery, Redux, or Redis are used in Phase 2.

## Phase 2 Component Boundaries

```text
React Frontend (Vite)
  └── AuthContext + Typed API Client (Bearer JWT in sessionStorage)
        │
        ▼ HTTP/JSON
FastAPI Backend (single Uvicorn worker)
  ├── RequestLoggingMiddleware (metadata only; no bodies/tokens/passwords)
  ├── CORS Middleware (configurable via CORS_ORIGINS)
  ├── Exception Handlers (consistent {"error": {"code", "message", "details?"}})
  ├── api/health.py       -> GET /api/health
  ├── api/auth.py         -> POST /api/auth/signup, /login, GET /api/auth/me
  ├── api/deps.py         -> get_current_user, require_fan, require_admin
  ├── services/auth.py    -> signup/login orchestration
  ├── repositories/users.py -> Async MongoDB queries & unique index init
  └── core/
        ├── config.py     -> Pydantic BaseSettings
        ├── database.py   -> AsyncMongoClient lifespan & replica-set check
        ├── security.py   -> Argon2 (via asyncio.to_thread) + PyJWT
        ├── rate_limit.py -> In-memory sliding-window auth rate limiter
        └── seed_admin.py -> Explicit idempotent admin CLI
```

## Authentication & Authorization Flow

1. **Signup (`POST /api/auth/signup`)**: Validates and normalizes input (lowercase trimmed email, trimmed name, min 8-char password). Forces `role="fan"`. Hashes password using Argon2 off the event loop (`asyncio.to_thread`). Inserts into `users`, relying on the unique index on `email` so concurrent duplicates return `409 Conflict`. Returns a signed JWT and public user profile.
2. **Login (`POST /api/auth/login`)**: Normalizes email, checks basic per-client/email sliding-window rate limit, verifies Argon2 password hash off the event loop, and returns a generic `401` on unknown email or wrong password to reduce account enumeration.
3. **Protected Requests (`GET /api/auth/me` and future routes)**: `get_current_user` extracts the Bearer token, validates signature/algorithm/expiration via PyJWT, and loads the user document from MongoDB so the **authoritative current role** is always enforced (never trusting a stale role claim inside the JWT).
4. **Role Guards**: `require_fan` and `require_admin` return `403 Forbidden` when an authenticated user lacks the required role.

## Reserved Modules (Upcoming Phases)

- `backend/app/realtime/` — Phase 4 native WebSockets & reconnect replay.
- `backend/app/workers/` — Durable MongoDB-backed asyncio workers (settlement, AI commentary).
- `frontend/src/features/` — Match centre, predictions, chat, MatchLens AI, Match Pulse.
