"""Export observable checkout telemetry for the public, offline incident replay."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/scenarios/checkout_pool_exhaustion"


def export():
    with (SOURCE / "metrics.csv").open(newline="") as stream:
        samples = [
            {"time": row["timestamp"], "latency": float(row["checkout.p95_latency_ms"])}
            for row in csv.DictReader(stream)
        ]
    logs = sorted(
        (json.loads(line) for line in (SOURCE / "logs.jsonl").read_text().splitlines() if line),
        key=lambda row: row["timestamp"],
    )
    return {"samples": samples, "logs": logs}


if __name__ == "__main__":
    (ROOT / "lib/checkout-replay.json").write_text(json.dumps(export(), indent=2) + "\n")
