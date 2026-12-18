"""Private, immutable evidence summaries for synthetic investigations."""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from functools import lru_cache
from hashlib import sha256
from typing import Annotated, Any, Literal, Self, cast

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import Depends
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.core.config import Settings, get_settings
from app.core.errors import NotFoundError, OpsAssistError
from app.core.logging import redact
from app.schemas.models import IncidentDetail
from app.services.diagnosis import RULES

MAX_REPORT_BYTES = 1024 * 1024
logger = logging.getLogger(__name__)
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
EvidenceID = Annotated[str, Field(pattern=r"^[a-f0-9]{20}$")]
IncidentID = Annotated[str, Field(pattern=r"^inc_[a-f0-9]{12}$")]
Service = Literal["checkout", "provider", "payment", "queue", "worker", "other"]
Decision = Literal["ranked", "no_matches", "nonpositive", "tie"]


class ArchiveModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ArchivedEvidence(ArchiveModel):
    id: EvidenceID
    service: Service
    time: AwareDatetime
    event_time: AwareDatetime | None = None
    excluded_from_scoring: Literal["stale_source_time", "historical_oom"] | None = None


class ArchivedCandidate(ArchiveModel):
    service: Service
    mechanism: str
    rank_points: int
    support: list[EvidenceID]
    counter: list[EvidenceID]


class EvidenceSnapshot(ArchiveModel):
    schema_version: Literal[1] = 1
    incident_id: IncidentID
    tenant_scope: Digest
    cutoff: AwareDatetime
    decision: Decision
    candidates: list[ArchivedCandidate]
    evidence: list[ArchivedEvidence]

    @model_validator(mode="after")
    def consistent_evidence(self) -> Self:
        ids = {row.id for row in self.evidence}
        if len(ids) != len(self.evidence) or any(row.time > self.cutoff for row in self.evidence):
            raise ValueError("Invalid evidence window")
        scores = [item.rank_points for item in self.candidates]
        if not scores:
            expected = "no_matches"
        elif scores[0] <= 0:
            expected = "nonpositive"
        elif len(scores) > 1 and scores[0] == scores[1]:
            expected = "tie"
        else:
            expected = "ranked"
        if scores != sorted(scores, reverse=True) or expected != self.decision:
            raise ValueError("Inconsistent diagnosis decision")
        for item in self.candidates:
            if (
                item.mechanism not in RULES
                or not item.support
                or not set(item.support + item.counter) <= ids
                or item.rank_points != len(item.support) - len(item.counter)
            ):
                raise ValueError("Invalid evidence references or score")
        return self


class ArchivedReport(EvidenceSnapshot):
    report_id: Digest
    archived_at: AwareDatetime


