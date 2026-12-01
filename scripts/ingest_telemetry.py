"""Bounded JSONL ingestion for one trusted service export and investigation window."""
import argparse
import json
from pathlib import Path

from _bootstrap import ROOT  # noqa: F401
from app.services.diagnosis import diagnose, instant

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 10_000


def read_logs(path: Path):
    with path.open("rb") as stream:
        text = stream.read(MAX_BYTES + 1)
    if len(text) > MAX_BYTES:
        raise ValueError("Log export exceeds 2 MiB")
    rows = []
    for line_number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        if len(rows) >= MAX_ROWS:
            raise ValueError("Log export exceeds 10,000 records")
        try:
            row = json.loads(line.decode("utf-8"))
            if not isinstance(row, dict):
                raise ValueError("expected a JSON object")
            for field, limit in (("service_id", 128), ("timestamp", 64), ("message", 4096)):
                value = row.get(field)
                if not isinstance(value, str) or not value.strip() or len(value) > limit:
                    raise ValueError(f"invalid {field}")
            instant(row["timestamp"])
            if "event_time" in row:
                if not isinstance(row["event_time"], str) or len(row["event_time"]) > 64:
                    raise ValueError("invalid event_time")
                instant(row["event_time"])
            if "event_id" in row and (not isinstance(row["event_id"], str)
                                      or not row["event_id"].strip() or len(row["event_id"]) > 128):
                raise ValueError("invalid event_id")
        except (ValueError, TypeError, RecursionError) as exc:
            raise ValueError(f"Line {line_number}: invalid log record") from exc
        rows.append({field: row[field] for field in ("service_id", "timestamp", "message", "event_time", "event_id") if field in row})
    return rows


def investigate_file(path, incident_id, cutoff):
    return diagnose(incident_id, read_logs(path), cutoff)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", type=Path)
    parser.add_argument("--incident-id", required=True)
    parser.add_argument("--cutoff", required=True)
    options = parser.parse_args()
    try:
        report = investigate_file(options.logs, options.incident_id, options.cutoff)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"Ingestion failed: {exc}\n")
    print(json.dumps(report, indent=2))
