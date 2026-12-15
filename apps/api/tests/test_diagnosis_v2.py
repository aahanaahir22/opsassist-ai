"""Focused regression controls for conjunctive lexical evidence."""
import unittest

from app.services.diagnosis import diagnose
from app.services.diagnosis_v2 import diagnose_v2

CUTOFF = "2026-11-01T12:02:00Z"


def event(message, **fields):
    return dict(service_id="worker", timestamp="2026-11-01T12:01:00Z",
                message=message, **fields)


class DiagnosisV2Tests(unittest.TestCase):
    def test_resource_conjunctions(self):
        cases = (
            ("connection pool slots blocked: all leases occupied", "connection pool exhaustion"),
            ("anonymous page allocation refused at cgroup memory cap", "memory exhaustion"),
            ("origin traffic doubled after a wave of uncached keys", "cache miss burst"),
        )
        for message, mechanism in cases:
            with self.subTest(mechanism=mechanism):
                logs = [event(message)]
                self.assertTrue(diagnose("x", logs, CUTOFF)["uncertain"])
                report = diagnose_v2("x", logs, CUTOFF)
                self.assertFalse(report["uncertain"])
                winner = report["candidates"][0]
                self.assertEqual(winner["mechanism"], mechanism)
                self.assertEqual(winner["support"], [report["evidence"][0]["id"]])

    def test_insufficient_or_nonasserted_signals(self):
        for message in (
            "pool leases occupied during normal maintenance",
            "cgroup cap configured; anonymous page allocation succeeded",
            "origin traffic increased during planned load",
            "origin requests increased; cache warmed normally",
            "origin requests increased but not due to uncached keys",
            "if connection pool slots blocked and every slot borrowed",
            "uncached keys detected without change in origin traffic",
        ):
            with self.subTest(message=message):
                self.assertTrue(diagnose_v2("x", [event(message)], CUTOFF)["uncertain"])

    def test_liveness_and_duplicate_ids(self):
        log = event("connection pool slots blocked: all leases occupied", event_id="source-1")
        retry = dict(log, timestamp="2026-11-01T12:01:20Z")
        report = diagnose_v2("x", [log, retry, event("GET /live status=200")], CUTOFF)
        self.assertFalse(report["uncertain"])
        self.assertEqual(report["candidates"][0]["rank_points"], 1)
        self.assertEqual(len(report["candidates"][0]["support"]), 1)

    def test_preserves_evidence_boundary(self):
        msg = "anonymous page allocation refused at cgroup memory cap"
        stale = event(msg, event_time="2026-11-01T11:40:00Z")
        future = dict(event(msg), timestamp="2026-11-01T12:03:00Z")
        report = diagnose_v2("x", [stale, future], CUTOFF)
        self.assertTrue(report["uncertain"])
        self.assertEqual(len(report["evidence"]), 1)
        self.assertEqual(report["evidence"][0]["excluded_from_scoring"], "stale_source_time")

    def test_competing_equal_evidence_still_abstains(self):
        a = event("connection pool slots blocked: all leases occupied")
        b = dict(event("anonymous page allocation refused at cgroup memory cap"), service_id="api")
        report = diagnose_v2("x", [a, b], CUTOFF)
        self.assertEqual(report["decision"], "tie")
        self.assertTrue(report["uncertain"])

    def test_non_liveness_counter_still_counts(self):
        logs = [event("connection pool slots blocked: all leases occupied"),
                event("request status=200")]
        report = diagnose_v2("x", logs, CUTOFF)
        self.assertEqual(report["decision"], "nonpositive")
        self.assertTrue(report["uncertain"])


if __name__ == "__main__":
    unittest.main()
