import pytest

from tests.conftest import _auth

pytestmark = pytest.mark.asyncio


async def test_register_patron_and_dj(client):
    patron = await client.post(
        "/api/v1/auth/register",
        json={"email": "a@test.io", "display_name": "A", "password": "password1"},
    )
    assert patron.status_code == 201
    assert patron.json()["role"] == "patron"

    dj = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "b@test.io",
            "display_name": "B",
            "password": "password1",
            "role": "dj",
        },
    )
    assert dj.status_code == 201
    assert dj.json()["role"] == "dj"


async def test_login_and_me(client):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "c@test.io", "display_name": "Cee", "password": "password1"},
    )
    login = await client.post(
        "/api/v1/auth/login", data={"username": "c@test.io", "password": "password1"}
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    me = await client.get("/api/v1/auth/me", headers=_auth(token))
    assert me.status_code == 200
    assert me.json()["display_name"] == "Cee"


async def test_duplicate_email(client):
    body = {"email": "d@test.io", "display_name": "D", "password": "password1"}
    assert (await client.post("/api/v1/auth/register", json=body)).status_code == 201
    assert (await client.post("/api/v1/auth/register", json=body)).status_code == 409


async def test_bad_login(client):
    resp = await client.post(
        "/api/v1/auth/login", data={"username": "nobody@test.io", "password": "x"}
    )
    assert resp.status_code == 401
