"""Opt-in lexical-coverage candidate; public diagnosis remains unchanged.

The prior experimental rules are retained here as a fixed starting point. New
conjunctive signals require explicit resource, failure and saturation/load terms.
"""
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


# Conjunctive matches are limited to a single eligible observation. Unlike
# a bag of standalone synonyms, each requires multiple mechanism-specific cues.
CONJUNCTIONS = {
    "connection pool exhaustion": (
        r"\b(?:connection |database )?pool\b",
        r"\b(?:leases?|slots?|connections?)\b",
        r"\b(?:stalled|blocked|waiting|timed out|deadline exceeded)\b",
        r"\b(?:all|every|fully)\b.{0,40}\b(?:borrowed|occupied|in use|held)\b",
    ),
    "memory exhaustion": (
        r"\b(?:allocation|allocate|allocating)\b",
        r"\b(?:denied|failed|refused|rejected)\b",
        r"\b(?:cgroup|heap|memory)\b.{0,24}\b(?:cap|limit|ceiling)\b",
    ),
    "cache miss burst": (
        r"\b(?:uncached keys|cache misses)\b",
        r"\borigin (?:requests|traffic|load)\b",
        r"\b(?:tripled|doubled|surged|spiked|increased)\b",
    ),
}
COMPILED = {
    cause: tuple(re.compile(part, re.I) for part in parts)
    for cause, parts in CONJUNCTIONS.items()
}
# Conservative guard on new matches only: explicit negation, hypothetical or
# planned-test wording is not sufficient evidence for a present fault.
NONASSERTED = re.compile(
    r"\b(?:not|never|no longer|would|could|if|simulat(?:ed|ion)|hypothetical|"
    r"planned (?:test|load))\b", re.I
)


def supports_mechanism(mechanism, message):
    if PATTERNS[mechanism].search(message):
        return True
    parts = COMPILED.get(mechanism)
    return bool(parts and len(message) <= 256 and not NONASSERTED.search(message)
                and all(part.search(message) for part in parts))


def diagnose_v2(incident_id, logs, cutoff):
    reference = diagnose(incident_id, logs, cutoff)
    support = defaultdict(list)
    counter = defaultdict(list)
    for row in reference["evidence"]:
        if "excluded_from_scoring" in row:
            continue
        service, message = row["service"], row["message"]
        if HEALTHY.search(message) and not LIVENESS.search(message):
            counter[service].append(row["id"])
        for mechanism in PATTERNS:
            if supports_mechanism(mechanism, message):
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
