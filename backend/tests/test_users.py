"""User management + authorization tests."""

from __future__ import annotations

import pytest

from app.services.user_service import LastAdminError

WEAK_PASSWORDS = ["short1A", "alllowercase1", "ALLUPPERCASE1", "NoDigitsHere", "12345678"]


class TestCreateUser:
    def test_admin_creates_user(self, client, admin_headers):
        response = client.post(
            "/api/users",
            headers=admin_headers,
            json={
                "username": "newoperator",
                "email": "operator@example.com",
                "password": "StrongPass1",
                "role": "USER",
            },
        )
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["username"] == "newoperator"
        assert body["role"] == "USER"
        assert "hashed_password" not in body
        assert "password" not in body

    @pytest.mark.parametrize("bad", WEAK_PASSWORDS)
    def test_password_policy_enforced(self, client, admin_headers, bad):
        response = client.post(
            "/api/users",
            headers=admin_headers,
            json={
                "username": f"weakpw_{abs(hash(bad)) % 10000}",
                "email": "weak@example.com",
                "password": bad,
            },
        )
        assert response.status_code == 422

    def test_duplicate_username_conflict(self, client, admin_headers):
        payload = {
            "username": "dup_user",
            "email": "dup@example.com",
            "password": "StrongPass1",
        }
        first = client.post("/api/users", headers=admin_headers, json=payload)
        assert first.status_code == 201
        second = client.post(
            "/api/users",
            headers=admin_headers,
            json={**payload, "email": "other@example.com"},
        )
        assert second.status_code == 409


class TestAuthorization:
    def test_non_admin_cannot_list_users(self, client, user_headers):
        response = client.get("/api/users", headers=user_headers)
        assert response.status_code == 403

    def test_non_admin_cannot_create_users(self, client, user_headers):
        response = client.post(
            "/api/users",
            headers=user_headers,
            json={
                "username": "hacker",
                "email": "h@example.com",
                "password": "StrongPass1",
            },
        )
        assert response.status_code == 403

    def test_anonymous_cannot_access_protected_routes(self, client):
        for path in ("/api/users", "/api/devices", "/api/alerts", "/api/audit"):
            assert client.get(path).status_code == 401, path

    def test_user_can_read_own_profile(self, client, normal_user, user_headers):
        response = client.get(f"/api/users/{normal_user.id}", headers=user_headers)
        assert response.status_code == 200
        assert response.json()["username"] == normal_user.username

    def test_user_cannot_read_other_profile(self, client, normal_user, admin_user, user_headers):
        response = client.get(f"/api/users/{admin_user.id}", headers=user_headers)
        assert response.status_code == 403


class TestUpdateDelete:
    def test_update_role_and_assignment(self, client, db_session, admin_headers, device_with_key):
        device, _ = device_with_key
        created = client.post(
            "/api/users",
            headers=admin_headers,
            json={
                "username": "assignee",
                "email": "assignee@example.com",
                "password": "StrongPass1",
            },
        )
        user_id = created.json()["id"]
        response = client.put(
            f"/api/users/{user_id}",
            headers=admin_headers,
            json={"device_ids": [device.id], "role": "USER"},
        )
        assert response.status_code == 200
        assert [d["id"] for d in response.json()["devices"]] == [device.id]

    def test_deactivate_user(self, client, admin_headers):
        created = client.post(
            "/api/users",
            headers=admin_headers,
            json={
                "username": "temporary",
                "email": "temp@example.com",
                "password": "StrongPass1",
            },
        )
        user_id = created.json()["id"]
        deleted = client.delete(f"/api/users/{user_id}", headers=admin_headers)
        assert deleted.status_code == 200
        assert deleted.json()["is_active"] is False

        login_attempt = client.post(
            "/api/auth/login", json={"username": "temporary", "password": "StrongPass1"}
        )
        assert login_attempt.status_code == 401

    def test_last_admin_protected(self, client, db_session, admin_headers, admin_user):
        # Demoting the sole active admin must be rejected with 409.
        response = client.put(
            f"/api/users/{admin_user.id}",
            headers=admin_headers,
            json={"role": "USER"},
        )
        assert response.status_code == 409

        # Deactivating the sole admin must also be rejected.
        second = client.delete(f"/api/users/{admin_user.id}", headers=admin_headers)
        assert second.status_code in (400, 409)  # self-delete guard or last-admin guard

    def test_unknown_user_404(self, client, admin_headers):
        response = client.get("/api/users/99999", headers=admin_headers)
        assert response.status_code == 404

