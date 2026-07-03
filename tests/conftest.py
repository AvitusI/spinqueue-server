from collections.abc import AsyncGenerator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models.enums import UserRole
from app.models.user import User

test_engine = create_async_engine(
    "sqlite+aiosqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSessionLocal = async_sessionmaker(
    bind=test_engine, expire_on_commit=False, autoflush=False
)


@pytest_asyncio.fixture(autouse=True)
async def _setup_db() -> AsyncGenerator[None, None]:
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def client() -> AsyncGenerator[AsyncClient, None]:
    async def _override_get_db():
        async with TestSessionLocal() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


async def _make_user(email: str, password: str, role: UserRole, name: str) -> User:
    async with TestSessionLocal() as session:
        user = User(
            email=email,
            hashed_password=hash_password(password),
            display_name=name,
            role=role,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


async def _login(client: AsyncClient, email: str, password: str) -> str:
    resp = await client.post(
        "/api/v1/auth/login", data={"username": email, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def dj(client: AsyncClient) -> dict:
    user = await _make_user("dj@test.io", "djpassword1", UserRole.DJ, "DJ Zawadi")
    token = await _login(client, "dj@test.io", "djpassword1")
    return {"id": user.id, "token": token}


@pytest_asyncio.fixture
async def patron(client: AsyncClient) -> dict:
    user = await _make_user("p1@test.io", "patronpass1", UserRole.PATRON, "Patron One")
    token = await _login(client, "p1@test.io", "patronpass1")
    return {"id": user.id, "token": token}


@pytest_asyncio.fixture
async def patron2(client: AsyncClient) -> dict:
    user = await _make_user("p2@test.io", "patronpass2", UserRole.PATRON, "Patron Two")
    token = await _login(client, "p2@test.io", "patronpass2")
    return {"id": user.id, "token": token}


async def make_session(client: AsyncClient, dj_token: str, name="Friday Set", venue="Club Bongo") -> dict:
    resp = await client.post(
        "/api/v1/sessions",
        json={"name": name, "venue_name": venue},
        headers=_auth(dj_token),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()
