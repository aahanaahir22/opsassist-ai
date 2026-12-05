"""Observation-only diagnostic rules. No filesystem, network, or fixture identifiers."""
from collections import defaultdict
from datetime import datetime, timedelta
from hashlib import sha256
import re

RULES = {
    "connection pool exhaustion": r"queuepool limit|pool acquire timed out|no idle connections",
    "expired certificate": r"certificate (?:has )?expired|cert_has_expired",
    "provider throttling": r"\b429\b|too many requests",
    "memory exhaustion": r"oomkilled|out of memory|allocation failed",
    "cache miss burst": r"cache miss burst|cache misses surging",
}


MAX_SOURCE_AGE = timedelta(minutes=5)
HISTORICAL_OOM = re.compile(r"^\s*previous (?:pod|container)\s+(?:was\s+)?(?:oomkilled|out of memory)\b", re.I)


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
    instances = defaultdict(set)
    seen = set()
    for row in sorted(observations, key=lambda item: instant(item["timestamp"])):
        observed = instant(row["timestamp"])
        if observed > boundary:
            break
        service, message = row["service_id"], row["message"]
        source = instant(row["event_time"]) if "event_time" in row else None
        if source is not None and source > observed:
            continue
        event_id = row.get("event_id")
        parts = [incident_id, service, row["timestamp"], message]
        if event_id:
            parts.append(event_id)
        identity = "\n".join(parts)
        key = sha256(identity.encode()).hexdigest()[:20]
        dedup_key = (service, event_id) if event_id else (key,)
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        entry = {"id": key, "service": service, "time": row["timestamp"], "message": message}
        if source is not None:
            entry["event_time"] = row["event_time"]
        if source is not None and boundary - source > MAX_SOURCE_AGE:
            entry["excluded_from_scoring"] = "stale_source_time"
        elif HISTORICAL_OOM.search(message):
            entry["excluded_from_scoring"] = "historical_oom"
        evidence.append(entry)
        if "excluded_from_scoring" in entry:
            continue
        instance = row.get("instance_id")
        mechanism = row.get("healthy_mechanism")
        if instance and mechanism in RULES and boundary - (source or observed) <= MAX_SOURCE_AGE:
            healthy[service, mechanism].append((instance, key))
        for cause, pattern in RULES.items():
            if re.search(pattern, message, re.I) and cause != mechanism:
                supports[service, cause].append(key)
                if instance and boundary - (source or observed) <= MAX_SOURCE_AGE:
                    instances[service, cause].add(instance)
    candidates = []
    for (service, cause), ids in supports.items():
        counters = [key for instance, key in healthy[service, cause] if instance in instances[service, cause]]
        candidates.append({"service": service, "mechanism": cause, "support": ids, "counter": counters,
                           "rank_points": len(ids) - len(counters)})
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
        window = {key: snapshot[key] for key in (
            "cutoff", "candidates", "uncertain", "decision", "next_observation"
        )}
        window["visible_evidence_ids"] = [row["id"] for row in snapshot["evidence"]]
        window["excluded_evidence"] = {
            row["id"]: row["excluded_from_scoring"]
            for row in snapshot["evidence"] if "excluded_from_scoring" in row
        }
        windows.append(window)
    return {**report, "samples": samples, "windows": windows}
