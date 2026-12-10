"""Disposable PostgreSQL drill. Requires initdb, pg_ctl, pg_dump, pg_restore, psql on PATH."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from time import sleep

import httpx
import psycopg
from websockets.sync.client import connect

from publish_portfolio import publish

ROOT = Path(__file__).resolve().parents[1]


def run(*args, **kwargs):
    return subprocess.run(args, text=True, capture_output=True, check=True, **kwargs).stdout.strip()


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        pgport, apiport = free_port(), free_port()
        cluster = Path(tmp) / "cluster"
        env = {**os.environ, "PGHOST":"127.0.0.1", "PGPORT":str(pgport)}
        run("initdb","-D",cluster,"-A","trust")
        run("pg_ctl","-D",cluster,"-o",f"-c unix_socket_directories='' -h 127.0.0.1 -p {pgport}","-l",Path(tmp)/"pg.log","start")
        server = None
        try:
            run("createdb","ops",env=env)
            env.update(OPSASSIST_DATABASE_URL=f"postgresql+psycopg://127.0.0.1:{pgport}/ops",
                       OPSASSIST_AUTO_CREATE_SCHEMA="false", OPSASSIST_DATA_DIR=str(ROOT/"data"),PYTHONPATH=str(ROOT/"apps/api"))
            def migrate(*args):
                run(sys.executable,"-m","alembic",*args,cwd=ROOT/"apps/api",env=env)
            migrate("upgrade","head")
            migrate("downgrade","0002_tenant_isolation")
            migrate("upgrade","head")
            client = httpx.Client(base_url=f"http://127.0.0.1:{apiport}/api/v1/",trust_env=False)
            def launch():
                proc = subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--port",str(apiport)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                for _ in range(100):
                    try:
                        if client.get("ready").is_success:
                            return proc
                    except httpx.TransportError:
                        pass
                    sleep(.1)
                proc.terminate()
                proc.wait()
                raise RuntimeError("Local staging API did not become ready")
            def post(path, body):
                response = client.post(path, json=body)
                response.raise_for_status()
                return response.json()

            database_url = env["OPSASSIST_DATABASE_URL"]
            first, inserted = publish(database_url)
            second, duplicated = publish(database_url)
            assert inserted and not duplicated and first == second

            server = launch()
            incident = post("incidents/simulate", {"scenario_id": "fresh", "seed": 847})["id"]
            prefix = f"incidents/{incident}/"
            post(prefix + "investigate", {})
            action = {"action_type": "rollback_deployment", "target_service": "checkout"}
            simulation = post(prefix + "simulate-action", action)
            assert len(simulation["evidence_revision"]) == 64
            sim = simulation["id"]
            approval = post(prefix + "approve", {"simulation_id": sim, "actor_id": "test",
                            "actor_role": "incident_commander", "acknowledgement": True})["id"]
            body = {"simulation_id": sim, "approval_id": approval, "idempotency_key": "restart-" + incident}

            # Pause a transaction inside the audit insert, then interrupt its API process.
            with psycopg.connect(host="127.0.0.1", port=pgport, dbname="ops", autocommit=True) as db:
                db.execute("""
                    CREATE FUNCTION portfolio_pause_audit() RETURNS trigger LANGUAGE plpgsql AS $$
                    BEGIN
                      IF NEW.event_type = 'execution.completed' THEN
                        PERFORM pg_advisory_xact_lock(847940);
                      END IF;
                      RETURN NEW;
                    END
                    $$;
                    CREATE TRIGGER portfolio_pause_execution BEFORE INSERT ON audit_events
                    FOR EACH ROW EXECUTE FUNCTION portfolio_pause_audit();
                """)
                db.execute("SELECT pg_advisory_lock(847940)")
                with ThreadPoolExecutor(max_workers=1) as workers:
                    request = workers.submit(client.post, prefix + "execute", json=body)
                    try:
                        for _ in range(100):
                            waiting = db.execute("""
                                SELECT EXISTS (SELECT 1 FROM pg_stat_activity
                                    WHERE wait_event = 'advisory' AND query ILIKE 'INSERT INTO audit_events%%')
                            """).fetchone()[0]
                            if waiting:
                                break
                            if request.done():
                                raise RuntimeError("Execution returned before hitting the audit barrier")
                            sleep(.05)
                        else:
                            raise RuntimeError("Execution did not reach the audit barrier")
                        server.kill()
                        server.wait()
                    finally:
                        db.execute("SELECT pg_advisory_unlock(847940)")
                    try:
                        request.result(timeout=10)
                    except httpx.TransportError:
                        pass
                    else:
                        raise RuntimeError("Interrupted execution unexpectedly returned a response")
                db.execute("DROP TRIGGER portfolio_pause_execution ON audit_events")
                db.execute("DROP FUNCTION portfolio_pause_audit()")
                assert db.execute("SELECT count(*) FROM executions").fetchone()[0] == 0
                assert db.execute("""
                    SELECT count(*) FROM audit_events WHERE event_type = 'execution.completed'
                """).fetchone()[0] == 0

            server = launch()
            with ThreadPoolExecutor(max_workers=2) as workers:
                results = list(workers.map(lambda _: post(prefix + "execute", body), range(2)))
            eid = results[0]["id"]
            assert results[1]["id"] == eid
            other = post(prefix + "simulate-action", action)["id"]
            mismatch = client.post(prefix + "execute", json={**body, "simulation_id": other})
            assert mismatch.status_code == 409 and mismatch.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"

            ws_url = f"ws://127.0.0.1:{apiport}/api/v1/events?incident_id={incident}"
            with connect(ws_url, subprotocols=["opsassist"], proxy=None) as socket:
                assert socket.subprotocol == "opsassist"
            server.terminate()
            server.wait()
            server = launch()
            assert post(prefix + "execute", body)["id"] == eid
            with connect(ws_url, subprotocols=["opsassist"], proxy=None) as socket:
                assert post(prefix + "verify?execution_id=" + eid, {})["state"] == "VERIFIED"
                assert json.loads(socket.recv(timeout=5))["type"] == "incident.recovered"
            audit = client.get(prefix + "audit").raise_for_status().json()
            assert sum(event["event_type"] == "execution.completed" for event in audit) == 1

            dump = Path(tmp) / "stage.dump"
            run("pg_dump", "-Fc", "ops", "-f", dump, env=env)
            run("createdb", "restored", env=env)
            run("pg_restore", "-d", "restored", dump, env=env)
            query = "select id || ':' || state || ':' || idempotency_key from executions order by id"
            original = run("psql", "-d", "ops", "-Atc", query, env=env)
            restored = run("psql", "-d", "restored", "-Atc", query, env=env)
            assert original == restored and eid in restored
            print(json.dumps({
                "postgresql_version": run("psql", "-d", "ops", "-Atc", "show server_version", env=env),
                "incident": incident, "execution": eid,
                "interrupted_before_commit": "no execution or execution audit row",
                "concurrent_retry": "same execution ID and one committed audit row",
                "mismatched_simulation_for_same_key": "HTTP 409",
                "retry_after_restart": "same execution ID",
                "websocket_reconnect": "received verified recovery event after restart",
                "restore": "execution identity, state and idempotency key matched",
                "migration": "upgrade/downgrade/upgrade passed",
                "analytics": {"batch_id": first["batch_id"], "rerun": "same totals, no duplicate batch"},
            }, indent=2))
        finally:
            if server and server.poll() is None:
                server.terminate()
                server.wait()
            run("pg_ctl","-D",cluster,"-m","fast","stop")


if __name__=="__main__":
    main()
