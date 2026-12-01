"""Build the offline sandbox report with the same scorer as the public API."""
import argparse
import json
from pathlib import Path

from _bootstrap import ROOT
from app.services.diagnosis import diagnosis_report


def generate():
    fixture = json.loads((ROOT / "lib" / "checkout-replay.json").read_text())
    samples = fixture["samples"]
    return diagnosis_report("recorded-checkout", fixture["logs"], samples[-1]["time"], samples)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    path = ROOT / "lib" / "checkout-sample-diagnosis.json"
    data = json.dumps(generate(), indent=2) + "\n"
    if not args.check:
        path.write_text(data)
    elif path.read_text() != data:
        raise SystemExit("Regenerate with python scripts/export_sample_diagnosis.py")
