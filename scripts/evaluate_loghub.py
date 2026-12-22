"""Replay fixed Loghub research samples against both observation-only rankers.

The BGL anomaly tags are used after inference for stratification; they are not
causal labels. No raw log text or node/user identifiers are written to output.
"""
import argparse
import collections
import datetime as dt
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/api"))
from app.services.diagnosis import diagnose
from portfolio_ranker import candidate

SOURCES = {
    "HDFS": "08f7fd73e8cc48ad3fa6a6a7ae97a726a6e66634",
    "BGL": "d1020fd7c08fd50f184f60ae3dfe8e81ee069623",
}
UTC = dt.timezone.utc


def parse(name, path):
    raw = path.read_bytes()
    blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    if blob != SOURCES[name]:
        raise ValueError(f"Unexpected {name} source blob: {blob}")
    groups = collections.defaultdict(list)
    bad = 0
    for i, line in enumerate(raw.decode("utf-8").splitlines()):
        try:
            if name == "HDFS":
                date, clock, _, level, tail = line.split(maxsplit=4)
                service, message = tail.split(": ", 1)
                time = dt.datetime.strptime(date + clock, "%y%m%d%H%M%S").replace(tzinfo=UTC)
                anomaly = None
            else:
                tag, epoch, _, _, _, _, _, service, level, message = line.split(maxsplit=9)
                time = dt.datetime.fromtimestamp(int(epoch), UTC)
                anomaly = tag != "-"
            stamp = int(time.timestamp())
            groups[stamp // 300].append(({
                "timestamp": time.isoformat(), "service_id": service,
                "level": level, "message": message, "event_id": f"{name}-{i}"
            }, anomaly))
        except (ValueError, OverflowError):
            bad += 1
    if bad:
        raise ValueError(f"{name}: {bad} unparsed lines; inspect source format")
    return groups, blob


def run(name, path):
    groups, blob = parse(name, path)
    metrics = {}
    for ranker_name, ranker in (("current", diagnose), ("experimental", candidate)):
        decisions = collections.Counter()
        mechanisms = collections.Counter()
        strata = collections.defaultdict(collections.Counter)
        invalid_citations = 0
        for key, tagged in sorted(groups.items()):
            rows = [row for row, _ in tagged]
            cutoff = dt.datetime.fromtimestamp((key + 1) * 300 - 1, UTC).isoformat()
            report = ranker(f"{name}-{key}", rows, cutoff)
            decision = report["decision"]
            decisions[decision] += 1
            # Check support IDs against only evidence visible to this call.
            valid = {entry["id"] for entry in report["evidence"]
                     if "excluded_from_scoring" not in entry}
            for choice in report["candidates"]:
                invalid_citations += sum(ref not in valid for ref in choice["support"])
            if not report["uncertain"]:
                mechanisms[report["candidates"][0]["mechanism"]] += 1
            if name == "BGL":
                tag = "contains_anomaly_tag" if any(flag for _, flag in tagged) else "no_anomaly_tag"
                strata[tag]["windows"] += 1
                strata[tag]["answered"] += int(not report["uncertain"])
        if invalid_citations:
            raise AssertionError("Ranker cites unavailable evidence")
        metrics[ranker_name] = {
            "decisions": dict(decisions), "answered": decisions["ranked"],
            "top_mechanism_counts": dict(mechanisms),
            "bgl_anomaly_strata": {key: dict(value) for key, value in strata.items()},
            "invalid_support_citations": invalid_citations,
        }
    result = {"source_git_blob": blob, "lines": sum(map(len, groups.values())),
              "nonempty_five_minute_windows": len(groups), "rankers": metrics}
    if name == "BGL":
        # Independent severity-only triage baseline, not a causal diagnosis.
        confusion = collections.Counter(tp=0, fp=0, tn=0, fn=0)
        for tagged in groups.values():
            truth = any(flag for _, flag in tagged)
            alert = any(row["level"].upper() in {"ERROR", "FATAL", "CRITICAL", "ALERT", "EMERGENCY"}
                        for row, _ in tagged)
            confusion["tp" if truth and alert else "fp" if alert else "fn" if truth else "tn"] += 1
        result["severity_only_triage"] = {
            "confusion": dict(confusion),
            "precision": confusion["tp"] / max(1, confusion["tp"] + confusion["fp"]),
            "recall": confusion["tp"] / max(1, confusion["tp"] + confusion["fn"]),
            "scope": "BGL window-level anomaly tag prediction, not root cause",
        }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hdfs", required=True, type=pathlib.Path)
    parser.add_argument("--bgl", required=True, type=pathlib.Path)
    parser.add_argument("--output", required=True, type=pathlib.Path)
    args = parser.parse_args()
    result = {"scope": "historical external log replay; no production traffic or causal labels",
              "method": "fixed 5-minute windows; HDFS timestamps anchored to UTC; BGL unix seconds",
              "ranker_sha256": {
                  "current": hashlib.sha256((ROOT / "apps/api/app/services/diagnosis.py").read_bytes()).hexdigest(),
                  "experimental": hashlib.sha256((ROOT / "scripts/portfolio_ranker.py").read_bytes()).hexdigest()},
              "datasets": {"HDFS": run("HDFS", args.hdfs), "BGL": run("BGL", args.bgl)}}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result, indent=2, sort_keys=True))
