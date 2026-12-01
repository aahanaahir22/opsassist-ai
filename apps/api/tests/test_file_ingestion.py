import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[3]


def run_ingest(path):
    return subprocess.run(
        [sys.executable, "scripts/ingest_telemetry.py", str(path),
         "--incident-id", "verification", "--cutoff", "2026-12-01T10:00:01Z"],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )


def test_ingestion_rejects_invalid_timezone_without_exposing_the_message(tmp_path):
    path = tmp_path / "logs.jsonl"
    path.write_text('{"service_id":"checkout","timestamp":"2026-12-01T10:00:00","message":"private-log"}\n')
    response = run_ingest(path)
    assert response.returncode == 2
    assert "Line 1" in response.stderr
    assert "private-log" not in response.stderr


def test_ingestion_handles_blank_lines_deduplication_and_cutoff(tmp_path):
    path = tmp_path / "logs.jsonl"
    observed = {"service_id": "checkout", "timestamp": "2026-12-01T10:00:00Z", "message": "pool acquire timed out"}
    future = {"service_id": "worker", "timestamp": "2026-12-01T10:00:02Z", "message": "OOMKilled"}
    path.write_text("\n".join(map(json.dumps, [observed, observed, future])) + "\n\n")
    response = run_ingest(path)
    assert response.returncode == 0
    report = json.loads(response.stdout)
    assert report["decision"] == "ranked"
    assert len(report["evidence"]) == 1
    assert report["candidates"][0]["rank_points"] == 1


def test_ingestion_rejects_oversized_export(tmp_path):
    path = tmp_path / "logs.jsonl"
    path.write_bytes(b"x" * (2 * 1024 * 1024 + 1))
    response = run_ingest(path)
    assert response.returncode == 2
    assert "exceeds 2 MiB" in response.stderr


def test_real_service_drill_emits_records_and_measures_known_failures():
    process = subprocess.run(
        [sys.executable, "scripts/benchmark_service_drills.py", "--repetitions", "1"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    report = json.loads(process.stdout)
    assert report["runs"] == 5
    assert report["correct_faults"] == 3
    assert report["baseline"]["correct_faults"] == 2
    assert report["false_positives"] == 0
    assert report["baseline"]["false_positives"] == 1
    assert report["wrong_fault_diagnoses"] == 0
    assert report["baseline"]["wrong_fault_diagnoses"] == 1
    assert {tuple(row["http_statuses"]) for row in report["cases"]} == {(200,) * 4, (502,) * 4, (503,) * 4}


def test_sandbox_examples_reproduce_from_captured_inputs():
    generated = subprocess.run(
        [sys.executable, "-c",
         "import json,sys;sys.path.insert(0,'scripts');from export_drill_examples import export;print(json.dumps(export()))"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    examples = json.loads(generated.stdout)
    assert examples == json.loads((ROOT / "lib/service-drill-examples.json").read_text())
    assert [item["report"]["decision"] for item in examples] == ["ranked", "no_matches", "no_matches", "ranked"]
    assert examples[2]["case"]["expected"] is None
