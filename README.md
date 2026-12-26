# Krikbuzz Live — Never Miss a Ball

A mobile-first, real-time cricket match centre built as a modular monolith.

**Current status:** All Phases (2–11) implemented and locally verified (**109/109 backend pytest tests**, **50/100-client WS benchmarks**, **production Dockerfiles & Nginx proxy**, and full submission docs). See [docs/submission.md](docs/submission.md) for the evaluator summary.

## Tech Stack

- **Frontend:** React, Vite, TypeScript, Tailwind CSS
- **Backend:** Python 3.12+, FastAPI, Uvicorn
- **Database:** MongoDB Atlas (or local replica set) using PyMongo Async
- **Validation:** Pydantic v2
- **Auth:** PyJWT + Argon2 (`argon2-cffi`)
- **Testing:** Pytest, HTTPX

## Project Structure

```text
krikbuzz-live/
├── backend/
│   ├── app/
│   │   ├── api/          # FastAPI routers & auth/RBAC dependencies
│   │   ├── core/         # Config, MongoDB manager, security, logging, errors, admin seed
│   │   ├── models/       # Role enums & collection constants
│   │   ├── schemas/      # Pydantic request/response schemas
│   │   ├── repositories/ # Async MongoDB access (users)
│   │   ├── services/     # Domain logic (auth)
│   │   ├── realtime/     # Reserved for Phase 4 (WebSockets)
│   │   ├── workers/      # Reserved for later phases (async jobs)
│   │   └── main.py       # App factory & lifespan
│   ├── tests/
│   │   ├── unit/
│   │   └── integration/
│   ├── pytest.ini
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/   # Navbar, Logo, ProtectedRoute
│   │   ├── context/      # AuthContext
│   │   ├── features/     # Reserved for Phases 3–8
│   │   ├── hooks/        # useAuth
│   │   ├── pages/        # Landing, Login, Signup, Dashboard
│   │   ├── services/     # Typed API client
│   │   └── types/        # TypeScript contracts
│   ├── .env.example
│   ├── package.json
│   └── vite.config.ts
├── docs/
│   ├── architecture.md
│   ├── api-contract.md
│   ├── database-design.md
│   ├── decisions.md
│   └── test-plan.md
├── docker-compose.yml
├── .env.example
└── README.md
```

## Setup & Execution Commands

### 1. Environment Variables

**macOS / Linux:**
```bash
cp .env.example .env
cp frontend/.env.example frontend/.env
```

**Windows PowerShell:**
```powershell
Copy-Item .env.example .env
Copy-Item frontend/.env.example frontend/.env
```

Update `JWT_SECRET`, `MONGODB_URI`, and (when seeding) `ADMIN_EMAIL`, `ADMIN_NAME`, and `ADMIN_PASSWORD` in `.env`. Never commit `.env`.

### 2. MongoDB (Replica Set Required)

Future phases require multi-document transactions. Use either:

- **MongoDB Atlas** (replica set by default): set `MONGODB_URI` to your `mongodb+srv://...` connection string.
- **Local Docker Compose replica set:**
  ```bash
  docker compose up -d
  ```
  Use `MONGODB_URI=mongodb://127.0.0.1:27017/?replicaSet=rs0`.

### 3. Backend Setup & Run

**macOS / Linux:**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

**Windows PowerShell:**
```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

OpenAPI docs are available at `http://localhost:8000/docs`.

### 4. Create the Admin Account (Explicit CLI)

There is no public endpoint to create admins. Run with `ADMIN_EMAIL`, `ADMIN_NAME`, and `ADMIN_PASSWORD` set in `.env` or your shell environment:

**macOS / Linux:**
```bash
cd backend
source .venv/bin/activate
python -m app.core.seed_admin
```

**Windows PowerShell:**
```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m app.core.seed_admin
```

The command is idempotent and refuses to silently promote an existing `fan` account.

### 5. Frontend Setup & Run

**macOS / Linux / Windows PowerShell:**
```bash
cd frontend
npm install
npm run dev
```

Frontend runs at `http://localhost:5173`.

### 6. Running Tests

Ensure a MongoDB instance is reachable (default `mongodb://127.0.0.1:27017/?replicaSet=rs0`, override via `TEST_MONGODB_URI`). Tests use a unique temporary database (`krikbuzz_test_<random>`) and drop it on teardown.

**macOS / Linux:**
```bash
cd backend
source .venv/bin/activate
pytest -v
```

**Windows PowerShell:**
```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pytest -v
```

Frontend typecheck & production build:
```bash
cd frontend
npm run lint
npm run build
```

## Documentation

- [Submission Summary](docs/submission.md)
- [Architecture](docs/architecture.md)
- [Realtime Architecture & 100k Scaling](docs/realtime-architecture.md)
- [API Contract](docs/api-contract.md)
- [Database Design](docs/database-design.md)
- [Design Decisions](docs/decisions.md)
- [Performance Report](docs/performance-report.md)
- [AI Grounding Evaluation](docs/ai-evaluation.md)
- [Security Audit](docs/security-audit.md)
- [Quality Report](docs/quality-report.md)
- [Defect Register](docs/defect-register.md)
- [Bonus Features Status](docs/bonus-features.md)
- [Demo Script](docs/demo-script.md)
- [Operational Runbook](docs/runbook.md)
- [AI-Assisted Development Disclosure](docs/ai-usage.md)
- [Test Plan](docs/test-plan.md)
