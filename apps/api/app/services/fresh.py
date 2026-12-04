"""Generate one synthetic checkout request burst on a bounded worker pool."""
import random
from datetime import datetime, timedelta, timezone


def fresh_observations(seed, start=None):
    # The seeded generator makes synthetic traffic reproducible.
    rng = random.Random(seed)  # nosec B311
    start = start or datetime.now(timezone.utc) - timedelta(seconds=15)
    logs, metrics = [], []
    capacity = rng.randint(8, 20)
    for tick in range(9):
        timestamp = (start + timedelta(seconds=tick)).isoformat()
        demand = rng.randint(1, capacity) if tick < 5 else rng.randint(capacity - 1, capacity + 6)
        waiting = max(demand - capacity, 0)
        latency = 60 + rng.randint(0, 10) + 140 * waiting
        message = f"pool acquire timed out waiting={waiting} slots={capacity}" if waiting else f"request completed latency_ms={latency}"
        logs.append(dict(id=f"checkout-{tick}",timestamp=timestamp,service_id="checkout",message=message,level="ERROR" if waiting else "INFO"))
        metrics.append({"timestamp":timestamp,"checkout.p95_latency_ms":latency})
    logs.append(dict(id="provider-probe",timestamp=metrics[-1]["timestamp"],service_id="provider",message="status=200 health check passed",level="INFO"))
    return {"logs":logs,"metrics":metrics,"traces":[],"deployments":[],"manifest":{"title":"Synthetic checkout burst"},
            "topology":{"nodes":["checkout","provider"],"edges":[["checkout","provider"]]}}


def sample_after_action(seed, restored):
    """Three subsequent synthetic request batches against the simulated worker capacity."""
    # The seeded generator makes synthetic traffic reproducible.
    rng = random.Random(seed)  # nosec B311
    capacity = 28 if restored else 8
    rows = []
    for tick in range(1, 4):
        demand = rng.randint(13, 18)
        rejected = max(0, demand - capacity)
        rows.append({"observed_at": datetime.now(timezone.utc).timestamp(), "simulator_tick": float(tick),
                     "latency_p95_ms": 70 + 140 * rejected, "error_rate_pct": 100 * rejected / demand,
                     "pool_occupancy_pct": 100 * min(capacity, demand) / capacity})
    return rows
