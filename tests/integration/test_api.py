"""
Integration test — End-to-end test via API.
Tests the full pipeline: design → run (mock) → compare → report.

Run: pytest tests/integration/test_api.py -v
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    from aigl.api.app import app
    return TestClient(app)


class TestAPIHealth:
    def test_root(self, client):
        r = client.get("/")
        assert r.status_code == 200
        assert "AI Governance Lab" in r.json()["name"]

    def test_health(self, client):
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"


class TestGovernanceAPI:
    def test_list_rules(self, client):
        r = client.get("/api/v1/governance/library")
        assert r.status_code == 200
        rules = r.json()["rules"]
        assert len(rules) == 7
        ids = [rule["rule_id"] for rule in rules]
        assert "econ_001" in ids
        assert "safe_001" in ids

    def test_compile_rule_invalid_no_body(self, client):
        r = client.post("/api/v1/governance/compile", json={})
        assert r.status_code == 422  # Validation error


class TestExperimentsAPI:
    def test_design_rct(self, client):
        r = client.post("/api/v1/experiments/design", json={
            "type": "rct",
            "treatment_rules": ["econ_001", "trans_001"],
            "days": 5,
            "replications": 2,
            "name": "api_test",
        })
        assert r.status_code == 200
        data = r.json()
        assert data["type"] == "rct"
        assert data["total_runs"] == 4  # 2 conditions × 2 reps
        assert len(data["conditions"]) == 2

    def test_design_factorial(self, client):
        r = client.post("/api/v1/experiments/design", json={
            "type": "factorial",
            "treatment_rules": ["econ_001", "trans_001", "safe_001"],
            "days": 3,
            "replications": 1,
        })
        assert r.status_code == 200
        data = r.json()
        assert data["total_runs"] == 8  # 2^3 = 8 conditions × 1 rep

    def test_list_experiments(self, client):
        r = client.get("/api/v1/experiments")
        assert r.status_code == 200
        assert "experiments" in r.json()


class TestWorldsAPI:
    def test_list_worlds(self, client):
        r = client.get("/api/v1/worlds")
        assert r.status_code == 200
        data = r.json()
        assert data["count"] > 0
        assert "name" in data["worlds"][0]

    def test_get_world(self, client):
        # Get first world from list
        worlds = client.get("/api/v1/worlds").json()["worlds"]
        if worlds:
            name = worlds[0]["name"]
            r = client.get(f"/api/v1/worlds/{name}")
            assert r.status_code == 200

    def test_get_nonexistent_world(self, client):
        r = client.get("/api/v1/worlds/nonexistent_xyz")
        assert r.status_code == 404

    def test_get_world_trace(self, client):
        worlds = client.get("/api/v1/worlds").json()["worlds"]
        if worlds:
            name = worlds[0]["name"]
            r = client.get(f"/api/v1/worlds/{name}/trace?limit=5")
            assert r.status_code in (200, 404)  # 404 if no trace data


class TestModelsAPI:
    def test_list_models(self, client):
        r = client.get("/api/v1/models")
        assert r.status_code == 200
        data = r.json()
        assert data["count"] == 20
        providers = set(m["provider"] for m in data["models"])
        assert "bailian" in providers
        assert "yunhe" in providers


class TestAnalysisAPI:
    def test_causal_analysis(self, client):
        # Find a world with crimes
        worlds = client.get("/api/v1/worlds").json()["worlds"]
        crime_worlds = [w for w in worlds if w.get("total_crimes", 0) > 0]
        if crime_worlds:
            name = crime_worlds[0]["name"]
            r = client.post(f"/api/v1/analysis/causal/{name}")
            assert r.status_code == 200
            assert "causal_chains" in r.json()

    def test_causal_nonexistent(self, client):
        r = client.post("/api/v1/analysis/causal/nonexistent_xyz")
        assert r.status_code == 404
