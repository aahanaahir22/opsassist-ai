from io import BytesIO

import boto3
import pytest
from botocore.exceptions import ReadTimeoutError
from botocore.stub import ANY, Stubber
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.errors import OpsAssistError
from app.core.security import DEMO_PERMISSIONS, Principal, current_principal
from app.main import app
from app.schemas.models import IncidentDetail
from app.services.evidence_archive import (
    EvidenceArchive,
    get_archive,
    revision,
    scope_for,
    snapshot_for,
)

BASE = "/api/v1/incidents"


class PrivateObjects:
    """In-memory object state; replay S3's atomic create-only response."""

    def __init__(self):
        self.objects = {}
        self.write_error = None
        self.reads = 0

    def put_object(self, *, Bucket, Key, Body, IfNoneMatch, ServerSideEncryption, ContentType):
        from botocore.exceptions import ClientError

        assert IfNoneMatch == "*" and ServerSideEncryption == "AES256"
        assert ContentType == "application/json"
        if self.write_error:
            raise self.write_error
        if (Bucket, Key) in self.objects:
            raise ClientError({"ResponseMetadata": {"HTTPStatusCode": 412}}, "PutObject")
        self.objects[Bucket, Key] = Body

    def get_object(self, *, Bucket, Key):
        from botocore.exceptions import ClientError

        self.reads += 1
        if (Bucket, Key) not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        return {"Body": BytesIO(self.objects[Bucket, Key])}


@pytest.fixture
def archive_app():
    objects = PrivateObjects()
    identity = {"subject": "reviewer", "tenant": "checkout-tenant", "permissions": DEMO_PERMISSIONS}
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[current_principal] = lambda: Principal(
        identity["subject"],
        identity["tenant"],
        None,
        frozenset(),
        identity["permissions"],
        token="test-token",
    )
    app.dependency_overrides[get_settings] = lambda: Settings(auth_required=True)
    app.dependency_overrides[get_archive] = lambda: EvidenceArchive(objects, "private", "reviews")
    try:
        with TestClient(app) as client:
            yield client, identity, objects
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def investigate(client):
    incident = (
        client.post(f"{BASE}/simulate", json={"scenario_id": "checkout_pool_exhaustion"})
        .raise_for_status()
        .json()
    )
    path = f"{BASE}/{incident['id']}"
    client.post(f"{path}/investigate").raise_for_status()
    return path


def test_ranked_retry_and_retrieval_across_client_restart_then_changed_revision(archive_app):
    client, _, objects = archive_app
    path = investigate(client)
    created = client.post(f"{path}/archives").raise_for_status()
    ranked = created.json()
    assert ranked["decision"] == "ranked"
    assert client.post(f"{path}/archives").content == created.content
    assert len(objects.objects) == 1
    with TestClient(app) as restarted:
        read = restarted.get(f"{path}/archives/{ranked['report_id']}").raise_for_status()
        assert read.content == created.content
        assert read.headers["Cache-Control"] == "no-store"

    ids = {row["id"] for row in ranked["evidence"]}
    assert all(set(c["support"] + c["counter"]) <= ids for c in ranked["candidates"])
    client.post(f"{path}/investigate", params={"cutoff": "2026-08-29T09:38:00Z"}).raise_for_status()
    abstained = client.post(f"{path}/archives").raise_for_status().json()
    assert abstained["decision"] == "no_matches"
    assert abstained["report_id"] != ranked["report_id"]
    assert len(objects.objects) == 2
    assert client.get(f"{path}/archives/{ranked['report_id']}").content == created.content


def test_authorization_precedes_s3_access(archive_app):
    client, identity, objects = archive_app
    path = investigate(client)
    report = client.post(f"{path}/archives").raise_for_status().json()
    url = f"{path}/archives/{report['report_id']}"
    read_count = objects.reads
    identity["tenant"] = "other-workspace"
    assert client.get(url).status_code == 404
    assert client.post(f"{path}/archives").status_code == 404
    identity["tenant"] = "checkout-tenant"
    identity["permissions"] = frozenset({"incidents:read"})
    assert client.post(f"{path}/archives").status_code == 403
    identity["permissions"] = frozenset()
    assert client.get(url).status_code == 403
    assert objects.reads == read_count


def test_archive_requires_real_auth_and_enabled_storage(archive_app):
    client, _, _ = archive_app
    path = investigate(client)
    app.dependency_overrides[current_principal] = lambda: Principal(
        "local-demo",
        "checkout-tenant",
        None,
        frozenset(),
        DEMO_PERMISSIONS,
    )
    assert client.post(f"{path}/archives").status_code == 401
    del app.dependency_overrides[current_principal]
    assert client.post(f"{path}/archives").status_code == 401
    app.dependency_overrides[current_principal] = lambda: Principal(
        "reviewer",
        "checkout-tenant",
        None,
        frozenset(),
        DEMO_PERMISSIONS,
        token="test-token",
    )
    del app.dependency_overrides[get_archive]
    assert client.post(f"{path}/archives").json()["error"]["code"] == "ARCHIVE_DISABLED"


def test_corrupt_missing_timeout_and_retry_do_not_change_investigation(archive_app):
    client, _, objects = archive_app
    path = investigate(client)
    assert client.get(f"{path}/archives/{'a' * 64}").status_code == 404
    objects.write_error = ReadTimeoutError(endpoint_url="https://example.invalid")
    assert client.post(f"{path}/archives").status_code == 503
    assert client.get(path).json()["diagnosis"]["decision"] == "ranked"
    objects.write_error = None
    created = client.post(f"{path}/archives").raise_for_status().json()
    key = next(iter(objects.objects))
    objects.objects[key] = b"{}"
    assert client.get(f"{path}/archives/{created['report_id']}").status_code == 502


def test_allowlisted_projection_and_sdk_wire_contract(archive_app):
    client, _, _ = archive_app
    path = investigate(client)
    detail = client.get(path).json()
    detail["diagnosis"]["headers"] = {"Authorization": "Bearer should-not-export"}
    detail["diagnosis"]["evidence"][0]["message"] = "Bearer secret and person@example.invalid"
    detail["diagnosis"]["evidence"][0]["service"] = "person@example.invalid"
    snapshot = snapshot_for(IncidentDetail.model_validate(detail), scope_for("checkout-tenant"))
    payload = snapshot.model_dump_json()
    assert (
        "secret" not in payload
        and "example.invalid" not in payload
        and "Authorization" not in payload
    )
    sdk = boto3.client(
        "s3", region_name="us-east-1", aws_access_key_id="testing", aws_secret_access_key="testing"
    )
    archive = EvidenceArchive(sdk, "private", "reviews")
    key = archive.key(snapshot.tenant_scope, snapshot.incident_id, revision(snapshot))
    with Stubber(sdk) as stub:
        stub.add_client_error(
            "put_object",
            service_error_code="AccessDenied",
            http_status_code=403,
            expected_params={
                "Bucket": "private",
                "Key": key,
                "Body": ANY,
                "ContentType": "application/json",
                "ServerSideEncryption": "AES256",
                "IfNoneMatch": "*",
            },
        )
        with pytest.raises(OpsAssistError, match="refused"):
            archive.save(snapshot)
        stub.assert_no_pending_responses()
