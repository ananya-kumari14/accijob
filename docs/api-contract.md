# API Contract (Phase 2)

All error responses follow a consistent JSON structure:

```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-readable error message.",
    "details": []
  }
}
```

## `GET /api/health`

Returns HTTP `200` with exact payload:

```json
{"status": "ok"}
```

## `POST /api/auth/signup`

Creates a new `fan` user. Any client-supplied `role` field is ignored.

**Request:**
```json
{
  "email": "fan@example.com",
  "password": "ExamplePassword123",
  "name": "Ananya"
}
```

**Success (`201 Created`):**
```json
{
  "token": "signed-jwt-token",
  "user": {
    "id": "6767...",
    "email": "fan@example.com",
    "name": "Ananya",
    "role": "fan"
  }
}
```

**Errors:**
- `409 Conflict` — Email already registered (including case/whitespace duplicates and concurrent races).
- `422 Unprocessable Entity` — Invalid email, blank name, password < 8 chars, or missing fields.
- `429 Too Many Requests` — Auth rate limit exceeded.

## `POST /api/auth/login`

**Request:**
```json
{
  "email": "fan@example.com",
  "password": "ExamplePassword123"
}
```

**Success (`200 OK`):** Same `{ token, user }` payload as signup.

**Errors:**
- `401 Unauthorized` — Generic `"Invalid email or password."` for both unknown account and wrong password.
- `422 Unprocessable Entity` — Malformed request payload.
- `429 Too Many Requests` — Auth rate limit exceeded.

## `GET /api/auth/me`

Requires `Authorization: Bearer <token>`.

**Success (`200 OK`):**
```json
{
  "id": "6767...",
  "email": "fan@example.com",
  "name": "Ananya",
  "role": "fan"
}
```

**Errors:**
- `401 Unauthorized` — Missing, malformed, expired, tampered token, or deleted user.
