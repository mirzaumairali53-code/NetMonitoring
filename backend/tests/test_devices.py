"""Device management + API-key authentication tests."""

from __future__ import annotations


class TestCreateDevice:
    def test_create_returns_key_once(self, client, admin_headers):
        response = client.post(
            "/api/devices",
            headers=admin_headers,
            json={
                "name": "Accounting PC",
                "hostname": "ACC-PC-01",
                "ip_address": "192.168.1.50",
                "operating_system": "Windows 11 Pro",
            },
        )
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["api_key"].startswith("nm_")
        assert body["status"] == "OFFLINE"

        listing = client.get("/api/devices", headers=admin_headers).json()
        assert all("api_key" not in item for item in listing["items"])

    def test_non_admin_cannot_create(self, client, user_headers):
        response = client.post(
            "/api/devices",
            headers=user_headers,
            json={"name": "x", "hostname": "x-host"},
        )
        assert response.status_code == 403

    def test_invalid_ip_rejected(self, client, admin_headers):
        response = client.post(
            "/api/devices",
            headers=admin_headers,
            json={"name": "bad ip", "hostname": "h1", "ip_address": "999.999.1.1"},
        )
        assert response.status_code == 422


class TestUpdateDelete:
    def test_update_fields(self, client, admin_headers, device_with_key):
        device, _ = device_with_key
        response = client.put(
            f"/api/devices/{device.id}",
            headers=admin_headers,
            json={"name": "Renamed PC", "operating_system": "Windows Server 2022"},
        )
        assert response.status_code == 200
        assert response.json()["name"] == "Renamed PC"
        assert response.json()["operating_system"] == "Windows Server 2022"

    def test_delete_is_soft(self, client, db_session, admin_headers, device_with_key):
        device, key = device_with_key
        response = client.delete(f"/api/devices/{device.id}", headers=admin_headers)
        assert response.status_code == 200

        # Agent access revoked immediately.
        metrics = client.post(
            "/api/metrics",
            headers={"X-API-Key": key},
            json={"cpu_usage": 10, "memory_usage": 20, "disk_usage": 30},
        )
        assert metrics.status_code == 401

    def test_get_unknown_device_404(self, client, admin_headers):
        assert client.get("/api/devices/424242", headers=admin_headers).status_code == 404


class TestApiKeyRotation:
    def test_rotate_key_invalidates_old(self, client, admin_headers, device_with_key):
        device, old_key = device_with_key

        def send(key: str):
            return client.post(
                "/api/metrics",
                headers={"X-API-Key": key},
                json={"cpu_usage": 5, "memory_usage": 5, "disk_usage": 5},
            )

        assert send(old_key).status_code == 201

        rotated = client.post(f"/api/devices/{device.id}/rotate-key", headers=admin_headers)
        assert rotated.status_code == 200
        new_key = rotated.json()["api_key"]
        assert new_key.startswith("nm_") and new_key != old_key

        assert send(old_key).status_code == 401
        assert send(new_key).status_code == 201


class TestAgentAuthentication:
    def test_missing_api_key_header(self, client):
        response = client.post(
            "/api/metrics",
            json={"cpu_usage": 10, "memory_usage": 20, "disk_usage": 30},
        )
        assert response.status_code == 401

    def test_invalid_api_key_rejected(self, client):
        response = client.post(
            "/api/metrics",
            headers={"X-API-Key": "nm_totally-invalid-key"},
            json={"cpu_usage": 10, "memory_usage": 20, "disk_usage": 30},
        )
        assert response.status_code == 401

    def test_api_key_not_accepted_via_query_string(self, client, admin_headers, device_with_key):
        """Security: keys must travel in the header, not the URL."""
        device, key = device_with_key
        response = client.post(
            f"/api/metrics?api_key={key}",
            json={"cpu_usage": 10, "memory_usage": 20, "disk_usage": 30},
        )
        assert response.status_code == 401


class TestRoleScoping:
    def test_user_sees_only_assigned_devices(
        self, client, db_session, admin_headers, user_headers, normal_user
    ):
        a = client.post(
            "/api/devices", headers=admin_headers, json={"name": "A", "hostname": "a"}
        ).json()
        client.post("/api/devices", headers=admin_headers, json={"name": "B", "hostname": "b"})

        assign = client.put(
            f"/api/users/{normal_user.id}",
            headers=admin_headers,
            json={"device_ids": [a["id"]]},
        )
        assert assign.status_code == 200

        visible = client.get("/api/devices", headers=user_headers).json()
        names = [d["name"] for d in visible["items"]]
        assert names == ["A"]

        hidden = client.get("/api/devices/999999", headers=user_headers)
        assert hidden.status_code in (403, 404)

