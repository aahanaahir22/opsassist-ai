"""Build deterministic, project-authored incident inputs and separate evaluator labels."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data/evaluation/portfolio-manifest.json"
CUTOFF = "2026-10-02T10:05:00Z"
PROVENANCE = "Project-authored synthetic scenarios"
SPLITS = ("development", "validation", "test")

# Each row defines three separately worded service groups, one per split.
MECHANISMS = {
    "connection pool exhaustion": (
        "pool acquire timed out", "all database connections are busy",
        "database connection checkout deadline exceeded",
        "QueuePool limit reached", "idle slots depleted",
        "no idle connections", "waiting for a free db connection",
        "connection lease queue saturated", "pool leases stalled with every slot borrowed",
    ),
    "expired certificate": (
        "certificate expired", "TLS certificate validity ended yesterday",
        "certificate has expired", "peer certificate is past its validity window",
        "cert_has_expired", "TLS peer certificate notAfter exceeded",
        "leaf certificate expired", "TLS chain presented an out-of-date certificate",
        "TLS handshake failed: peer certificate validity ended last night",
    ),
    "provider throttling": (
        "upstream returned 429", "provider request quota exceeded",
        "too many requests from upstream", "upstream rate limit enforced",
        "provider admitted zero requests after rate limit",
        "provider rate-limit budget exhausted", "upstream quota fully consumed",
        "gateway rejected call: upstream rate limit reached", "provider response status=429",
    ),
    "memory exhaustion": (
        "OOMKilled", "memory limit exceeded", "allocation failed in worker",
        "kernel terminated process at memory limit", "out of memory",
        "heap limit exceeded", "worker cgroup hit memory ceiling",
        "V8 process reached heap capacity", "kernel denied anonymous page allocation at cgroup cap",
    ),
    "cache miss burst": (
        "cache miss burst", "cache hit ratio collapsed",
        "cache misses surging", "origin load surged after cache hit ratio collapse",
        "cache hit rate dropped to near zero", "cache misses spiked",
        "cache miss burst after invalidation", "cache hit ratio dropped sharply",
        "origin requests tripled after a rolling wave of uncached keys",
    ),
}

TOPOLOGIES = (
    ("checkout", "gateway"), ("signing", "release-api"), ("fulfillment", "tracking"),
    ("indexer", "search"), ("pricing", "catalog"), ("allocator", "scheduler"),
    ("content", "renderer"), ("notify", "dispatch"), ("ledger", "reconciler"),
)
CONTEXTS = ("retry", "healthy_probe", "stale_decoy")
INDETERMINATE = (
    ("healthy", "steady request volume; queue depth unchanged"),
    ("opaque", "one request failed with internal status"),
    ("ambiguous", "database wait and memory pressure were both present"),
)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value):
    return sha256(canonical(value).encode()).hexdigest()


def observation(service, message, minute=2, *, second=0, **fields):
    return {"service_id": service, "message": message,
            "timestamp": f"2026-10-02T10:{minute:02d}:{second:02d}Z", **fields}


def corpus():
    inputs = []
    labels = {}
    next_id = 0
    for family_index, (mechanism, phrases) in enumerate(MECHANISMS.items()):
        for topology_index, phrase in enumerate(phrases):
            service, consumer = TOPOLOGIES[(topology_index + family_index) % len(TOPOLOGIES)]
            split = SPLITS[topology_index % len(SPLITS)]
            group = f"fault-{family_index}-{topology_index}"
            for context in CONTEXTS[:2 + int(topology_index % 3 == 0)]:
                next_id += 1
                case_id = f"incident-{next_id:03d}"
                signal = observation(service, phrase, event_id="upstream-1")
                if topology_index % 2 == 0:
                    signal["event_time"] = "2026-10-02T10:01:59Z"
                logs = [observation(consumer, "request duration exceeded budget", 1), signal]
                if context == "retry":
                    logs.append({**signal, "timestamp": "2026-10-02T10:02:30Z"})
                    logs.append(observation(consumer, "certificate expired", 6))
                elif context == "healthy_probe":
                    logs.append(observation(service, "GET /live status=200", 3))
                elif context == "stale_decoy":
                    logs.append(observation(consumer, "previous pod OOMKilled", 3,
                                            event_time="2026-10-02T09:50:00Z"))
                inputs.append(dict(id=case_id, group=group, split=split, cutoff=CUTOFF, logs=logs))
                labels[case_id] = dict(expected=[service, mechanism], family=mechanism,
                                       context=context, evidence=[signal["message"]],
                                       rationale="Injected fault and causal log for the source service.")
    for topology_index, (service, consumer) in enumerate(TOPOLOGIES):
        for context, message in INDETERMINATE:
            next_id += 1
            case_id = f"incident-{next_id:03d}"
            group = f"indeterminate-{topology_index}"
            logs = [observation(service, message)]
            if context == "healthy":
                logs.append(observation(consumer, "certificate expired", 3,
                                        event_time="2026-10-02T09:50:00Z"))
            elif context == "ambiguous":
                logs.extend([observation(service, "pool acquire timed out", 3),
                             observation(consumer, "OOMKilled", 3)])
            inputs.append(dict(id=case_id, group=group, split=SPLITS[topology_index % 3],
                               cutoff=CUTOFF, logs=logs))
            labels[case_id] = dict(expected=None, family=context, context=context, evidence=[],
                                   rationale="Healthy, opaque, or two equally supported causes.")
    return inputs, labels


def manifest(inputs, labels):
    groups = {}
    split_sizes = Counter()
    for case in inputs:
        split_sizes[case["split"]] += 1
        if groups.setdefault(case["group"], case["split"]) != case["split"]:
            raise ValueError(f"Group crossed splits: {case['group']}")
    if len({row["id"] for row in inputs}) != len(inputs) or set(labels) != {r["id"] for r in inputs}:
        raise ValueError("Case IDs and labels must match exactly")
    return {
        "schema_version": 1, "provenance": PROVENANCE, "independently_blind": False,
        "source_revision": "e79bd1569f166776321642177306261836e753e4",
        "cases": len(inputs), "groups": len(groups), "split_sizes": dict(split_sizes),
        "healthy_or_indeterminate": sum(label["expected"] is None for label in labels.values()),
        "input_sha256": digest(inputs), "label_sha256": digest(labels),
        "promotion_gate": "Independent blind comparison plus at least 10 percentage points "
                          "of top-1 lift on answerable cases and no additional healthy false diagnoses.",
    }


if __name__ == "__main__":
    print(json.dumps(manifest(*corpus()), indent=2))
