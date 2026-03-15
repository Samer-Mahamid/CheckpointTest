"""Integration tests for the Policy Service API using fakeredis."""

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


SAMPLE_POLICY = {
    "policy_id": "P-001",
    "conditions": [
        {"field": "destination_port", "operator": "==", "value": "443"},
        {"field": "source_ip", "operator": "==", "value": "192.168.1.10"},
    ],
    "action": "block",
}


class TestCreatePolicy:
    def test_create_returns_201(self, client):
        resp = client.post("/policies", json=SAMPLE_POLICY)
        assert resp.status_code == 201
        data = resp.json()
        assert data["policy_id"] == "P-001"
        assert data["action"] == "block"
        assert len(data["conditions"]) == 2

    def test_duplicate_returns_409(self, client):
        client.post("/policies", json=SAMPLE_POLICY)
        resp = client.post("/policies", json=SAMPLE_POLICY)
        assert resp.status_code == 409

    def test_invalid_field_returns_422(self, client):
        bad = {
            "policy_id": "P-BAD",
            "conditions": [
                {"field": "invalid_field", "operator": "==", "value": "x"}
            ],
            "action": "block",
        }
        resp = client.post("/policies", json=bad)
        assert resp.status_code == 422

    def test_invalid_action_returns_422(self, client):
        bad = {
            "policy_id": "P-BAD",
            "conditions": [
                {"field": "source_ip", "operator": "==", "value": "10.0.0.1"}
            ],
            "action": "destroy",
        }
        resp = client.post("/policies", json=bad)
        assert resp.status_code == 422


class TestUpdatePolicy:
    def test_update_existing(self, client):
        client.post("/policies", json=SAMPLE_POLICY)
        resp = client.put("/policies/P-001", json={
            "conditions": [
                {"field": "destination_port", "operator": "!=", "value": "443"},
            ],
            "action": "alert",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["action"] == "alert"
        assert data["conditions"][0]["operator"] == "!="

    def test_update_nonexistent_returns_404(self, client):
        resp = client.put("/policies/P-GHOST", json={
            "conditions": [
                {"field": "source_ip", "operator": "==", "value": "10.0.0.1"}
            ],
            "action": "block",
        })
        assert resp.status_code == 404


class TestGetPolicy:
    def test_get_existing(self, client):
        client.post("/policies", json=SAMPLE_POLICY)
        resp = client.get("/policies/P-001")
        assert resp.status_code == 200
        assert resp.json()["policy_id"] == "P-001"

    def test_get_nonexistent_returns_404(self, client):
        resp = client.get("/policies/P-GHOST")
        assert resp.status_code == 404


class TestListPolicies:
    def test_list_empty(self, client):
        resp = client.get("/policies")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_list_multiple(self, client):
        client.post("/policies", json=SAMPLE_POLICY)
        client.post("/policies", json={
            "policy_id": "P-002",
            "conditions": [
                {"field": "protocol", "operator": "==", "value": "UDP"}
            ],
            "action": "alert",
        })
        resp = client.get("/policies")
        assert resp.status_code == 200
        policies = resp.json()
        assert len(policies) == 2
        ids = {p["policy_id"] for p in policies}
        assert ids == {"P-001", "P-002"}
