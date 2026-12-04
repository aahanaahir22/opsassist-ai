"""Disposable PostgreSQL drill. Requires initdb, pg_ctl, pg_dump, pg_restore, psql on PATH."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from time import sleep

import httpx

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

            server=launch()
            incident=post("incidents/simulate",{"scenario_id":"fresh","seed":847})["id"]
            prefix="incidents/"+incident+"/"
            post(prefix+"investigate",{})
            sim=post(prefix+"simulate-action",{"action_type":"rollback_deployment","target_service":"checkout"})["id"]
            approval=post(prefix+"approve",{"simulation_id":sim,"actor_id":"test","actor_role":"incident_commander","acknowledgement":True})["id"]
            body={"simulation_id":sim,"approval_id":approval,"idempotency_key":"restart-"+incident}
            eid=post(prefix+"execute",body)["id"]
            server.terminate()
            server.wait()
            server=launch()
            assert post(prefix+"execute",body)["id"]==eid
            assert post(prefix+"verify?execution_id="+eid,{})["state"]=="VERIFIED"
            dump=Path(tmp)/"stage.dump"
            run("pg_dump","-Fc","ops","-f",dump,env=env)
            run("createdb","restored",env=env)
            run("pg_restore","-d","restored",dump,env=env)
            query="select id || ':' || state || ':' || idempotency_key from executions order by id"
            original=run("psql","-d","ops","-Atc",query,env=env)
            restored=run("psql","-d","restored","-Atc",query,env=env)
            assert original==restored and eid in restored
            print(json.dumps(dict(incident=incident,execution=eid,retry_after_restart="same execution",
                                  restore="execution identity and key matched",migration="upgrade/downgrade/upgrade passed")))
        finally:
            if server and server.poll() is None:
                server.terminate()
                server.wait()
            run("pg_ctl","-D",cluster,"-m","fast","stop")


if __name__=="__main__":
    main()
