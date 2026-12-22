"""Synthetic operator task checks; not independent users, production logs, or accuracy claims."""
import pytest

from app.services.diagnosis import diagnose


def row(event_id, message, *, service="checkout", timestamp="2026-12-22T10:00:00Z", event_time=None):
    value = {"event_id": event_id, "timestamp": timestamp, "service_id": service,
             "level": "ERROR", "message": message}
    if event_time is not None:
        value["event_time"] = event_time
    return value


CUTOFF = "2026-12-22T10:02:00Z"


@pytest.mark.parametrize(
    ("persona", "observations", "expected", "uncertain"),
    [
        ("qa-developer", [row("cert", "certificate expired", service="gateway")],
         "expired certificate", False),
        ("qa-oncall", [row("unknown", "unexpected request failure"),
                       row("future", "OOMKilled", timestamp="2026-12-22T10:03:00Z")],
         None, True),
        ("qa-sre", [row("pool", "pool acquire timed out"), row("pool", "pool acquire timed out"),
                    row("old", "OOMKilled", event_time="2026-12-22T09:40:00Z")],
         "connection pool exhaustion", False),
    ],
)
def test_synthetic_persona_task(persona, observations, expected, uncertain):
    report = diagnose(persona, observations, CUTOFF)
    assert report["uncertain"] is uncertain
    visible = {entry["id"] for entry in report["evidence"] if "excluded_from_scoring" not in entry}
    for option in report["candidates"]:
        assert set(option["support"]) <= visible
    if expected:
        assert report["candidates"][0]["mechanism"] == expected
        assert len(report["candidates"][0]["support"]) == 1
    else:
        assert report["decision"] == "no_matches"
        assert len(report["evidence"]) == 1
    if persona == "qa-sre":
        assert len(report["evidence"]) == 2
        assert any(e.get("excluded_from_scoring") == "stale_source_time" for e in report["evidence"])
