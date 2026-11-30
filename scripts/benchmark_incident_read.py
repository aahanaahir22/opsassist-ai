"""Benchmark loopback reads of one seeded incident on a disposable local API."""
import asyncio
import json
from math import ceil
from time import perf_counter

import httpx


async def main():
    concurrency = 8
    durations = []
    failures = 0
    async with httpx.AsyncClient(base_url="http://127.0.0.1:8182/api/v1/", trust_env=False) as client:
        created = await client.post("incidents/simulate", json={"scenario_id": "checkout_pool_exhaustion"})
        created.raise_for_status()
        path = "incidents/" + created.json()["id"]
        (await client.get(path)).raise_for_status()

        async def worker():
            nonlocal failures
            for _ in range(25):
                start = perf_counter()
                try:
                    response = await client.get(path)
                    response.raise_for_status()
                except httpx.HTTPError:
                    failures += 1
                else:
                    durations.append((perf_counter() - start) * 1000)

        start = perf_counter()
        await asyncio.gather(*(worker() for _ in range(concurrency)))
        elapsed = perf_counter() - start
        durations.sort()
        print(json.dumps({"requests": 200, "concurrency": concurrency, "errors": failures,
                          "successful_reads_per_second": len(durations) / elapsed,
                          "latency_ms": {f"p{q}": durations[ceil(len(durations) * q / 100) - 1]
                                         for q in (50, 95, 99)} if durations else {}}, indent=2))
        if failures:
            raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
