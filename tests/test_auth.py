from typing import Any

import jwt
import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import ANN, PASSWORD

AUTH = "/api/v1/auth"


async def register(client: AsyncClient, email: str, password: str = PASSWORD) -> Any:
    return await client.post(f"{AUTH}/register", json={"email": email, "password": password})


async def login(client: AsyncClient, email: str, password: str = PASSWORD) -> Any:
    return await client.post(f"{AUTH}/token", data={"username": email, "password": password})


async def test_register_returns_no_secret(client: AsyncClient) -> None:
    r = await register(client, "new@example.com")
    assert r.status_code == 201
    assert r.headers["location"] == "/api/v1/auth/me"
    assert set(r.json()) == {"id", "email", "role", "created_at"}
    assert "hash" not in r.text and "password" not in r.text and PASSWORD not in r.text


async def test_duplicate_email_any_case_is_409(client: AsyncClient) -> None:
    await register(client, "Dup@example.com")
    assert (await register(client, "dup@example.com")).status_code == 409


async def test_same_password_gives_different_hashes(
    client: AsyncClient, session: AsyncSession
) -> None:
    for email in ("s1@example.com", "s2@example.com"):
        await register(client, email)
    query = text("select pw_hash from users where email in ('s1@example.com', 's2@example.com')")
    async with session.begin():
        first, second = (await session.scalars(query)).all()
    # сіль усередині рядка: однаковий пароль — різні хеші
    assert first != second
    assert first.startswith("$argon2id$v=19$m=")


async def test_login_gives_pair_with_minimal_access_payload(client: AsyncClient) -> None:
    r = await login(client, "ann@example.com")
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"access_token", "refresh_token", "token_type", "expires_in"}
    assert (body["token_type"], body["expires_in"]) == ("bearer", 900)
    claims = jwt.decode(body["access_token"], options={"verify_signature": False})
    assert set(claims) == {"sub", "exp", "typ"} and claims["typ"] == "access"


async def test_unknown_email_and_wrong_password_look_the_same(client: AsyncClient) -> None:
    unknown = await login(client, "nobody@example.com", "wrong-password")
    wrong = await login(client, "ann@example.com", "wrong-password")
    assert unknown.status_code == wrong.status_code == 401
    # тіло однакове до поля, крім instance — ідентифікатора саме цього випадку
    same = [{k: v for k, v in r.json().items() if k != "instance"} for r in (unknown, wrong)]
    assert same[0] == same[1]
    assert unknown.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("auth", [None, "Bearer abc", "refresh"])
async def test_bad_access_token_is_401(client: AsyncClient, auth: str | None) -> None:
    if auth == "refresh":
        # refresh підписаний тим самим ключем: пройде лише без перевірки typ
        refresh = (await login(client, "ann@example.com")).json()["refresh_token"]
        auth = f"Bearer {refresh}"
    headers = {"Authorization": auth} if auth else {}
    r = await client.get("/api/v1/decks", headers=headers)
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"


async def test_deactivated_account_is_401_at_once(
    client: AsyncClient, session: AsyncSession
) -> None:
    assert (await client.get(f"{AUTH}/me", headers=ANN)).status_code == 200
    async with session.begin():
        await session.execute(
            text("update users set is_active = false where email = 'ann@example.com'")
        )
    # access ще чинний за підписом, але залежність читає акаунт із бази
    assert (await client.get(f"{AUTH}/me", headers=ANN)).status_code == 401


async def refresh(client: AsyncClient, token: str) -> Any:
    return await client.post(f"{AUTH}/refresh", json={"refresh_token": token})


async def test_refresh_is_single_use_and_reuse_kills_family(
    client: AsyncClient, session: AsyncSession
) -> None:
    first = (await login(client, "ann@example.com")).json()["refresh_token"]
    rotated = await refresh(client, first)
    assert rotated.status_code == 200
    second = rotated.json()["refresh_token"]
    # повтор першого: вкрадений або відтворений — 401 і скасування всієї родини
    assert (await refresh(client, first)).status_code == 401
    assert (await refresh(client, second)).status_code == 401
    query = text(
        "select bool_and(revoked) from refresh_tokens where family_id ="
        " (select family_id from refresh_tokens order by id desc limit 1)"
    )
    async with session.begin():
        assert await session.scalar(query) is True  # скасування закомічене, а не відкочене з 401


async def test_expired_refresh_is_401_without_revoking(
    client: AsyncClient, session: AsyncSession
) -> None:
    token = (await login(client, "ann@example.com")).json()["refresh_token"]
    async with session.begin():
        await session.execute(
            text(
                "update refresh_tokens set expires_at = now() - interval '1 minute'"
                " where id = (select max(id) from refresh_tokens)"
            )
        )
    assert (await refresh(client, token)).status_code == 401
    async with session.begin():
        revoked = await session.scalar(
            text("select revoked from refresh_tokens order by id desc limit 1")
        )
    assert revoked is False  # прострочення — звичайне завершення, а не інцидент


async def test_logout_closes_family(client: AsyncClient) -> None:
    token = (await login(client, "ann@example.com")).json()["refresh_token"]
    r = await client.post(f"{AUTH}/logout", json={"refresh_token": token})
    assert r.status_code == 204
    assert (await refresh(client, token)).status_code == 401


async def test_password_is_masked_in_422(client: AsyncClient) -> None:
    r = await register(client, "mask@example.com", "short7")
    assert r.status_code == 422
    assert "short7" not in r.text and r.json()["detail"][0]["input"] == "***"


@pytest.mark.parametrize("extra", [{"role": "admin"}, {"is_active": True}, {"id": 1}])
async def test_register_rejects_privileged_fields(
    client: AsyncClient, extra: dict[str, Any]
) -> None:
    # роль і стан акаунта не приходять від клієнта: інакше будь-хто зареєструється адміном
    body = {"email": "esc@example.com", "password": PASSWORD, **extra}
    assert (await client.post(f"{AUTH}/register", json=body)).status_code == 422