def canonical(model: BaseModel) -> bytes:
    return json.dumps(
        model.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def revision(snapshot: EvidenceSnapshot) -> str:
    return sha256(canonical(snapshot)).hexdigest()


def scope_for(tenant_id: str) -> str:
    return sha256(tenant_id.encode()).hexdigest()


def safe_service(value: str) -> str:
    label = redact(value)
    return (
        cast(Service, label)
        if label in {"checkout", "provider", "payment", "queue", "worker"}
        else "other"
    )


def snapshot_for(incident: IncidentDetail, tenant_scope: str) -> EvidenceSnapshot:
    diagnosis = incident.diagnosis
    if not incident.synthetic or not diagnosis:
        raise OpsAssistError(
            "ARCHIVE_INVESTIGATION_REQUIRED",
            "A completed synthetic investigation is required.",
            409,
        )
    try:
        return EvidenceSnapshot.model_validate(
            {
                "incident_id": incident.id,
                "tenant_scope": tenant_scope,
                "cutoff": diagnosis["cutoff"],
                "decision": diagnosis["decision"],
                "candidates": [
                    {
                        **{
                            key: row[key]
                            for key in ("mechanism", "rank_points", "support", "counter")
                        },
                        "service": safe_service(row["service"]),
                    }
                    for row in diagnosis["candidates"]
                ],
                # Raw log text and free-form metadata are never copied to this archive.
                "evidence": [
                    {
                        **{
                            key: row[key]
                            for key in ("id", "time", "event_time", "excluded_from_scoring")
                            if key in row
                        },
                        "service": safe_service(row["service"]),
                    }
                    for row in diagnosis["evidence"]
                ],
            }
        )
    except (KeyError, TypeError, ValidationError) as exc:
        raise OpsAssistError(
            "ARCHIVE_INVALID_DIAGNOSIS", "The completed diagnosis cannot be archived.", 409
        ) from exc


class EvidenceArchive:
    def __init__(self, client: Any, bucket: str, prefix: str) -> None:
        self.client, self.bucket, self.prefix = client, bucket, prefix

    def key(self, scope: str, incident_id: str, report_id: str) -> str:
        return f"{self.prefix}/v1/{scope}/{incident_id}/{report_id}.json"

    def save(self, snapshot: EvidenceSnapshot) -> ArchivedReport:
        report_id = revision(snapshot)
        report = ArchivedReport(
            **snapshot.model_dump(), report_id=report_id, archived_at=datetime.now(UTC)
        )
        body = canonical(report)
        if len(body) > MAX_REPORT_BYTES:
            raise OpsAssistError(
                "ARCHIVE_TOO_LARGE", "The evidence report exceeds the archive limit.", 413
            )
        try:
            self.client.put_object(
                Bucket=self.bucket,
                Key=self.key(snapshot.tenant_scope, snapshot.incident_id, report_id),
                Body=body,
                ContentType="application/json",
                ServerSideEncryption="AES256",
                IfNoneMatch="*",
            )
        except ClientError as exc:
            status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if status == 412:
                return self.read(snapshot.tenant_scope, snapshot.incident_id, report_id)
            raise storage_error(exc) from exc
        except (BotoCoreError, OSError) as exc:
            raise storage_error(exc) from exc
        return report

    def read(self, scope: str, incident_id: str, report_id: str) -> ArchivedReport:
        try:
            result = self.client.get_object(
                Bucket=self.bucket, Key=self.key(scope, incident_id, report_id)
            )
            stream = result["Body"]
            try:
                body = stream.read(MAX_REPORT_BYTES + 1)
            finally:
                stream.close()
            if len(body) > MAX_REPORT_BYTES:
                raise ValueError("Oversize archive")
            report = ArchivedReport.model_validate_json(body)
            snapshot = EvidenceSnapshot.model_validate(
                report.model_dump(exclude={"report_id", "archived_at"})
            )
            if (
                report.report_id != report_id
                or report.tenant_scope != scope
                or report.incident_id != incident_id
                or revision(snapshot) != report_id
            ):
                raise ValueError("Archive revision mismatch")
            return report
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in {"NoSuchKey", "NotFound", "404"}:
                raise NotFoundError("Archive report", report_id) from exc
            raise storage_error(exc) from exc
        except (BotoCoreError, OSError) as exc:
            raise storage_error(exc) from exc
        except (ValueError, KeyError, TypeError) as exc:
            raise OpsAssistError(
                "ARCHIVE_INVALID_OBJECT", "The stored archive report is invalid.", 502
            ) from exc


def storage_error(exc: Exception) -> OpsAssistError:
    if isinstance(exc, ClientError):
        status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if status == 403:
            return OpsAssistError(
                "ARCHIVE_STORAGE_DENIED", "Storage refused the archive operation.", 503
            )
    return OpsAssistError(
        "ARCHIVE_STORAGE_UNAVAILABLE", "Archive storage is unavailable. Retry later.", 503
    )


@lru_cache(maxsize=4)
def configured_archive(bucket: str, region: str, prefix: str) -> EvidenceArchive:
    client = boto3.client(
        "s3",
        region_name=region,
        config=Config(connect_timeout=3, read_timeout=5, retries={"total_max_attempts": 2}),
    )
    return EvidenceArchive(client, bucket, prefix)


def get_archive(settings: Annotated[Settings, Depends(get_settings)]) -> EvidenceArchive:
    if not settings.archive_s3_bucket:
        raise OpsAssistError("ARCHIVE_DISABLED", "The S3 evidence archive is disabled.", 503)
    if not settings.archive_s3_region or not re.fullmatch(
        r"[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*", settings.archive_s3_prefix
    ):
        raise OpsAssistError(
            "ARCHIVE_MISCONFIGURED", "The archive location is not configured.", 503
        )
    try:
        return configured_archive(
            settings.archive_s3_bucket, settings.archive_s3_region, settings.archive_s3_prefix
        )
    except (BotoCoreError, OSError) as exc:
        raise storage_error(exc) from exc
