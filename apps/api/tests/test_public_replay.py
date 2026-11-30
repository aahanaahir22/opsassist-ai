import json
from pathlib import Path

from app.services.scenarios import ScenarioLoader


def test_public_checkout_replay_matches_observations():
    root = Path(__file__).resolve().parents[3]
    source = ScenarioLoader(root / "data/scenarios").load("checkout_pool_exhaustion")
    replay = json.loads((root / "lib/checkout-replay.json").read_text())
    assert set(replay) == {"samples", "logs"}
    assert replay["logs"] == sorted(source["logs"], key=lambda row: row["timestamp"])
    assert replay["samples"] == [
        {"time": row["timestamp"], "latency": float(row["checkout.p95_latency_ms"])}
        for row in source["metrics"]
    ]
