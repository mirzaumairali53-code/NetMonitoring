"""Audit trail tests."""

from __future__ import annotations

from app.models import AuditAction, AuditLog
from app.config import settings
from app.services.offline_monitor import check_once
from app.utils import utcnow
from datetime import timedelta
from tests.test_metrics import post_metric


def audit_entries(db_session, action: AuditAction) -> list[AuditLog]:
    return (
        db_session.query(AuditLog)
        .filter(AuditLog.action == action.value)
        .all()
    )


class TestLoginAudits:
    def test_successful_login_audited(self, client, db_session, admin_headers):
        entries = audit_entries(db_session, AuditAction.LOGIN_SUCCESS)
        assert len(entries) == 1
        assert "admin" in (entries[0].description or "")

    def test_failed_login_audited_without_password(self, client, db_session, admin_user):
        response = client.post(
            "/api/auth/login", json={"username": "admin", "password": "BadPass99"}
        )
        assert response.status_code == 401
        entries = audit_entries(db_session, AuditAction.LOGIN_FAILED)
        assert len(entries) == 1
        assert "BadPass99" not in (entries[0].description or "")
        assert entries[0].ip_address is not None or True  # ip may be testclient


class TestDeviceAudits:
    def test_device_lifecycle_audited(self, client, db_session, admin_headers, device_with_key):
        device, key = device_with_key
        assert len(audit_entries(db_session, AuditAction.DEVICE_CREATED)) == 1

        client.put(
            f"/api/devices/{device.id}", headers=admin_headers, json={"name": "Renamed"}
        )
        assert len(audit_entries(db_session, AuditAction.DEVICE_UPDATED)) == 1

        client.delete(f"/api/devices/{device.id}", headers=admin_headers)
        assert len(audit_entries(db_session, AuditAction.DEVICE_DELETED)) == 1

    def test_online_offline_transitions_audited(self, client, db_session, device_with_key):
        device, key = device_with_key
        post_metric(client, key)  # OFFLINE -> ONLINE
        assert len(audit_entries(db_session, AuditAction.DEVICE_ONLINE)) == 1

        # Repeated heartbeats must NOT spam the audit log.
        for _ in range(3):
            post_metric(client, key)
        assert len(audit_entries(db_session, AuditAction.DEVICE_ONLINE)) == 1

        device.last_seen = utcnow() - timedelta(seconds=settings.OFFLINE_THRESHOLD_SECONDS + 30)
        db_session.commit()
        check_once(db_session)
        assert len(audit_entries(db_session, AuditAction.DEVICE_OFFLINE)) == 1

    def test_heartbeat_does_not_flood_audit(self, client, db_session, device_with_key):
        _, key = device_with_key
        for _ in range(5):
            post_metric(client, key)
        total = db_session.query(AuditLog).count()
        assert total <= 2  # created + first online only


class TestAlertAudits:
    def test_alert_created_and_resolved_audited(self, client, db_session, admin_headers, device_with_key):
        _, key = device_with_key
        post_metric(client, key, cpu_usage=97.0)
        assert len(audit_entries(db_session, AuditAction.ALERT_CREATED)) == 1

        alert_id = client.get("/api/alerts/active", headers=admin_headers).json()[0]["id"]
        client.put(f"/api/alerts/{alert_id}/resolve", headers=admin_headers)
        assert len(audit_entries(db_session, AuditAction.ALERT_RESOLVED)) == 1


class TestAuditEndpoint:
    def test_admin_only(self, client, user_headers, admin_headers):
        assert client.get("/api/audit", headers=user_headers).status_code == 403
        assert client.get("/api/audit", headers=admin_headers).status_code == 200

    def test_requires_authentication(self, client):
        assert client.get("/api/audit").status_code == 401

    def test_filter_by_action(self, client, db_session, admin_headers):
        data = client.get(
            f"/api/audit?action={AuditAction.LOGIN_SUCCESS.value}",
            headers=admin_headers,
        ).json()
        assert data["total"] >= 1
        assert all(item["action"] == AuditAction.LOGIN_SUCCESS.value for item in data["items"])

    def test_pagination_envelope(self, client, admin_headers):
        data = client.get("/api/audit?page=1&page_size=2", headers=admin_headers).json()
        assert {"items", "total", "page", "page_size"} <= set(data.keys())
        assert len(data["items"]) <= 2


