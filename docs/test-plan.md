# Test Plan (Phase 2)

| ID | Description | Type | Test Location |
| --- | --- | --- | --- |
| AUTH-01 | `GET /api/health` returns exact `{"status":"ok"}` | Integration | `backend/tests/integration/test_auth.py` |
| AUTH-02 | Valid signup returns token and public user | Integration | `backend/tests/integration/test_auth.py` |
| AUTH-03 | Registered user persisted in MongoDB | Integration | `backend/tests/integration/test_auth.py` |
| AUTH-04 | Stored password hashed with Argon2 and never returned | Integration | `backend/tests/integration/test_auth.py` |
| AUTH-05 | Duplicate registration returns HTTP 409 | Integration | `backend/tests/integration/test_auth.py` |
| AUTH-06 | Email normalization prevents case-sensitive duplicates | Integration | `backend/tests/integration/test_auth.py` |
| AUTH-07 | Valid login succeeds | Integration | `backend/tests/integration/test_auth.py` |
| AUTH-08 | Incorrect password returns HTTP 401 | Integration | `backend/tests/integration/test_auth.py` |
| AUTH-09 | Unknown account returns generic 401 error | Integration | `backend/tests/integration/test_auth.py` |
| AUTH-10 | Protected endpoint rejects missing token | Integration | `backend/tests/integration/test_auth.py` |
| AUTH-11 | Protected endpoint rejects expired token | Integration | `backend/tests/integration/test_auth.py` |
| AUTH-12 | Protected endpoint rejects tampered token | Integration | `backend/tests/integration/test_auth.py` |
| AUTH-13 | Public signup cannot create an admin | Integration | `backend/tests/integration/test_auth.py` |
| AUTH-14 | Fan cannot access admin-only route (403) | Integration | `backend/tests/integration/test_auth.py` |
| AUTH-15 | Admin authorization succeeds with valid admin | Integration | `backend/tests/integration/test_auth.py` |
| AUTH-16 | Concurrent duplicate signups create exactly one user | Integration | `backend/tests/integration/test_auth.py` |
| AUTH-17 | Admin seed is idempotent and refuses fan promotion | Integration | `backend/tests/integration/test_auth.py` |
| AUTH-18 | Malformed signup input rejected with 422 | Integration | `backend/tests/integration/test_auth.py` |
| AUTH-19 | Frontend signup/login communicate with real API | Manual / Browser | Verified against running backend + MongoDB |
| AUTH-20 | Auth flow works on mobile and desktop viewports | Manual / Browser | Verified visually at 390px and 1280px+ |

## Phase 3 Tests

- **Unit (`backend/tests/unit/test_cricket_engine.py`)**: `SCORE-01` through `SCORE-25` (dot, single, 4, 6, wide, no-ball + free hit, bye, leg-bye, over completion, 8-ball over with 2 illegals, 27-ball overs/RR math, wicket + bowler credit, 10th wicket, 20th over, chase, tie, innings transition, cycle transition, zero-legal-ball safe RR, distinct batters, max 4 overs/bowler, extras consistency, invalid outcome rejection, final delivery `scoreAfter` retention).
- **Integration (`backend/tests/integration/test_match_db_and_api.py`)**: `DB-01` through `DB-15`, `API-01` through `API-11`, and `SIM-01`/`SIM-03`/`SIM-04` against a real MongoDB replica set (`rs0`).
- **Timing Benchmark (`SIM-02`)**: Live 2.5s simulator observation run measuring min/avg/max actual delivery intervals.
