"""
Integration tests for Connection Service API using fakeredis.
Tests the full HTTP flow without Docker/real Redis.
"""

import json
import asyncio
import pytest
import fakeredis.aioredis

from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def fake_redis(monkeypatch):
    fake = fakeredis.aioredis.FakeRedis(decode_responses=True)
    import app.redis_client as rc
    monkeypatch.setattr(rc, "_redis", fake)
    return fake


@pytest.fixture
def client():
    from app.main import app
    return TestClient(app)


def _seed_policy(fake_redis, policy_id, conditions, action):
    policy_data = json.dumps({
        "policy_id": policy_id,
        "conditions": conditions,
        "action": action,
    })
    loop = asyncio.get_event_loop()
    loop.run_until_complete(fake_redis.set(f"policy:{policy_id}", policy_data))
    loop.run_until_complete(fake_redis.sadd("policies:index", policy_id))


class TestHealthEndpoint:
    def test_health(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["service"] == "connection-service"
        assert "ai_queue_depth" in body


class TestSubmitConnection:
    def test_block_policy_returns_immediately(self, client, fake_redis):
        _seed_policy(fake_redis, "P-BLOCK", [
            {"field": "destination_port", "operator": "==", "value": "443"},
        ], "block")

        resp = client.post("/connections", json={
            "source_ip": "192.168.1.10",
            "destination_ip": "10.0.0.5",
            "destination_port": 443,
            "protocol": "TCP",
            "timestamp": "2025-04-30T12:34:56Z",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["decision"] == "block"
        assert data["matched_policy"] == "P-BLOCK"
        assert data["anomaly_score"] is None

    def test_allow_policy_returns_immediately(self, client, fake_redis):
        _seed_policy(fake_redis, "P-ALLOW", [
            {"field": "source_ip", "operator": "==", "value": "10.0.0.1"},
            {"field": "destination_port", "operator": "==", "value": "80"},
        ], "allow")

        resp = client.post("/connections", json={
            "source_ip": "10.0.0.1",
            "destination_ip": "10.0.0.5",
            "destination_port": 80,
            "protocol": "TCP",
            "timestamp": "2025-04-30T12:34:56Z",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["decision"] == "allow"
        assert data["matched_policy"] == "P-ALLOW"

    def test_no_policy_falls_to_ai_with_degradation(self, client, fake_redis):
        """No policy match and no AI worker → timeout → graceful degradation."""
        import app.config as cfg
        original = cfg.AI_RESULT_TIMEOUT
        cfg.AI_RESULT_TIMEOUT = 1

        try:
            resp = client.post("/connections", json={
                "source_ip": "203.0.113.50",
                "destination_ip": "10.0.0.5",
                "destination_port": 9999,
                "protocol": "UDP",
                "timestamp": "2025-04-30T12:34:56Z",
            })
            assert resp.status_code == 200
            data = resp.json()
            assert data["decision"] in ("allow", "alert", "block")
            assert data["anomaly_score"] is not None
            assert data["matched_policy"] is None
        finally:
            cfg.AI_RESULT_TIMEOUT = original

    def test_response_has_connection_id(self, client, fake_redis):
        _seed_policy(fake_redis, "P-X", [
            {"field": "protocol", "operator": "==", "value": "TCP"},
        ], "allow")

        resp = client.post("/connections", json={
            "source_ip": "192.168.1.1",
            "destination_ip": "10.0.0.5",
            "destination_port": 80,
            "protocol": "TCP",
            "timestamp": "2025-04-30T12:34:56Z",
        })
        data = resp.json()
        assert "connection_id" in data
        assert len(data["connection_id"]) == 36  # UUID format


class TestGetConnection:
    def test_get_after_submit(self, client, fake_redis):
        _seed_policy(fake_redis, "P-001", [
            {"field": "destination_port", "operator": "==", "value": "22"},
        ], "block")

        resp = client.post("/connections", json={
            "source_ip": "192.168.1.10",
            "destination_ip": "10.0.0.5",
            "destination_port": 22,
            "protocol": "TCP",
            "timestamp": "2025-04-30T12:34:56Z",
        })
        conn_id = resp.json()["connection_id"]

        get_resp = client.get(f"/connections/{conn_id}")
        assert get_resp.status_code == 200
        assert get_resp.json()["connection_id"] == conn_id
        assert get_resp.json()["decision"] == "block"

    def test_get_nonexistent_returns_404(self, client):
        resp = client.get("/connections/nonexistent-uuid")
        assert resp.status_code == 404
