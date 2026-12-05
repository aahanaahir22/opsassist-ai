import os
from pathlib import Path

os.environ.setdefault("OPSASSIST_DATABASE_URL", "sqlite:///./test_opsassist.db")
os.environ["OPSASSIST_DATA_DIR"] = str(Path(__file__).resolve().parents[3] / "data")

from fastapi.testclient import TestClient

from app.main import app


def test_health_and_complete_checkout_workflow() -> None:
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/api/v1/ready").status_code == 200
        incident = client.post("/api/v1/incidents/simulate", json={"scenario_id": "checkout_pool_exhaustion", "seed": 847}).json()
        incident_id = incident["id"]
        investigated = client.post(f"/api/v1/incidents/{incident_id}/investigate")
        assert investigated.status_code == 200
        assert investigated.json()["incident"]["hypotheses"][0]["score"] > 0
        simulation = client.post(f"/api/v1/incidents/{incident_id}/simulate-action", json={"action_type":"rollback_deployment","target_service":"checkout","parameters":{"target_version":"v2.18.0"},"seed":847}).json()
        approval = client.post(f"/api/v1/incidents/{incident_id}/approve", json={"simulation_id":simulation["id"],"actor_id":"test-commander","actor_role":"incident_commander","acknowledgement":True}).json()
        execution = client.post(f"/api/v1/incidents/{incident_id}/execute", json={"simulation_id":simulation["id"],"approval_id":approval["id"],"idempotency_key":f"checkout-e2e-{incident_id}"}).json()
        verified = client.post(f"/api/v1/incidents/{incident_id}/verify", params={"execution_id": execution["id"]}).json()
        assert verified["state"] == "VERIFIED"
        assert client.get(f"/api/v1/incidents/{incident_id}/postmortem").status_code == 404
        postmortem = client.post(f"/api/v1/incidents/{incident_id}/postmortem").json()
        assert postmortem["citations"]
        update = client.patch(f"/api/v1/incidents/{incident_id}/postmortem", json={"version": 1, "summary": "Reviewed"}).json()
        assert update["version"] == 2
        assert client.patch(f"/api/v1/incidents/{incident_id}/postmortem", json={"version": 1, "summary": "Stale"}).status_code == 409


def test_prohibited_action_is_blocked_even_without_frontend() -> None:
    with TestClient(app) as client:
        incident = client.post("/api/v1/incidents/simulate", json={"scenario_id": "checkout_pool_exhaustion"}).json()
        client.post(f"/api/v1/incidents/{incident['id']}/investigate")
        response = client.post(f"/api/v1/incidents/{incident['id']}/simulate-action", json={"action_type":"delete_database","target_service":"checkout"})
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "POLICY_ACTION_PROHIBITED"


def test_revision_and_telemetry_keep_old_cutoff_and_disable_stale_simulation() -> None:
    with TestClient(app) as client:
        incident = client.post("/api/v1/incidents/simulate", json={"scenario_id": "fresh", "seed": 847}).json()
        prefix = f"/api/v1/incidents/{incident['id']}"
        first = client.post(prefix+"/investigate").json()["incident"]["diagnosis"]
        simulation = client.post(prefix+"/simulate-action", json={
            "action_type": "increase_connection_pool", "target_service": "checkout", "parameters": {"capacity": 8},
        }).json()
        assert simulation["investigation_revision"] == first["investigation_revision"]
        client.post("/api/v1/telemetry/logs", json={
            "service_id": "checkout", "payload": {"incident_id": incident["id"], "message": "QueuePool limit"},
        }).raise_for_status()
        historical = client.post(prefix+"/investigate", params={"cutoff": first["cutoff"]}).json()["incident"]["diagnosis"]
        assert historical["candidates"] == first["candidates"]
        assert historical["evidence"] == first["evidence"]
        assert client.get(prefix).json()["diagnosis"] == first
        second = client.post(prefix+"/investigate").json()["incident"]["diagnosis"]
        assert len(second["evidence"]) == len(first["evidence"]) + 1
        assert second["investigation_revision"] != first["investigation_revision"]
        ack = {"simulation_id": simulation["id"], "actor_id": "example", "actor_role": "operator", "acknowledgement": True}
        assert client.post(prefix+"/approve", json=ack).json()["error"]["code"] == "STALE_SIMULATION"
        current = client.post(prefix+"/simulate-action", json={
            "action_type": "increase_connection_pool", "target_service": "checkout", "parameters": {"capacity": 8},
        }).json()
        ack["simulation_id"] = current["id"]
        approval = client.post(prefix+"/approve", json=ack).json()
        execution = client.post(prefix+"/execute", json={
            "simulation_id": current["id"], "approval_id": approval["id"], "idempotency_key": f"retry-{incident['id']}",
        }).json()
        first_verification = client.post(prefix+"/verify", params={"execution_id": execution["id"]}).json()
        assert first_verification["state"] == "FAILED"
        assert client.post(prefix+"/verify", params={"execution_id": execution["id"]}).json() == first_verification
        client.post(prefix+"/investigate").raise_for_status()
        assert client.get(prefix).json()["status"] == "FAILED"
        assert sum(row["event_type"] == "verification.failed" for row in client.get(prefix+"/audit").json()) == 1


def test_api_serves_versioned_benchmark_snapshot() -> None:
    with TestClient(app) as client:
        report = client.get("/api/v1/evaluations").raise_for_status().json()
        assert report["source_revision"].startswith("1c71892")
        assert report["aggregate"]["drill_correct_faults"] == 36
        assert report["aggregate"]["drill_fault_abstentions"] == 12
