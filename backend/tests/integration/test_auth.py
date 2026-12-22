import asyncio
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from httpx import AsyncClient

from app.core.config import Settings
from app.core.seed_admin import seed_admin
from app.models.user import UserRole
from app.repositories.users import UserRepository
from app.services.auth import GENERIC_AUTH_ERROR


# AUTH-01: Health endpoint returns exact required response.
async def test_auth_01_health_exact_payload(client: AsyncClient) -> None:
    response = await client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


# AUTH-02: Valid signup returns token and user.
async def test_auth_02_valid_signup(client: AsyncClient) -> None:
    response = await client.post(
        "/api/auth/signup",
        json={
            "email": "fan@example.com",
            "password": "ExamplePassword123",
            "name": "  Ananya  ",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert isinstance(data["token"], str) and len(data["token"]) > 20
    assert data["user"]["email"] == "fan@example.com"
    assert data["user"]["name"] == "Ananya"
    assert data["user"]["role"] == "fan"
    assert "id" in data["user"] and len(data["user"]["id"]) > 0
    assert "passwordHash" not in data["user"]
    assert "password" not in data["user"]


# AUTH-03 & AUTH-04: Persisted in MongoDB with Argon2 hash, never returned.
async def test_auth_03_04_persistence_and_hashed_password(
    client: AsyncClient, clean_users: UserRepository
) -> None:
    raw_password = "ExamplePassword123"
    response = await client.post(
        "/api/auth/signup",
        json={"email": "persist@example.com", "password": raw_password, "name": "Priya"},
    )
    assert response.status_code == 201
    body = response.json()
    assert raw_password not in response.text
    assert "passwordHash" not in body["user"]

    stored = await clean_users.find_by_email("persist@example.com")
    assert stored is not None
    assert stored["name"] == "Priya"
    assert stored["role"] == "fan"
    assert stored["passwordHash"] != raw_password
    assert stored["passwordHash"].startswith("$argon2")
    assert "createdAt" in stored


# AUTH-05: Duplicate registration returns HTTP 409.
async def test_auth_05_duplicate_signup_returns_409(client: AsyncClient) -> None:
    payload = {"email": "dup@example.com", "password": "ExamplePassword123", "name": "Fan"}
    first = await client.post("/api/auth/signup", json=payload)
    second = await client.post("/api/auth/signup", json=payload)
    assert first.status_code == 201
    assert second.status_code == 409


# AUTH-06: Email normalization prevents case-sensitive duplicates.
async def test_auth_06_email_normalization_prevents_duplicates(client: AsyncClient) -> None:
    first = await client.post(
        "/api/auth/signup",
        json={"email": "CaseTest@Example.COM", "password": "ExamplePassword123", "name": "One"},
    )
    second = await client.post(
        "/api/auth/signup",
        json={"email": "  casetest@example.com  ", "password": "ExamplePassword123", "name": "Two"},
    )
    assert first.status_code == 201
    assert first.json()["user"]["email"] == "casetest@example.com"
    assert second.status_code == 409


# AUTH-07: Valid login succeeds.
async def test_auth_07_valid_login(client: AsyncClient) -> None:
    await client.post(
        "/api/auth/signup",
        json={"email": "login@example.com", "password": "ExamplePassword123", "name": "Rohan"},
    )
    response = await client.post(
        "/api/auth/login",
        json={"email": "  LOGIN@example.com ", "password": "ExamplePassword123"},
    )
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data["token"], str) and len(data["token"]) > 20
    assert data["user"]["email"] == "login@example.com"
    assert data["user"]["role"] == "fan"
    assert "passwordHash" not in data["user"]


# AUTH-08 & AUTH-09: Incorrect password and unknown account return generic 401.
async def test_auth_08_09_invalid_login_generic_error(client: AsyncClient) -> None:
    await client.post(
        "/api/auth/signup",
        json={"email": "real@example.com", "password": "ExamplePassword123", "name": "Rohan"},
    )
    wrong_pw = await client.post(
        "/api/auth/login",
        json={"email": "real@example.com", "password": "WrongPassword999"},
    )
    unknown = await client.post(
        "/api/auth/login",
        json={"email": "missing@example.com", "password": "WrongPassword999"},
    )
    assert wrong_pw.status_code == 401
    assert unknown.status_code == 401
    assert wrong_pw.json()["error"]["message"] == GENERIC_AUTH_ERROR
    assert unknown.json()["error"]["message"] == GENERIC_AUTH_ERROR


# AUTH-10: Protected endpoint rejects missing tokens.
async def test_auth_10_missing_token_rejected(client: AsyncClient) -> None:
    response = await client.get("/api/auth/me")
    assert response.status_code == 401


# AUTH-11: Protected endpoint rejects expired tokens.
async def test_auth_11_expired_token_rejected(
    client: AsyncClient, test_settings: Settings
) -> None:
    signup = await client.post(
        "/api/auth/signup",
        json={"email": "exp@example.com", "password": "ExamplePassword123", "name": "Exp"},
    )
    user_id = signup.json()["user"]["id"]
    expired_token = jwt.encode(
        {
            "sub": user_id,
            "iat": int((datetime.now(timezone.utc) - timedelta(hours=2)).timestamp()),
            "exp": int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp()),
        },
        test_settings.jwt_secret,
        algorithm=test_settings.jwt_algorithm,
    )
    response = await client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {expired_token}"}
    )
    assert response.status_code == 401


