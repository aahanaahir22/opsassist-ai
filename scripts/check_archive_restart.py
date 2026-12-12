"""Local process drill against Moto. Requires the optional moto[server] package."""

import hashlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import time

import boto3
import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from datetime import datetime, UTC, timedelta
from pathlib import Path


def free():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def ready(url, process):
    for _ in range(60):
        if process.poll() is not None:
            raise RuntimeError("process exited")
        try:
            r = httpx.get(url, timeout=0.4, trust_env=False)
            if r.status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.15)
    raise TimeoutError(url)


with tempfile.TemporaryDirectory() as d:
    scratch = Path(d)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
    (scratch / "localapp.py").write_text(f"""import jwt
jwt.PyJWKClient.fetch_data=lambda _: {{"keys":[{dict(jwk, kid="local", use="sig")!r}]}}
from app.main import app
""")
    moto, api = free(), free()
    base_s3 = f"http://127.0.0.1:{moto}"
    base = f"http://127.0.0.1:{api}/api/v1"
    settings = {
        **os.environ,
        "PYTHONPATH": str(scratch) + ":" + str(Path("apps/api").resolve()),
        "OPSASSIST_DATA_DIR": str(Path("data").resolve()),
        "OPSASSIST_DATABASE_URL": f"sqlite:///{d}/incident.db",
        "OPSASSIST_AUTH_REQUIRED": "true",
        "OPSASSIST_AUTH0_DOMAIN": "archive-test.invalid",
        "OPSASSIST_AUTH0_AUDIENCE": "opsassist-local",
        "OPSASSIST_ARCHIVE_S3_REGION": "us-east-1",
        "OPSASSIST_ARCHIVE_S3_BUCKET": "opsassist-test-private",
        "AWS_ENDPOINT_URL_S3": base_s3,
        "AWS_ACCESS_KEY_ID": "local-test",
        "AWS_SECRET_ACCESS_KEY": "local-test",
        "AWS_EC2_METADATA_DISABLED": "true",
    }

    def start(args):
        return subprocess.Popen(args, env=settings, stdout=log, stderr=log)

    with open(scratch / "process.log", "w") as log:
        backend = None
        storage = start(
            [
                str(Path(sys.executable).with_name("moto_server")),
                "-H",
                "127.0.0.1",
                "-p",
                str(moto),
            ]
        )
        try:
            ready(base_s3, storage)
            s3 = boto3.client(
                "s3",
                endpoint_url=base_s3,
                region_name="us-east-1",
                aws_access_key_id="local-test",
                aws_secret_access_key="local-test",
            )
            s3.create_bucket(Bucket="opsassist-test-private")
            command = [
                sys.executable,
                "-m",
                "uvicorn",
                "localapp:app",
                "--port",
                str(api),
            ]
            backend = start(command)
            ready(base + "/health", backend)
            now = datetime.now(UTC)
            token = jwt.encode(
                dict(
                    sub="test-reviewer",
                    iat=now,
                    exp=now + timedelta(minutes=5),
                    iss="https://archive-test.invalid/",
                    aud="opsassist-local",
                    org_id="test-org",
                    permissions=["incidents:read", "incidents:write"],
                ),
                key,
                algorithm="RS256",
                headers={"kid": "local"},
            )
            headers = {"Authorization": "Bearer " + token}
            with httpx.Client(headers=headers, timeout=8, trust_env=False) as c:
                i = (
                    c.post(
                        base + "/incidents/simulate",
                        json={"scenario_id": "checkout_pool_exhaustion"},
                    )
                    .raise_for_status()
                    .json()["id"]
                )
                path = f"{base}/incidents/{i}"
                c.post(path + "/investigate").raise_for_status()
                created = c.post(path + "/archives").raise_for_status()
                report = created.json()
                retry = c.post(path + "/archives").raise_for_status()
                assert retry.content == created.content
                backend.terminate()
                backend.wait(timeout=10)
                backend = start(command)
                ready(base + "/health", backend)
                url = path + "/archives/" + report["report_id"]
                retrieved = c.get(url).raise_for_status()
                assert retrieved.content == created.content
                assert httpx.get(url, trust_env=False).status_code == 401
                object_key = s3.list_objects_v2(Bucket="opsassist-test-private")[
                    "Contents"
                ][0]["Key"]
                stored = json.loads(
                    s3.get_object(Bucket="opsassist-test-private", Key=object_key)[
                        "Body"
                    ].read()
                )
                assert json.dumps(stored, sort_keys=True) == json.dumps(
                    report, sort_keys=True
                )
                print(
                    json.dumps(
                        dict(
                            storage="Moto HTTP S3 substitute",
                            database="SQLite",
                            auth="signed JWT with local test JWKS",
                            process_restarted=True,
                            decision=report["decision"],
                            created_http=created.status_code,
                            retrieved_http=retrieved.status_code,
                            unauthenticated_http=401,
                            exact_http_response_match=True,
                            stored_json_equal=True,
                            response_sha256=hashlib.sha256(
                                retrieved.content
                            ).hexdigest(),
                        )
                    )
                )
        except Exception:
            log.flush()
            sys.stderr.write((scratch / "process.log").read_text()[-3000:])
            raise
        finally:
            for child in (backend, storage):
                if child is not None and child.poll() is None:
                    child.terminate()
                    child.wait(timeout=10)
