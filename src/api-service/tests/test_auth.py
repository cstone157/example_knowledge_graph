"""Tests for password hashing, JWT handling, and authentication routes."""

from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app import create_app
from app.core.database import Base, get_db
from app.services.auth_service import AuthService


@pytest_asyncio.fixture
async def test_app() -> AsyncIterator[tuple[FastAPI, async_sessionmaker[AsyncSession]]]:
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    app = create_app()

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    try:
        yield app, session_factory
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest_asyncio.fixture
async def client(test_app: tuple[FastAPI, async_sessionmaker[AsyncSession]]) -> AsyncIterator[AsyncClient]:
    app, _ = test_app
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as async_client:
        yield async_client


@pytest.mark.asyncio
async def test_password_hashing_and_verification() -> None:
    password_hash = AuthService.hash_password("correct horse battery")

    assert password_hash != "correct horse battery"
    assert AuthService.verify_password("correct horse battery", password_hash)
    assert not AuthService.verify_password("wrong password", password_hash)


@pytest.mark.asyncio
async def test_password_rejects_empty_password_and_too_many_bytes() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        AuthService.hash_password("")

    with pytest.raises(ValueError, match="72 UTF-8 bytes"):
        AuthService.hash_password("x" * 73)


@pytest.mark.asyncio
async def test_access_token_round_trip() -> None:
    token = AuthService.create_access_token(subject=42, role="admin")
    claims = AuthService.validate_access_token(token)

    assert claims["sub"] == "42"
    assert claims["role"] == "admin"
    assert "exp" in claims


@pytest.mark.asyncio
async def test_register_and_login_by_username(client: AsyncClient) -> None:
    registration = await client.post(
        "/api/auth/register",
        json={"username": "alice", "email": "alice@example.com", "password": "password123"},
    )

    assert registration.status_code == 201
    token = registration.json()["access_token"]
    assert registration.json()["token_type"] == "bearer"
    assert AuthService.validate_access_token(token)["role"] == "user"

    login = await client.post(
        "/api/auth/login",
        json={"username": "alice", "password": "password123"},
    )

    assert login.status_code == 200
    assert AuthService.validate_access_token(login.json()["access_token"])["sub"]


@pytest.mark.asyncio
async def test_login_by_email(client: AsyncClient) -> None:
    registration = await client.post(
        "/api/auth/register",
        json={"username": "bob", "email": "Bob@Example.com", "password": "password123"},
    )
    assert registration.status_code == 201

    login = await client.post(
        "/api/auth/login",
        json={"username": "bob@example.com", "password": "password123"},
    )

    assert login.status_code == 200


@pytest.mark.asyncio
async def test_duplicate_registration_is_conflict(client: AsyncClient) -> None:
    payload = {"username": "duplicate", "email": "duplicate@example.com", "password": "password123"}
    assert (await client.post("/api/auth/register", json=payload)).status_code == 201

    duplicate = await client.post("/api/auth/register", json=payload)

    assert duplicate.status_code == 409
    assert duplicate.json()["detail"] == "Username or email already exists"


@pytest.mark.asyncio
async def test_invalid_login_credentials_return_401(client: AsyncClient) -> None:
    login = await client.post(
        "/api/auth/login",
        json={"username": "missing", "password": "password123"},
    )

    assert login.status_code == 401
    assert login.json()["detail"] == "Invalid username or password"
    assert login.headers["www-authenticate"] == "Bearer"


@pytest.mark.asyncio
async def test_invalid_registration_payload_returns_422(client: AsyncClient) -> None:
    response = await client.post(
        "/api/auth/register",
        json={"username": "x", "email": "not-an-email", "password": "short"},
    )

    assert response.status_code == 422
