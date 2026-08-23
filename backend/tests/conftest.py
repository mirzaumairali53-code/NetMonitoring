"""Pytest fixtures.

Environment variables are set BEFORE any ``app`` import so that the settings
singleton is constructed with test-safe values (in-memory SQLite, disabled
background tasks, disabled rate limiting, fast bcrypt rounds).
"""

from __future__ import annotations

import os

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production")
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("BACKGROUND_TASKS_ENABLED", "false")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")
os.environ.setdefault("BCRYPT_ROUNDS", "4")
os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
os.environ.setdefault("LOG_LEVEL", "WARNING")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import Device, User
from app.services.device_service import create_device
from app.schemas.device import DeviceCreate
from app.services.user_service import authenticate_user, create_user
from app.schemas.user import UserCreate


@pytest.fixture(scope="session")
def engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def db_session(engine):
    """Fresh transaction-per-test using a connection-scoped session."""
    connection = engine.connect()
    transaction = connection.begin()
    TestingSession = sessionmaker(
        bind=connection,
        autoflush=False,
        autocommit=False,
        join_transaction_mode="conditional_savepoint",
    )
    session = TestingSession()

    yield session

    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture()
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# ------------------------------------------------------------------ helpers

ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "AdminPass1"
USER_USERNAME = "viewer"
USER_PASSWORD = "ViewerPass1"


def _user_payload(username: str, password: str, role: str = "USER") -> dict:
    return {
        "username": username,
        "email": f"{username}@example.com",
        "password": password,
        "role": role,
    }


@pytest.fixture()
def admin_user(db_session) -> User:
    return create_user(db_session, UserCreate(**_user_payload(ADMIN_USERNAME, ADMIN_PASSWORD, "ADMIN")), None, None)


@pytest.fixture()
def normal_user(db_session) -> User:
    return create_user(db_session, UserCreate(**_user_payload(USER_USERNAME, USER_PASSWORD)), None, None)


def login(client: TestClient, username: str, password: str) -> dict:
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def admin_headers(client, admin_user) -> dict:
    return login(client, ADMIN_USERNAME, ADMIN_PASSWORD)


@pytest.fixture()
def user_headers(client, normal_user) -> dict:
    return login(client, USER_USERNAME, USER_PASSWORD)


@pytest.fixture()
def device_with_key(db_session) -> tuple[Device, str]:
    payload = DeviceCreate(
        name="Test PC",
        hostname="testpc01",
        ip_address="10.0.0.5",
        operating_system="Windows 11 Pro",
    )
    device, plaintext_key = create_device(db_session, payload, None, None)
    return device, plaintext_key


def auth_headers_for(client: TestClient, username: str, password: str) -> dict:
    return login(client, username, password)

