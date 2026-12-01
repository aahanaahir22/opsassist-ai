from app.services.diagnosis import diagnose, diagnosis_report


def log(service, message, timestamp, **attrs):
    return {"service_id": service, "message": message, "timestamp": timestamp, **attrs}


def test_replayed_history_is_visible_but_casts_no_vote():
    cutoff = "2026-12-01T10:10:00Z"
    old = "2026-12-01T09:30:00Z"
    logs = [
        log("checkout", "pool acquire timed out", cutoff),
        log("worker", "OOMKilled", "2026-12-01T10:09:01Z", event_id="one", event_time=old),
        log("worker", "OOMKilled", cutoff, event_id="one", event_time=old),
        log("worker", "previous container was OOMKilled", cutoff),
    ]
    report = diagnose("i", logs, cutoff)
    assert len(report["evidence"]) == 3
    assert [c["mechanism"] for c in report["candidates"]] == ["connection pool exhaustion"]
    assert {row.get("excluded_from_scoring") for row in report["evidence"]} == {
        None, "stale_source_time", "historical_oom"
    }


def test_fresh_events_keep_distinct_ids_and_oldest_evidence_ages_out():
    start = "2026-12-01T10:00:00Z"
    cutoff = "2026-12-01T10:06:00Z"
    logs = [
        log("worker", "OOMKilled", start, event_id=f"event-{i}", event_time=start)
        for i in range(2)
    ]
    report = diagnosis_report("i", logs, cutoff, [{"time": start}, {"time": cutoff}])
    assert len({row["id"] for row in report["evidence"]}) == 2
    assert report["windows"][0]["candidates"][0]["rank_points"] == 2
    assert report["windows"][0]["excluded_evidence"] == {}
    assert report["decision"] == "no_matches"


def test_late_arrival_cannot_be_used_at_an_earlier_cutoff():
    early = "2026-12-01T10:01:00Z"
    late = "2026-12-01T10:02:00Z"
    row = log("worker", "OOMKilled", late, event_id="late", event_time=early)
    assert diagnose("i", [row], early)["evidence"] == []
    assert diagnose("i", [row], late)["decision"] == "ranked"
