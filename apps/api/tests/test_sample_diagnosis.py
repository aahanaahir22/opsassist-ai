from pathlib import Path
import subprocess
import sys


def test_recorded_diagnosis_matches_the_ranker_and_fixture():
    root = Path(__file__).resolve().parents[3]
    subprocess.run(
        [sys.executable, str(root / "scripts/export_sample_diagnosis.py"), "--check"],
        cwd=root,
        check=True,
    )


def test_observation_windows_and_abstention_reasons():
    import json
    from app.services.diagnosis import diagnose

    root = Path(__file__).resolve().parents[3]
    report = json.loads((root / "lib/checkout-sample-diagnosis.json").read_text())
    assert report["windows"][0]["decision"] == "no_matches"
    assert report["windows"][-1]["decision"] == "ranked"
    cutoff = report["cutoff"]

    def row(message, service="checkout"):
        return {"message": message, "service_id": service, "timestamp": cutoff}

    failure = dict(row("QueuePool limit"), instance_id="checkout-a")
    generic = dict(row("status=200"), instance_id="checkout-a")
    recovery = dict(generic, healthy_mechanism="connection pool exhaustion")
    assert diagnose("i", [failure, generic], cutoff)["decision"] == "ranked"
    assert diagnose("i", [failure, dict(recovery, instance_id="checkout-b")], cutoff)["decision"] == "ranked"
    assert diagnose("i", [failure, recovery], cutoff)["decision"] == "nonpositive"
    assert diagnose("i", [row("QueuePool limit"), row("OOMKilled","worker")], cutoff)["decision"] == "tie"
    assert diagnose("i", [row("QueuePool limit"), row("status=200","provider")], cutoff)["decision"] == "ranked"
