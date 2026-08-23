"""Alert engine tests: thresholds, dedup, recovery, offline detection."""

from __future__ import annotations

from datetime import timedelta

from app.config import settings
from app.models import Alert, AlertStatus, AuditAction, Device
from app.services.offline_monitor import check_once
from app.utils import utcnow
from tests.test_metrics import post_metric


def active_alerts(db_session, alert_type: str | None = None) -> list[Alert]:
    query = db_session.query(Alert).filter(Alert.status == AlertStatus.ACTIVE.value)
    if alert_type:
        query = query.filter(Alert.alert_type == alert_type)
    return list(query.all())


class TestThresholdAlerts:
    def test_high_cpu_warning_then_critical(self, client, device_with_key):
        _, key = device_with_key
        assert post_metric(client, key, cpu_usage=91.0).status_code == 201
        alerts = active_alerts(_db(client), "HIGH_CPU")
        # severity WARNING below the critical bar
        assert len(alerts) == 1 and alerts[0].severity == "WARNING"

        assert post_metric(client, key, cpu_usage=97.5).status_code == 201
        alerts = active_alerts(_db(client), "HIGH_CPU")
        assert len(alerts) == 1  # escalated, not duplicated
        assert alerts[0].severity == "CRITICAL"

    def test_high_memory(self, client, device_with_key):
        _, key = device_with_key
        post_metric(client, key, memory_usage=93.0)
        alerts = active_alerts(_db(client), "HIGH_MEMORY")
        assert len(alerts) == 1
        assert "Memory" in alerts[0].message

    def test_low_disk(self, client, device_with_key):
        _, key = device_with_key
        post_metric(client, key, disk_usage=95.4)
        alerts = active_alerts(_db(client), "LOW_DISK")
        assert len(alerts) == 1
        assert alerts[0].severity == "CRITICAL"  # above critical bar (95)

    def test_normal_metrics_create_no_alerts(self, client, device_with_key):
        _, key = device_with_key
        post_metric(client, key, cpu_usage=15, memory_usage=40, disk_usage=50)
        assert active_alerts(_db(client)) == []


class TestDeduplication:
    def test_repeated_breach_creates_single_active_alert(self, client, device_with_key):
        _, key = device_with_key
        for _ in range(10):
            assert post_metric(client, key, cpu_usage=92.0).status_code == 201
        all_cpu = (
            _db(client)
            .query(Alert)
            .filter(Alert.alert_type == "HIGH_CPU")
            .all()
        )
        assert len(all_cpu) == 1
        assert all_cpu[0].status == "ACTIVE"


class TestRecovery:
    def test_recovery_resolves_alert(self, client, device_with_key):
        _, key = device_with_key
        post_metric(client, key, cpu_usage=95.0)
        assert len(active_alerts(_db(client), "HIGH_CPU")) == 1

        post_metric(client, key, cpu_usage=30.0)
        resolved = (
            _db(client).query(Alert).filter(Alert.alert_type == "HIGH_CPU").all()
        )
        assert len(resolved) == 1
        assert resolved[0].status == AlertStatus.RESOLVED.value
        assert resolved[0].resolved_at is not None


class TestOfflineDetection:
    def test_offline_transition_and_recovery(self, client, db_session, device_with_key):
        device, key = device_with_key
        post_metric(client, key, cpu_usage=20.0)  # brings device ONLINE

        # Simulate silence beyond the threshold.
        device.last_seen = utcnow() - timedelta(seconds=settings.OFFLINE_THRESHOLD_SECONDS + 60)
        db_session.commit()

        transitioned = check_once(db_session)
        assert transitioned == 1
        db_session.expire_all()

        offline_alerts = [
            a for a in active_alerts(db_session) if a.alert_type == "DEVICE_OFFLINE"
        ]
        assert len(offline_alerts) == 1
        assert offline_alerts[0].severity == "CRITICAL"
        assert offline_alerts[0].device_id == device.id

        # Heartbeat returns -> back online, DEVICE_OFFLINE auto-resolved.
        post_metric(client, key, cpu_usage=20.0)
        db_session.expire_all()
        refreshed = db_session.get(Device, device.id)
        assert refreshed.status == "ONLINE"
        stored = db_session.query(Alert).filter(Alert.alert_type == "DEVICE_OFFLINE").all()
        assert stored[0].status == AlertStatus.RESOLVED.value

    def test_no_duplicate_offline_alerts(self, client, db_session, device_with_key):
        device, key = device_with_key
        post_metric(client, key)
        device.last_seen = utcnow() - timedelta(seconds=settings.OFFLINE_THRESHOLD_SECONDS + 120)
        db_session.commit()

        check_once(db_session)
        check_once(db_session)
        db_session.expire_all()
        offline = [a for a in active_alerts(db_session) if a.alert_type == "DEVICE_OFFLINE"]
        assert len(offline) == 1

    def test_healthy_device_not_flipped(self, client, db_session, device_with_key):
        _, key = device_with_key
        post_metric(client, key)
        assert check_once(db_session) == 0


class TestManualResolution:
    def test_admin_resolves_and_duplicates_guarded(self, client, admin_headers, device_with_key):
        _, key = device_with_key
        post_metric(client, key, cpu_usage=96.0)
        alert_id = client.get("/api/alerts/active", headers=admin_headers).json()[0]["id"]

        first = client.put(f"/api/alerts/{alert_id}/resolve", headers=admin_headers)
        assert first.status_code == 200
        assert first.json()["resolved_at"] is not None

        second = client.put(f"/api/alerts/{alert_id}/resolve", headers=admin_headers)
        assert second.status_code == 409

    def test_user_cannot_resolve(self, client, user_headers, admin_headers, device_with_key):
        _, key = device_with_key
        post_metric(client, key, memory_usage=99.0)
        alert_id = client.get("/api/alerts/active", headers=admin_headers).json()[0]["id"]
        response = client.put(f"/api/alerts/{alert_id}/resolve", headers=user_headers)
        assert response.status_code == 403


def _db(client):  # the overridden session used by every request in this test
    from app.database import get_db

    return next(iter(client.app.dependency_overrides[get_db]()))

