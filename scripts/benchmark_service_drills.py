"""Exercise a local checkout handler and measure file-ingestion diagnosis."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from math import ceil
from pathlib import Path
from platform import machine, python_version, system
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore, Lock, Thread
from time import perf_counter

from ingest_telemetry import diagnose, read_logs
from diagnosis_baseline import diagnose as baseline_diagnose

FAMILIES = ("control", "pool", "provider", "opaque", "pool_with_retried_history")
EXPECTED = {
    "control": None,
    "pool": ["checkout", "connection pool exhaustion"],
    "provider": ["checkout", "provider throttling"],
    "opaque": ["checkout", "connection pool exhaustion"],
    "pool_with_retried_history": ["checkout", "connection pool exhaustion"],
}


class CheckoutDrill:
    def __init__(self, family, log_path):
        self.family = family
        self.log_path = log_path
        self.pool = BoundedSemaphore(2)
        self.lock = Lock()
        if family in {"pool", "opaque", "pool_with_retried_history"}:
            self.pool.acquire()
            self.pool.acquire()

    def log(self, service, message, **attributes):
        with self.lock, self.log_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({"timestamp": datetime.now(UTC).isoformat(),
                                     "service_id": service, "message": message, **attributes}) + "\n")


@contextmanager
def service(drill):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            if self.path == "/provider":
                code = 429 if drill.family == "provider" else 200
                drill.log("provider", "request quota exhausted" if code == 429 else "status=200")
            elif not drill.pool.acquire(timeout=.008):
                code = 503
                message = "local resource unavailable" if drill.family == "opaque" else "pool acquire timed out"
                drill.log("checkout", message)
            else:
                try:
                    upstream, _ = request(server.server_port, "/provider")
                    code = 502 if upstream != 200 else 200
                    if upstream != 200:
                        drill.log("checkout", f"provider status={upstream}")
                    else:
                        drill.log("checkout", "status=200")
                finally:
                    drill.pool.release()
            self.send_response(code)
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = Thread(target=server.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
    worker.start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        server.server_close()
        worker.join()


def request(port, path):
    client = HTTPConnection("127.0.0.1", port, timeout=3)
    start = perf_counter()
    try:
        client.request("GET", path)
        response = client.getresponse()
        response.read()
        return response.status, round((perf_counter() - start) * 1000, 3)
    finally:
        client.close()


def p95(values):
    return round(sorted(values)[ceil(len(values) * .95) - 1], 3)


def evaluate(root, repetitions):
    results = []
    for family in FAMILIES:
        for n in range(repetitions):
            run_id = f"{family}-{n + 1}"
            path = root / f"{run_id}.jsonl"
            drill = CheckoutDrill(family, path)
            with service(drill) as port, ThreadPoolExecutor(max_workers=2) as clients:
                responses = list(clients.map(lambda _: request(port, "/checkout"), range(4)))
            status = {"control": 200, "provider": 502}.get(family, 503)
            if any(code != status for code, _ in responses):
                raise RuntimeError(f"{run_id}: drill did not produce the expected HTTP status {status}")
            if family == "pool_with_retried_history" or (family == "control" and n % 4 == 0):
                stale = (datetime.now(UTC) - timedelta(minutes=30)).isoformat()
                # Alternate legacy exports and structured collector backfills.
                message = "previous pod OOMKilled" if n % 2 == 0 else "container terminated: OOMKilled"
                attributes = {} if n % 2 == 0 else {"event_id": "old-termination", "event_time": stale}
                for _ in range(5 if family == "pool_with_retried_history" else 1):
                    drill.log("worker", message, **attributes)
            cutoff = datetime.now(UTC).isoformat()
            start = perf_counter()
            logs = read_logs(path)
            result = diagnose(run_id, logs, cutoff)
            elapsed = round((perf_counter() - start) * 1000, 3)
            top = result["candidates"][0] if not result["uncertain"] else None
            baseline = baseline_diagnose(run_id, logs, cutoff)
            old_top = baseline["candidates"][0] if not baseline["uncertain"] else None
            results.append({"baseline_prediction": [old_top["service"],old_top["mechanism"]] if old_top else None,
                            "baseline_decision": baseline["decision"], "id": run_id, "family": family, "expected": EXPECTED[family],
                            "prediction": [top["service"], top["mechanism"]] if top else None,
                            "decision": result["decision"], "cutoff": cutoff,
                            "http_statuses": [code for code, _ in responses],
                            "request_ms": [ms for _, ms in responses], "ingest_and_rank_ms": elapsed,
                            "log_count": len(result["evidence"])})
    grouped = defaultdict(list)
    for result in results:
        grouped[result["family"]].append(result)
    return {
        "scope": "Loopback HTTP drill; controlled faults, two clients, four checkout requests per run",
        "environment": {"python": python_version(), "system": system(), "architecture": machine()},
        "runs": len(results),
        "fault_runs": sum(r["expected"] is not None for r in results),
        "healthy_runs": len(grouped["control"]),
        "correct_faults": sum(r["expected"] is not None and r["expected"] == r["prediction"] for r in results),
        "abstentions": sum(r["prediction"] is None for r in results),
        "false_positives": sum(r["prediction"] is not None for r in grouped["control"]),
        "wrong_fault_diagnoses": sum(r["expected"] is not None and r["prediction"] is not None and r["expected"] != r["prediction"] for r in results),
        "ingest_and_rank_p95_ms": p95([r["ingest_and_rank_ms"] for r in results]),
        "model_tokens": 0,
        "baseline_revision": "f03c05b",
        "baseline": {
            "correct_faults": sum(r["expected"] is not None and r["expected"] == r["baseline_prediction"] for r in results),
            "abstentions": sum(r["baseline_prediction"] is None for r in results),
            "false_positives": sum(r["baseline_prediction"] is not None for r in grouped["control"]),
            "wrong_fault_diagnoses": sum(r["expected"] is not None and r["baseline_prediction"] is not None and r["expected"] != r["baseline_prediction"] for r in results),
        },
        "cases": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repetitions", type=int, default=12)
    parser.add_argument("--logs-dir", type=Path)
    options = parser.parse_args()
    if not 1 <= options.repetitions <= 50:
        parser.error("repetitions must be between 1 and 50")
    if options.logs_dir:
        options.logs_dir.mkdir()
        report = evaluate(options.logs_dir, options.repetitions)
    else:
        with TemporaryDirectory() as directory:
            report = evaluate(Path(directory), options.repetitions)
    print(json.dumps(report, indent=2))
