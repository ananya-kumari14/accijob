from __future__ import annotations

from httpx import AsyncClient

from app.core.seed_admin import seed_admin
from app.repositories.users import UserRepository


async def test_admin_diagnostics_rbac_and_no_secret_leaks(
    client: AsyncClient, clean_users: UserRepository
) -> None:
    # Unauthenticated -> 401
    assert (await client.get("/api/admin/diagnostics")).status_code == 401

    # Fan -> 403
    fan = await client.post(
        "/api/auth/signup",
        json={"email": "diagfan@example.com", "password": "ExamplePassword123", "name": "Fan"},
    )
    assert (
        await client.get(
            "/api/admin/diagnostics",
            headers={"Authorization": f"Bearer {fan.json()['token']}"},
        )
    ).status_code == 403

    # Admin -> 200 with real structured metrics and zero leaked secrets.
    await seed_admin(
        email="diagadmin@example.com",
        name="Diag Admin",
        password="AdminStrongPassword123",
        user_repo=clean_users,
    )
    login = await client.post(
        "/api/auth/login",
        json={"email": "diagadmin@example.com", "password": "AdminStrongPassword123"},
    )
    res = await client.get(
        "/api/admin/diagnostics",
        headers={"Authorization": f"Bearer {login.json()['token']}"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["scope"] == "single_instance_process_local"
    assert "simulator" in body and "realtime" in body and "ai" in body and "chat" in body
    assert "mongodb://" not in res.text.lower()
    assert "jwt_secret" not in res.text.lower()
    assert "passwordhash" not in res.text.lower()
