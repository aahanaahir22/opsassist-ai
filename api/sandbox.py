"""Vercel preview endpoint for disposable observations; no infrastructure actions."""
import json
from http.server import BaseHTTPRequestHandler
from secrets import randbits
from uuid import uuid4
from apps.api.app.services.diagnosis import diagnosis_report
from apps.api.app.services.fresh import fresh_observations


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        scene = fresh_observations(randbits(48))
        samples = [{"time": row["timestamp"], "latency": row["checkout.p95_latency_ms"]} for row in scene["metrics"]]
        report = diagnosis_report(str(uuid4()), scene["logs"], samples[-1]["time"], samples)
        data = json.dumps(report).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
