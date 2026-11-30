"""Perturb a fixed incident to show how the released diagnostic rules fail."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/api"))
from app.services.diagnosis import diagnose

CUTOFF = "2026-10-01T10:00:10Z"


def event(service, message, second):
    return {"service_id": service, "message": message, "timestamp": f"2026-10-01T10:00:{second:02d}Z"}


def evaluate():
    pool = event("checkout", "pool acquire timed out", 3)
    symptom = event("payments", "upstream checkout timed out", 4)
    stale = event("worker", "previous pod OOMKilled", 1)
    cases = [
        ("Missing trace IDs", [pool, symptom], "The explicit pool error is sufficient for this rule."),
        ("Duplicate delivery", [pool, pool, symptom], "Identical observations count once."),
        ("Missing source log", [symptom], "The downstream timeout alone gives no specific mechanism."),
        ("Clock skew across cutoff", [dict(pool, timestamp="2026-10-01T10:00:11Z"), symptom], "The source event falls outside the observation window."),
        ("Conflicting history", [pool, stale, symptom], "Two mechanisms have equal support."),
        ("Retried historical message", [pool, stale, event("worker", stale["message"], 2), symptom], "A new timestamp makes the retried historical message count twice."),
    ]
    result = []
    for name, logs, note in cases:
        report = diagnose("stress-check", logs, CUTOFF)
        leading = None if report["uncertain"] else report["candidates"][0]["mechanism"]
        result.append(dict(case=name, observed=leading or "Abstained", evidence=len(report["evidence"]), explanation=note,
                           outcome="abstained" if not leading else "correct" if leading=="connection pool exhaustion" else "incorrect"))
    return result


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
