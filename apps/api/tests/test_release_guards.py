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
    healthy = sample_after_action(847, 28)
    unhealthy = sample_after_action(847, 8)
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
            ("stale", [dict(row, observed_at=0) for row in sample_after_action(8, 28)]),
            ("unhealthy", sample_after_action(8, 8)),
        ]:
            incident = client.post("/api/v1/incidents/simulate", json={"scenario_id":"fresh","seed":847}).json()
            prefix = "/api/v1/incidents/" + incident["id"]
            client.post(prefix+"/investigate").raise_for_status()
            simulation = client.post(prefix+"/simulate-action",json={"action_type":ActionType.SCALE,"target_service":"checkout"}).json()
            execution = client.post(prefix+"/execute",json={"simulation_id":simulation["id"],"idempotency_key":incident["id"]+name}).json()
            if name == "unhealthy":
                windows = sample_after_action(8, 8)
            with SessionLocal() as db:
                record = db.get(Execution, execution["id"])
                record.result = {**record.result,"post_action_telemetry":windows}
                db.commit()
            result = client.post(prefix+"/verify",params={"execution_id":execution["id"]}).json()
            assert result["state"] == ("FAILED" if name == "unhealthy" else "VERIFYING")
