from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime
from uuid import uuid4

from app.core.errors import PolicyError
from app.schemas.models import ActionRequest, ActionType, ApprovalRecord

CLASSIFICATION = {
    ActionType.RESTART: "sensitive",
    ActionType.SCALE: "safe",
    ActionType.INCREASE_POOL: "sensitive",
    ActionType.ROLLBACK: "sensitive",
    ActionType.DISABLE_INTEGRATION: "high_risk",
    ActionType.DELETE_DATABASE: "prohibited",
}

ROLE_PERMISSIONS = {
    "operator": {"safe"},
    "incident_commander": {"safe", "sensitive", "high_risk"},
    "admin": {"safe", "sensitive", "high_risk"},
}


class PolicyEngine:
    def __init__(self, signing_key: str) -> None:
        self.signing_key = signing_key.encode()

    def classify(self, action: ActionRequest) -> str:
        return CLASSIFICATION.get(action.action_type, "prohibited")

    def enforce_simulation(self, action: ActionRequest) -> str:
        classification = self.classify(action)
        if classification == "prohibited":
            raise PolicyError("POLICY_ACTION_PROHIBITED", "This action is prohibited by backend policy.", 403)
        if action.target_service not in {"checkout", "payment", "inventory", "auth", "redis", "provider"}:
            raise PolicyError("POLICY_RESOURCE_DENIED", "The target is outside the simulator allow-list.", 403)
        return classification

    def approve(self, simulation_id: str, actor_id: str, actor_role: str, acknowledgement: bool,
                scope: str | None = None) -> ApprovalRecord:
        if not acknowledgement:
            raise PolicyError("POLICY_ACKNOWLEDGEMENT_REQUIRED", "Explicit acknowledgement is required.", 400)
        if "sensitive" not in ROLE_PERMISSIONS.get(actor_role, set()):
            raise PolicyError("POLICY_APPROVAL_REQUIRED", "Incident Commander approval is required.", 403)
        approved_at = datetime.now(UTC)
        payload = self._approval_payload(simulation_id, actor_id, actor_role, approved_at, scope)
        signature = hmac.new(self.signing_key, payload.encode(), hashlib.sha256).hexdigest()
        return ApprovalRecord(
            id=f"apr_{uuid4().hex[:12]}",
            simulation_id=simulation_id,
            actor_id=actor_id,
            actor_role=actor_role,
            approved_at=approved_at,
            signature=signature,
        )

    def verify_approval(self, record: ApprovalRecord, scope: str | None = None) -> bool:
        payload = self._approval_payload(record.simulation_id, record.actor_id, record.actor_role,
                                         record.approved_at, scope)
        expected = hmac.new(self.signing_key, payload.encode(), hashlib.sha256).hexdigest()
        issued = record.approved_at.replace(tzinfo=UTC) if record.approved_at.tzinfo is None else record.approved_at
        age = (datetime.now(UTC) - issued).total_seconds()
        return 0 <= age <= 900 and hmac.compare_digest(expected, record.signature)

    @staticmethod
    def _approval_payload(simulation_id: str, actor_id: str, actor_role: str, approved_at: datetime,
                          scope: str | None = None) -> str:
        canonical = approved_at.replace(tzinfo=UTC) if approved_at.tzinfo is None else approved_at.astimezone(UTC)
        timestamp = canonical.replace(tzinfo=None).isoformat(timespec="microseconds")
        if scope is not None:
            return json.dumps(["v2", simulation_id, actor_id, actor_role, timestamp, scope],
                              separators=(",", ":"))
        return f"{simulation_id}:{actor_id}:{actor_role}:{timestamp}"
