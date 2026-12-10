from datetime import UTC, datetime, timedelta
from app.services.policy import PolicyEngine
from app.services.fresh import sample_after_action


def test_correctly_signed_expired_approval(monkeypatch):
    engine = PolicyEngine("test")
    class OldClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(UTC) - timedelta(hours=1)
    with monkeypatch.context() as patch:
        patch.setattr("app.services.policy.datetime", OldClock)
        old = engine.approve("sim", "operator", "incident_commander", True)
    assert not engine.verify_approval(old)


def test_sampler_measures_capacity_instead_of_prediction():
    healthy = sample_after_action(847, True)
    unhealthy = sample_after_action(847, False)
    assert all(row["error_rate_pct"] == 0 for row in healthy)
    assert all(row["error_rate_pct"] > 1 for row in unhealthy)
    assert len({row["simulator_tick"] for row in healthy}) == 3


def test_verification_rejects_stale_missing_and_unhealthy_windows():
    from fastapi.testclient import TestClient
    from app.db.base import SessionLocal
    from app.db.models import Execution
    from app.main import app
    from app.schemas.models import ActionType

    with TestClient(app) as client:
        for name, windows in [
            ("missing", []),
            ("stale", [dict(row, observed_at=0) for row in sample_after_action(8, True)]),
            ("unhealthy", sample_after_action(8, False)),
        ]:
            incident = client.post("/api/v1/incidents/simulate", json={"scenario_id":"fresh","seed":847}).json()
            prefix = "/api/v1/incidents/" + incident["id"]
            client.post(prefix+"/investigate").raise_for_status()
            simulation = client.post(prefix+"/simulate-action",json={"action_type":ActionType.SCALE,"target_service":"checkout"}).json()
            execution = client.post(prefix+"/execute",json={"simulation_id":simulation["id"],"idempotency_key":incident["id"]+name}).json()
            if name == "unhealthy":
                windows = sample_after_action(8, False)
            with SessionLocal() as db:
                record = db.get(Execution, execution["id"])
                record.result = {**record.result,"post_action_telemetry":windows}
                db.commit()
            result = client.post(prefix+"/verify",params={"execution_id":execution["id"]}).json()
            assert result["state"] == "FAILED"


def test_signed_approval_binds_simulation_and_evidence():
    from fastapi.testclient import TestClient
    from app.db.base import SessionLocal
    from app.db.models import Incident, SimulationRun
    from app.main import app

    with TestClient(app) as client:
        incident = client.post("/api/v1/incidents/simulate", json={"scenario_id": "fresh", "seed": 847})
        incident_id = incident.raise_for_status().json()["id"]
        prefix = f"/api/v1/incidents/{incident_id}"
        client.post(prefix + "/investigate").raise_for_status()
        simulation = client.post(prefix + "/simulate-action", json={
            "action_type": "rollback_deployment", "target_service": "checkout",
        }).raise_for_status().json()
        assert len(simulation["evidence_revision"]) == 64
        sim_id = simulation["id"]
        approval_payload = {"simulation_id": sim_id, "actor_id": "test",
                            "actor_role": "incident_commander", "acknowledgement": True}
        approval = client.post(prefix + "/approve", json=approval_payload).raise_for_status().json()
        execute = {"simulation_id": sim_id, "approval_id": approval["id"],
                   "idempotency_key": f"revision-test-{incident_id}"}

        with SessionLocal() as db:
            record = db.get(SimulationRun, sim_id)
            original = record.result
            record.result = {**original, "action": {**original["action"], "parameters": {"version": "changed"}}}
            db.commit()
        assert client.post(prefix + "/execute", json=execute).json()["error"]["code"] == "POLICY_INVALID_SIGNATURE"

        with SessionLocal() as db:
            db.get(SimulationRun, sim_id).result = original
            row = db.get(Incident, incident_id)
            row.state = {**row.state, "diagnosis": {**row.state["diagnosis"], "next_observation": "New evidence."}}
            db.commit()
        assert client.post(prefix + "/execute", json=execute).json()["error"]["code"] == "EVIDENCE_CHANGED"
        assert client.post(prefix + "/approve", json=approval_payload).status_code == 409
        audit = client.get(prefix + "/audit").raise_for_status().json()
        assert not any(row["event_type"] == "execution.completed" for row in audit)
