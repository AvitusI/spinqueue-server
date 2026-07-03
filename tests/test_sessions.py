import pytest

from tests.conftest import _auth, make_session

pytestmark = pytest.mark.asyncio


async def test_dj_creates_session_with_code(client, dj):
    session = await make_session(client, dj["token"])
    assert session["is_active"] is True
    assert session["dj_id"] == dj["id"]
    assert len(session["join_code"]) == 6


async def test_patron_cannot_create_session(client, patron):
    resp = await client.post(
        "/api/v1/sessions",
        json={"name": "x", "venue_name": "y"},
        headers=_auth(patron["token"]),
    )
    assert resp.status_code == 403


async def test_lookup_session_by_code(client, dj, patron):
    session = await make_session(client, dj["token"])
    resp = await client.get(
        f"/api/v1/sessions/{session['join_code']}", headers=_auth(patron["token"])
    )
    assert resp.status_code == 200
    assert resp.json()["join_code"] == session["join_code"]


async def test_lookup_unknown_code_404(client, patron):
    resp = await client.get("/api/v1/sessions/ZZZZZZ", headers=_auth(patron["token"]))
    assert resp.status_code == 404


async def test_dj_can_close_session(client, dj):
    session = await make_session(client, dj["token"])
    resp = await client.patch(
        f"/api/v1/sessions/{session['join_code']}",
        json={"is_active": False},
        headers=_auth(dj["token"]),
    )
    assert resp.status_code == 200
    assert resp.json()["is_active"] is False
    assert resp.json()["ended_at"] is not None


async def test_other_dj_cannot_close_session(client, dj):
    session = await make_session(client, dj["token"])
    # second DJ
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "dj2@test.io",
            "display_name": "DJ Two",
            "password": "password1",
            "role": "dj",
        },
    )
    login = await client.post(
        "/api/v1/auth/login", data={"username": "dj2@test.io", "password": "password1"}
    )
    dj2_token = login.json()["access_token"]

    resp = await client.patch(
        f"/api/v1/sessions/{session['join_code']}",
        json={"is_active": False},
        headers=_auth(dj2_token),
    )
    assert resp.status_code == 403
