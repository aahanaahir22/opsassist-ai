"""Exercise four concurrent clients against a disposable, loopback-only API."""
import asyncio
from collections import defaultdict
from math import ceil
from time import perf_counter
import json
import os
import httpx


async def main():
    timings = defaultdict(list)
    start = perf_counter()
    ids = []
    errors = []
    async with httpx.AsyncClient(base_url="http://127.0.0.1:8182/api/v1/", trust_env=False, timeout=20) as client:
        async def call(name, path, body=None):
            t = perf_counter()
            response = await (client.get(path) if body is None else client.post(path, json=body))
            timings[name].append((perf_counter()-t)*1000)
            response.raise_for_status()
            return response.json()

        async def lifecycle(n):
            incident = await call("ingest", "incidents/simulate", {"scenario_id":"fresh","seed":847+n})
            prefix = "incidents/" + incident["id"]
            await call("read", prefix)
            result = await call("diagnose", prefix+"/investigate", {})
            assert not result["incident"]["diagnosis"]["uncertain"]
            sim = await call("simulate", prefix+"/simulate-action", {"action_type":"rollback_deployment","target_service":"checkout"})
            approval = await call("approve",prefix+"/approve",{"simulation_id":sim["id"],"acknowledgement":True,"actor_id":"operator","actor_role":"incident_commander"})
            body = {"simulation_id":sim["id"],"approval_id":approval["id"],"idempotency_key":"retry-"+incident["id"]}
            executions = await asyncio.gather(*(call("execute_or_retry",prefix+"/execute",body) for _ in range(2)))
            assert executions[0]["id"] == executions[1]["id"]
            verifications = await asyncio.gather(*(call("verify_or_retry", prefix+"/verify?execution_id="+executions[0]["id"], {}) for _ in range(2)))
            assert verifications[0] == verifications[1]
            assert verifications[0]["state"] == "VERIFIED"
            audit = await call("audit",prefix+"/audit")
            assert sum(e["event_type"] == "execution.completed" for e in audit)==1
            assert sum(e["event_type"] == "incident.recovered" for e in audit) == 1
            ids.append(incident["id"])

        for batch in range(3):
            for result in await asyncio.gather(*(lifecycle(batch*4+i) for i in range(4)),return_exceptions=True):
                if isinstance(result,BaseException):
                    errors.append(str(result))
    quantiles = {name:{"n":len(values),**{f"p{q}_ms":round(sorted(values)[ceil(len(values)*q/100)-1],2) for q in (50,95,99)}} for name,values in timings.items()}
    print(json.dumps({"database":os.getenv("OPSASSIST_BENCHMARK_DATABASE", "local database"),"concurrency":4,"duration_s":perf_counter()-start,
                      "completed_incidents":ids,"errors":errors,"operations":quantiles},indent=2))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
