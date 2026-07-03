"""End-to-end WebSocket test.

The live-queue feed reads from the DB directly (not via a request dependency),
so this test wires a real file-based SQLite DB that both the HTTP handlers and the
WebSocket endpoint share, then proves a REST mutation is pushed to a live socket.
"""

import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import app.routers.ws as ws_module
from app.core.database import Base, get_db
from app.main import app


@pytest.fixture
def ws_client(tmp_path, monkeypatch):
    db_file = tmp_path / "ws_test.db"
    url = f"sqlite+aiosqlite:///{db_file}"
    engine = create_async_engine(url, connect_args={"check_same_thread": False})
    SessionLocal = async_sessionmaker(bind=engine, expire_on_commit=False)

    async def _create_tables():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(_create_tables())

    async def _override_get_db():
        async with SessionLocal() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    # The WS endpoint opens its own session directly — point it at the same DB.
    monkeypatch.setattr(ws_module, "AsyncSessionLocal", SessionLocal)

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()
    asyncio.run(engine.dispose())


def _register(client, email, name, role=None):
    body = {"email": email, "display_name": name, "password": "password1"}
    if role:
        body["role"] = role
    assert client.post("/api/v1/auth/register", json=body).status_code == 201
    token = client.post(
        "/api/v1/auth/login", data={"username": email, "password": "password1"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_realtime_queue_broadcast(ws_client):
    dj = _register(ws_client, "dj@ws.io", "DJ WS", role="dj")
    patron = _register(ws_client, "p@ws.io", "Patron WS")

    session = ws_client.post(
        "/api/v1/sessions",
        json={"name": "Live Set", "venue_name": "The Deck"},
        headers=dj,
    ).json()
    code = session["join_code"]

    with ws_client.websocket_connect(f"/ws/sessions/{code}") as ws:
        # 1) Initial snapshot on connect — empty queue.
        first = ws.receive_json()
        assert first["type"] == "queue_update"
        assert first["queue"] == []

        # 2) A REST request submission should be pushed to the socket.
        resp = ws_client.post(
            f"/api/v1/sessions/{code}/requests",
            json={"title": "Jibebe", "artist": "Mbosso"},
            headers=patron,
        )
        assert resp.status_code == 201

        update = ws.receive_json()
        assert update["type"] == "queue_update"
        assert len(update["queue"]) == 1
        assert update["queue"][0]["title"] == "Jibebe"


def test_websocket_rejects_unknown_session(ws_client):
    with pytest.raises(Exception):
        with ws_client.websocket_connect("/ws/sessions/NOPEXX") as ws:
            ws.receive_json()
