"""Small authored incident challenge; each topology and log template belongs to one split."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/api"))
from app.services.diagnosis import diagnose


def evaluate(split):
    corpus = json.loads((ROOT / "data/evaluation/incident-challenge.json").read_text())
    labels = json.loads((ROOT / "data/evaluation/incident-labels.json").read_text())
    seen = set()
    rows = []
    for case in corpus:
        pattern = tuple(log["message"].lower() for log in case["logs"])
        if pattern in seen:
            raise ValueError("Duplicate observation template")
        seen.add(pattern)
        if case["split"] != split:
            continue
        report = diagnose(case["id"], case["logs"], case["cutoff"])
        expected = labels[case["id"]]
        options = [[c["service"], c["mechanism"]] for c in report["candidates"]]
        prediction = None if report["uncertain"] else options[0]
        baseline_service = next((l["service_id"] for l in case["logs"] if l["level"] != "INFO"), None)
        rows.append({"id": case["id"], "expected": expected, "prediction": prediction,
                     "correct_decision": prediction == expected, "top3_hit": expected in options[:3],
                     "answered": prediction is not None, "baseline_service": baseline_service,
                     "baseline_service_hit": bool(expected and baseline_service == expected[0]),
                     "top_service_hit": bool(expected and prediction and prediction[0] == expected[0])})
    known = [r for r in rows if r["expected"]]
    answered = [r for r in rows if r["answered"]]
    return {"split":split, "n":len(rows), "answerable":len(known), "answered":len(answered),
            "top1_hits":sum(r["correct_decision"] for r in known), "top3_hits":sum(r["top3_hit"] for r in known),
            "correct_among_answered":sum(r["correct_decision"] for r in answered),
            "cases":rows, "engine_sha256":hashlib.sha256((ROOT/"apps/api/app/services/diagnosis.py").read_bytes()).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=["development","validation","test"])
    print(json.dumps(evaluate(parser.parse_args().split), indent=2))
