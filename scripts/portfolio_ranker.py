"""Evaluation-only diagnostic candidate using the production evidence boundary."""
from collections import defaultdict
import re

from app.services.diagnosis import RULES, diagnose

ADDITIONAL = {
    "connection pool exhaustion": r"database connections are busy|connection checkout deadline|idle slots depleted|free db connection|connection lease queue saturated|connection pool at capacity",
    "expired certificate": r"certificate.{0,32}(?:validity (?:ended|window)|notafter exceeded|out-of-date)|out-of-date certificate",
    "provider throttling": r"(?:provider|upstream).{0,40}(?:rate[ -]limit|quota).{0,24}(?:exceeded|enforced|exhausted|consumed|reached)",
    "memory exhaustion": r"(?:memory|heap) limit exceeded|terminated process at memory limit|cgroup hit memory ceiling|reached heap capacity",
    "cache miss burst": r"cache hit (?:ratio|rate).{0,28}(?:collaps|drop|fell)|cache misses spiked",
}
PATTERNS = {name: re.compile(f"(?:{pattern})|(?:{ADDITIONAL[name]})", re.I)
            for name, pattern in RULES.items()}
LIVENESS = re.compile(r"(?:GET /(?:live|healthz)\b|\bliveness\b)", re.I)
HEALTHY = re.compile(r"status=200\b|health check passed", re.I)


def candidate(incident_id, logs, cutoff):
    reference = diagnose(incident_id, logs, cutoff)
    support = defaultdict(list)
    counter = defaultdict(list)
    for row in reference["evidence"]:
        if "excluded_from_scoring" in row:
            continue
        service, message = row["service"], row["message"]
        if HEALTHY.search(message) and not LIVENESS.search(message):
            counter[service].append(row["id"])
        for mechanism, pattern in PATTERNS.items():
            if pattern.search(message):
                support[service, mechanism].append(row["id"])
    candidates = [
        dict(service=service, mechanism=mechanism, support=ids, counter=counter[service],
             rank_points=len(ids) - len(counter[service]))
        for (service, mechanism), ids in support.items()
    ]
    candidates.sort(key=lambda row: (-row["rank_points"], row["service"], row["mechanism"]))
    if not candidates:
        decision = "no_matches"
    elif candidates[0]["rank_points"] <= 0:
        decision = "nonpositive"
    elif len(candidates) > 1 and candidates[0]["rank_points"] == candidates[1]["rank_points"]:
        decision = "tie"
    else:
        decision = "ranked"
    return dict(incident_id=incident_id, cutoff=cutoff, evidence=reference["evidence"],
                candidates=candidates, decision=decision, uncertain=decision != "ranked")
