"""Export auditable sandbox examples from captured, versioned HTTP drill logs."""
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from _bootstrap import ROOT
from ingest_telemetry import investigate_file

PUBLIC = ROOT / "public" / "engineering"
EXAMPLES = {
    "pool-1": "Pool timeout · correct diagnosis",
    "opaque-1": "Generic error · abstention",
    "control-1": "Healthy checkout · historical error ignored",
    "pool_with_retried_history-2": "Pool outage · stale replay excluded",
}


def export():
    summary = json.loads((PUBLIC / "freshness-drills.json").read_text())
    cases = {row["id"]: row for row in summary["cases"]}
    output = []
    with ZipFile(PUBLIC / "freshness-logs.zip") as logs, TemporaryDirectory() as directory:
        for key, title in EXAMPLES.items():
            case = cases[key]
            path = Path(directory) / f"{key}.jsonl"
            path.write_bytes(logs.read(path.name))
            report = investigate_file(path, key, case["cutoff"])
            leading = report["candidates"][0] if not report["uncertain"] else None
            prediction = [leading["service"], leading["mechanism"]] if leading else None
            if prediction != case["prediction"]:
                raise ValueError(f"Stored prediction disagrees with captured logs for {key}")
            output.append({"title": title, "case": case, "report": report})
    return output


if __name__ == "__main__":
    path = ROOT / "lib" / "service-drill-examples.json"
    with io.open(path, "w", encoding="utf-8") as stream:
        json.dump(export(), stream, indent=2)
        stream.write("\n")
