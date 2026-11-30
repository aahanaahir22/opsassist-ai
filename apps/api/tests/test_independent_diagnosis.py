import json
from pathlib import Path
from shutil import copytree

from app.services.diagnosis import diagnose
from app.services.scenarios import ScenarioLoader


def test_observations_without_evaluator_and_time_boundary(tmp_path):
    source = Path(__file__).resolve().parents[3] / "data/scenarios/checkout_pool_exhaustion"
    target = tmp_path / "renamed"
    copytree(source, target)
    for name in ("expected_evidence.json", "ground_truth.json"):
        (target / name).unlink()
    loader = ScenarioLoader(tmp_path)
    logs = loader.observations("renamed")["logs"]
    early = diagnose("incident-a", logs, "2026-08-29T09:42:00Z")
    assert early["uncertain"] and not early["evidence"]
    end = "2026-08-29T09:44:00Z"
    result = diagnose("incident-a", logs, end)
    (target / "ground_truth.json").write_text(json.dumps({"cause": "invented"}))
    assert result == diagnose("incident-a", loader.observations("renamed")["logs"], end)
    assert result["candidates"][0]["mechanism"] == "connection pool exhaustion"
    references = {e["id"] for e in result["evidence"]}
    assert all(set(c["support"] + c["counter"]) <= references for c in result["candidates"])
    assert references.isdisjoint({e["id"] for e in diagnose("incident-b", logs, end)["evidence"]})
    altered = [dict(logs[0], message="certificate expired")]
    assert diagnose("incident-a", altered, end)["candidates"][0]["mechanism"] == "expired certificate"
    altered.append(dict(logs[1], message="OOMKilled"))
    assert diagnose("incident-a", altered, end)["uncertain"]
