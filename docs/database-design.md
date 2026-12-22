# Database Design (Phase 2)

- **Database name:** `krikbuzz` (configured via `MONGODB_DB_NAME`).
- **Driver:** PyMongo Async (`AsyncMongoClient`).
- **Topology requirement:** Replica set (MongoDB Atlas or local `rs0`) to support multi-document transactions in Phases 3–5. On startup, `DatabaseManager.connect` inspects the `hello` command and logs a warning if transactions are not supported.

## Active Collection in Phase 2: `users`

| Field | Type | Notes |
| --- | --- | --- |
| `_id` | `ObjectId` | Primary key, serialized to string `id` in API responses. |
| `name` | `string` | Trimmed display name (1–80 chars). |
| `email` | `string` | Normalized (`strip().lower()`). |
| `passwordHash` | `string` | Argon2 hash (`$argon2id$...`). Never returned in API responses. |
| `role` | `string` | `"fan"` or `"admin"`. Public signup always writes `"fan"`. |
| `createdAt` | `UTC datetime` | Set at insertion time. |

### Indexes

- `uniq_users_email`: unique ascending index on `{ email: 1 }`. Created idempotently during FastAPI lifespan startup via `UserRepository.ensure_indexes()`.

## Planned Collections (Not Created Yet)

Future phases will introduce `matches`, `balls`, `predictions`, `overs`, `chat_messages`, and `jobs`.
