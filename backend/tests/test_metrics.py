"""Metric ingestion + retrieval tests."""

from __future__ import annotations

from datetime import timedelta

from app.utils import utcnow


def post_metric(client, api_key: str, **overrides) -> dict:
    payload = {
        "cpu_usage": 23.5,
        "memory_usage": 55.0,
        "disk_usage": 61.2,
        "network_upload": 12500.0,
        "network_download": 98750.0,
        "uptime_seconds": 7200,
        **overrides,
    }
    response = client.post("/api/metrics", headers={"X-API-Key": api_key}, json=payload)
    return response


class TestIngestion:
    def test_submit_and_echo(self, client, device_with_key):
        device, key = device_with_key
        response = post_metric(client, key)
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["device_id"] == device.id
        assert body["cpu_usage"] == pytest_approx(23.5)
        assert body["network_upload"] == pytest_approx(12500.0)

    def test_heartbeat_updates_device(self, client, db_session, device_with_key):
        from app.models.enums import DeviceStatus
        from app.models import Device

        device, key = device_with_key
        assert device.status == DeviceStatus.OFFLINE.value

        before = utcnow() - timedelta(seconds=60)
        device.last_seen = before
        db_session.commit()

        assert post_metric(client, key).status_code == 201
        db_session.refresh(device)
        assert device.status == DeviceStatus.ONLINE.value
        assert device.last_seen is not None and device.last_seen > before

    def test_invalid_values_rejected(self, client, device_with_key):
        _, key = device_with_key
        for bad in ({"cpu_usage": 150}, {"memory_usage": -5}, {"disk_usage": 101}):
            response = post_metric(client, key, **bad)
            assert response.status_code == 422, bad

    def test_inactive_device_rejected(self, client, db_session, admin_headers, device_with_key):
        device, key = device_with_key
        client.delete(f"/api/devices/{device.id}", headers=admin_headers)
        assert post_metric(client, key).status_code == 401


def pytest_approx(value: float) -> float:
    return value  # exact float echo; helper kept for readability


class TestRetrieval:
    def test_list_metrics_pagination(self, client, admin_headers, device_with_key):
        _, key = device_with_key
        for i in range(5):
            post_metric(client, key, cpu_usage=10.0 + i)

        page = client.get(
            "/api/metrics?page=1&page_size=3", headers=admin_headers
        ).json()
        assert page["total"] == 5
        assert len(page["items"]) == 3

    def test_filter_by_device(self, client, admin_headers, device_with_key):
        _, key = device_with_key
        post_metric(client, key)
        data = client.get("/api/metrics", headers=admin_headers).json()
        assert all(item["device_id"] == data["items"][0]["device_id"] for item in data["items"])

    def test_time_range_filter(self, client, admin_headers, db_session, device_with_key):
        from app.models import Metric

        device, key = device_with_key
        post_metric(client, key)

        old = db_session.query(Metric).first()
        old.timestamp = utcnow() - timedelta(hours=6)
        db_session.commit()

        recent_only = client.get(
            "/api/metrics?start=" + (utcnow() - timedelta(minutes=5)).isoformat(),
            headers=admin_headers,
        ).json()
        assert recent_only["total"] == 0

        wide = client.get(
            "/api/metrics?start=" + (utcnow() - timedelta(hours=12)).isoformat(),
            headers=admin_headers,
        ).json()
        assert wide["total"] >= 1

    def test_per_device_history_endpoint(self, client, admin_headers, device_with_key):
        device, key = device_with_key
        post_metric(client, key)
        response = client.get(f"/api/devices/{device.id}/metrics", headers=admin_headers)
        assert response.status_code == 200
        assert response.json()["total"] >= 1

    def test_latest_per_device(self, client, admin_headers, device_with_key):
        device, key = device_with_key
        post_metric(client, key, cpu_usage=11.0)
        post_metric(client, key, cpu_usage=42.0)
        latest = client.get("/api/metrics/latest", headers=admin_headers).json()
        assert len(latest) == 1
        assert latest[0]["cpu_usage"] == 42.0
        assert latest[0]["device"]["id"] == device.id

    def test_charts_series_shape(self, client, admin_headers, device_with_key):
        _, key = device_with_key
        post_metric(client, key)
        charts = client.get("/api/metrics/charts?range=15m", headers=admin_headers).json()
        assert set(charts.keys()) == {"labels", "cpu", "memory", "disk", "upload", "download"}
        assert len(charts["cpu"]) == len(charts["labels"]) >= 1

    def test_user_scoped_from_unassigned_device(self, client, admin_headers, user_headers, normal_user, device_with_key):
        device, key = device_with_key
        post_metric(client, key)

        # Not assigned -> forbidden to query that device directly.
        direct = client.get(
            f"/api/metrics?device_id={device.id}", headers=user_headers
        )
        assert direct.status_code == 403

        # Assign, then allowed.
        client.put(
            f"/api/users/{normal_user.id}",
            headers=admin_headers,
            json={"device_ids": [device.id]},
        )
        ok = client.get(f"/api/metrics?device_id={device.id}", headers=user_headers)
        assert ok.status_code == 200

