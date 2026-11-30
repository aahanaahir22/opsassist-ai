"""Cross-check the committed synthetic evaluation using only the standard library."""
import csv
import json
from pathlib import Path
from statistics import fmean, pstdev

ROOT = Path(__file__).resolve().parents[1]


def main():
    report = json.loads((ROOT / "data/evaluation/latest.json").read_text())
    recorded = {r["scenario_id"]: r for r in report["per_scenario"]}
    results = {}
    for path in sorted((ROOT / "data/scenarios").glob("*/metrics.csv")):
        with path.open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        metric = next(k for k in rows[0] if k not in {"timestamp", "label"})
        values = [float(row[metric]) for row in rows]
        history = values[:-1]
        spread = pstdev(history)
        score = abs(values[-1] - fmean(history)) / spread if spread else 0
        results[path.parent.name] = {
            "observations": len(rows),
            "expected": bool(int(rows[-1]["label"])),
            "detected": score >= 3,
        }
    print(json.dumps(results, indent=2))
    if results.keys() != recorded.keys() or any(
        (r["expected"], r["detected"]) !=
        (recorded[k]["expected_anomaly"], recorded[k]["detected_anomaly"])
        for k, r in results.items()
    ):
        raise SystemExit("Scenario data and recorded predictions differ")


if __name__ == "__main__":
    main()
