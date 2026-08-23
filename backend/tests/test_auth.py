"""Authentication endpoint tests."""

from __future__ import annotations

import pytest

from app.config import settings
from app.rate_limit import limiter
from app.security import create_access_token
from tests.conftest import ADMIN_PASSWORD, ADMIN_USERNAME, login


class TestLogin:
    def test_login_success_returns_token_and_user(self, client, admin_user):
        response = client.post(
            "/api/auth/login",
            json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["token_type"] == "bearer"
        assert body["access_token"]
        assert body["expires_in"] > 0
        assert body["user"]["username"] == ADMIN_USERNAME
        assert body["user"]["role"] == "ADMIN"

    def test_login_wrong_password_rejected(self, client, admin_user):
        response = client.post(
            "/api/auth/login", json={"username": ADMIN_USERNAME, "password": "WrongPass1"}
        )
        assert response.status_code == 401
        assert "detail" in response.json()

    def test_login_unknown_user_rejected(self, client):
        response = client.post(
            "/api/auth/login", json={"username": "ghost_user", "password": "Whatever1"}
        )
        assert response.status_code == 401

    def test_login_missing_fields_validation(self, client):
        response = client.post("/api/auth/login", json={"username": "ab"})
        assert response.status_code == 422


class TestTokenProtection:
    def test_me_requires_token(self, client):
        response = client.get("/api/auth/me")
        assert response.status_code == 401

    def test_me_with_valid_token(self, client, admin_headers):
        response = client.get("/api/auth/me", headers=admin_headers)
        assert response.status_code == 200
        assert response.json()["username"] == ADMIN_USERNAME

    def test_invalid_token_rejected(self, client):
        response = client.get(
            "/api/auth/me", headers={"Authorization": "Bearer not-a-real-token"}
        )
        assert response.status_code == 401

    def test_expired_token_rejected(self, client, monkeypatch):
        monkeypatch.setattr(settings, "ACCESS_TOKEN_EXPIRE_MINUTES", -1)
        token, _ = create_access_token(9999, "ADMIN")
        response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401

    def test_garbage_bearer_header(self, client):
        response = client.get("/api/auth/me", headers={"Authorization": "Basic abc"})
        assert response.status_code in (401, 403)


class TestLogout:
    def test_logout_audited_and_protected(self, client, db_session, admin_headers):
        from app.models import AuditAction, AuditLog

        response = client.post("/api/auth/logout", headers=admin_headers)
        assert response.status_code == 200
        entry = (
            db_session.query(AuditLog)
            .filter(AuditLog.action == AuditAction.LOGOUT.value)
            .first()
        )
        assert entry is not None


class TestRateLimiting:
    def test_login_rate_limited_per_ip(self, client, monkeypatch):
        monkeypatch.setattr(settings, "LOGIN_RATE_LIMIT", "3/minute")
        limiter.enabled = True
        try:
            codes = []
            for i in range(5):  # more attempts than the limit
                response = client.post(
                    "/api/auth/login",
                    json={"username": f"rl_user_{i}", "password": "NopeNope1"},
                )
                codes.append(response.status_code)
            assert codes[-1] == 429
            assert all(code in (401, 429) for code in codes)
        finally:
            limiter.enabled = False
            if hasattr(limiter, "_storage"):
                limiter._storage.reset()

