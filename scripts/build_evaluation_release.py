"""Publish the reviewed benchmark snapshot without the legacy fixture scores."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "public/engineering"


def read(name):
    return json.loads((RAW / name).read_text())


def main():
    drills = read("freshness-drills.json")
    challenge = read("diagnosis.json")
    report = {
        "dataset_version": "review-2026-12-05",
        "seed": 20260829,
        "generated_at": "2026-12-05T00:00:00Z",
        "source_revision": "1c718924c95a975f8a31255e29136412c6c9b065",
        "aggregate": {
            "drill_correct_faults": drills["correct_faults"],
            "drill_fault_runs": drills["fault_runs"],
            "drill_healthy_runs": drills["healthy_runs"],
            "drill_healthy_false_alerts": drills["false_positives"],
            "drill_healthy_abstentions": drills["healthy_runs"] - drills["false_positives"],
            "drill_fault_abstentions": drills["abstentions"] - drills["healthy_runs"] + drills["false_positives"],
            "challenge_first_choice_correct": challenge["top1_hits"],
            "challenge_answerable": challenge["answerable"],
            "challenge_answered": challenge["answered"],
            "challenge_total": challenge["n"],
        },
        "per_scenario": challenge["cases"],
        "benchmarks": {
            "paired_drills": {k: v for k, v in drills.items() if k != "cases"},
            "challenge": {k: v for k, v in challenge.items() if k != "cases"},
            "reproduction": ["python scripts/benchmark_service_drills.py", "python scripts/evaluate_diagnosis.py test"],
            "raw_outputs": ["freshness-drills.json", "diagnosis.json", "freshness-logs.zip"],
        },
    }
    (ROOT / "data/evaluation/review-release.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
