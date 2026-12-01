"""Observation-only diagnostic rules. No filesystem, network, or fixture identifiers."""
from collections import defaultdict
from datetime import datetime
from hashlib import sha256
import re

RULES = {
    "connection pool exhaustion": r"queuepool limit|pool acquire timed out|no idle connections",
    "expired certificate": r"certificate (?:has )?expired|cert_has_expired",
    "provider throttling": r"\b429\b|too many requests",
    "memory exhaustion": r"oomkilled|out of memory|allocation failed",
    "cache miss burst": r"cache miss burst|cache misses surging",
}


def instant(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("Observation timestamps require a timezone")
    return parsed


def diagnose(incident_id, observations, cutoff):
    boundary = instant(cutoff)
    evidence = []
    supports = defaultdict(list)
    healthy = defaultdict(list)
    for row in sorted(observations, key=lambda item: instant(item["timestamp"])):
        if instant(row["timestamp"]) > boundary:
            continue
        service, message = row["service_id"], row["message"]
        identity = "\n".join([incident_id, service, row["timestamp"], message])
        key = sha256(identity.encode()).hexdigest()[:20]
        if any(item["id"] == key for item in evidence):
            continue
        evidence.append({"id": key, "service": service, "time": row["timestamp"], "message": message})
        if re.search(r"status=200\b|health check passed", message, re.I):
            healthy[service].append(key)
        for cause, pattern in RULES.items():
            if re.search(pattern, message, re.I):
                supports[service, cause].append(key)
    candidates = [
        {"service": service, "mechanism": cause, "support": ids, "counter": healthy[service],
         "rank_points": len(ids) - len(healthy[service])}
        for (service, cause), ids in supports.items()
    ]
    candidates.sort(key=lambda x: (-x["rank_points"], x["service"], x["mechanism"]))
    if not candidates:
        decision = "no_matches"
    elif candidates[0]["rank_points"] <= 0:
        decision = "nonpositive"
    elif len(candidates) > 1 and candidates[0]["rank_points"] == candidates[1]["rank_points"]:
        decision = "tie"
    else:
        decision = "ranked"
    uncertain = decision != "ranked"
    return {"incident_id": incident_id, "cutoff": cutoff, "candidates": candidates,
            "uncertain": uncertain, "decision": decision, "evidence": evidence,
            "next_observation": "Inspect per-instance traces and resource counters at the first failing call." if uncertain
            else "Compare the implicated instance with a healthy peer over the same time window."}



def diagnosis_report(incident_id, observations, cutoff, samples):
    """Server-scored prefixes at the timestamps available in the latency chart."""
    report = diagnose(incident_id, observations, cutoff)
    windows = []
    for sample in samples:
        snapshot = diagnose(incident_id, observations, sample["time"])
        windows.append({key: snapshot[key] for key in (
            "cutoff", "candidates", "uncertain", "decision", "next_observation"
        )})
    return {**report, "samples": samples, "windows": windows}