# AUTH-12: Protected endpoint rejects tampered tokens.
async def test_auth_12_tampered_token_rejected(client: AsyncClient) -> None:
    signup = await client.post(
        "/api/auth/signup",
        json={"email": "tamper@example.com", "password": "ExamplePassword123", "name": "Tamp"},
    )
    token = signup.json()["token"]
    tampered = token[:-2] + ("AA" if not token.endswith("AA") else "BB")
    response = await client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {tampered}"}
    )
    assert response.status_code == 401


# AUTH-13: Public signup cannot create an admin.
async def test_auth_13_public_signup_cannot_create_admin(
    client: AsyncClient, clean_users: UserRepository
) -> None:
    response = await client.post(
        "/api/auth/signup",
        json={
            "email": "sneaky@example.com",
            "password": "ExamplePassword123",
            "name": "Sneaky",
            "role": "admin",
        },
    )
    assert response.status_code == 201
    assert response.json()["user"]["role"] == "fan"
    stored = await clean_users.find_by_email("sneaky@example.com")
    assert stored is not None
    assert stored["role"] == "fan"


# AUTH-14: Fan cannot access an admin-only operation (403).
async def test_auth_14_fan_cannot_access_admin_route(client: AsyncClient) -> None:
    signup = await client.post(
        "/api/auth/signup",
        json={"email": "normalfan@example.com", "password": "ExamplePassword123", "name": "Fan"},
    )
    token = signup.json()["token"]
    fan_res = await client.get(
        "/api/_test/fan-only", headers={"Authorization": f"Bearer {token}"}
    )
    admin_res = await client.get(
        "/api/_test/admin-only", headers={"Authorization": f"Bearer {token}"}
    )
    assert fan_res.status_code == 200
    assert admin_res.status_code == 403


# AUTH-15: Admin authorization succeeds with a valid admin account.
async def test_auth_15_admin_access_succeeds(
    client: AsyncClient, clean_users: UserRepository
) -> None:
    result = await seed_admin(
        email="admin@example.com",
        name="Admin User",
        password="AdminStrongPassword123",
        user_repo=clean_users,
    )
    assert result == "created"

    login = await client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "AdminStrongPassword123"},
    )
    assert login.status_code == 200
    assert login.json()["user"]["role"] == "admin"

    token = login.json()["token"]
    admin_res = await client.get(
        "/api/_test/admin-only", headers={"Authorization": f"Bearer {token}"}
    )
    assert admin_res.status_code == 200
    assert admin_res.json()["role"] == "admin"


# AUTH-16: Concurrent duplicate signup requests create exactly one user.
async def test_auth_16_concurrent_duplicate_signup(
    client: AsyncClient, mongo_db
) -> None:
    payload = {
        "email": "race@example.com",
        "password": "ExamplePassword123",
        "name": "Race User",
    }
    responses = await asyncio.gather(
        *[client.post("/api/auth/signup", json=payload) for _ in range(8)]
    )
    statuses = [r.status_code for r in responses]
    assert statuses.count(201) == 1
    assert statuses.count(409) == 7

    count = await mongo_db["users"].count_documents({"email": "race@example.com"})
    assert count == 1


# AUTH-17: Admin seed operation is idempotent and refuses to promote a fan.
async def test_auth_17_admin_seed_idempotent_and_safe(
    client: AsyncClient, clean_users: UserRepository, mongo_db
) -> None:
    first = await seed_admin(
        email="seedadmin@example.com",
        name="Seed Admin",
        password="AdminStrongPassword123",
        user_repo=clean_users,
    )
    second = await seed_admin(
        email="SEEDADMIN@example.com",
        name="Seed Admin",
        password="AdminStrongPassword123",
        user_repo=clean_users,
    )
    assert first == "created"
    assert second == "already_exists"
    assert await mongo_db["users"].count_documents({"email": "seedadmin@example.com"}) == 1

    # Refuse to silently promote an existing fan account.
    await client.post(
        "/api/auth/signup",
        json={"email": "existingfan@example.com", "password": "ExamplePassword123", "name": "Fan"},
    )
    with pytest.raises(ValueError, match="Refusing to silently promote"):
        await seed_admin(
            email="existingfan@example.com",
            name="Should Fail",
            password="AdminStrongPassword123",
            user_repo=clean_users,
        )
    still_fan = await clean_users.find_by_email("existingfan@example.com")
    assert still_fan is not None
    assert still_fan["role"] == UserRole.FAN.value


# AUTH-18: Malformed signup input is rejected.
@pytest.mark.parametrize(
    "payload",
    [
        {"email": "not-an-email", "password": "ExamplePassword123", "name": "Valid"},
        {"email": "ok@example.com", "password": "short", "name": "Valid"},
        {"email": "ok@example.com", "password": "ExamplePassword123", "name": "   "},
        {"email": "ok@example.com", "password": "        ", "name": "Valid"},
        {"email": "ok@example.com"},
    ],
)
async def test_auth_18_malformed_signup_rejected(client: AsyncClient, payload: dict) -> None:
    response = await client.post("/api/auth/signup", json=payload)
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
