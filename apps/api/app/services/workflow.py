from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import NotFoundError, PolicyError
from app.core.security import Principal
from app.db.models import (
    Approval,
    AuditEvent,
    Execution,
    Incident,
    InvestigationRevision,
    Postmortem,
    ProposedAction,
    SimulationRun,
    TelemetryEvent,
    Verification,
)
from app.schemas.models import (
    ActionRequest,
    ApprovalRecord,
    Evidence,
    ExecutionResult,
    ExecutionState,
    IncidentDetail,
    IncidentSummary,
    PostmortemDocument,
    RankedHypothesis,
    SimulationResult,
    VerificationResult,
)
from app.services.fresh import fresh_observations, sample_after_action
from app.services.diagnosis import diagnosis_report, instant
from app.services.anomaly import AnomalyService
from app.services.orchestration import AgentOrchestrator
from app.services.policy import PolicyEngine
from app.services.ranking import RootCauseRanker
from app.services.scenarios import ScenarioLoader
from app.services.simulator import DigitalTwin


CHECKOUT_THRESHOLDS: dict[str, float] = {
    "latency_p95_below_250_ms": 250,
    "error_rate_below_1_percent": 1,
    "pool_occupancy_below_70_percent": 70,
}


class WorkflowService:
    def __init__(self, session: Session, settings: Settings, principal: Principal) -> None:
        self.session = session
        self.settings = settings
        self.principal = principal
        self.tenant_id = principal.tenant_id
        self.scenarios = ScenarioLoader(Path(settings.data_dir) / "scenarios")
        self.anomaly = AnomalyService()
        self.ranker = RootCauseRanker()
        self.twin = DigitalTwin()
        self.policy = PolicyEngine(settings.approval_signing_key)
        self.orchestrator = AgentOrchestrator(settings)
        self.transition_event: str | None = None

    def _incident(self, incident_id: str, *, lock: bool = False) -> Incident:
        statement = select(Incident).where(Incident.id == incident_id, Incident.tenant_id == self.tenant_id)
        if lock:
            statement = statement.with_for_update().execution_options(populate_existing=True)
        incident = self.session.scalar(statement)
        if not incident:
            raise NotFoundError("Incident", incident_id)
        return incident

    def _audit(self, incident_id: str, event_type: str, actor: str, detail: dict) -> None:
        self.session.add(AuditEvent(tenant_id=self.tenant_id, incident_id=incident_id, event_type=event_type, actor=actor, detail=detail))

    def create_incident(self, scenario_id: str, seed: int) -> IncidentDetail:
        scenario = fresh_observations(seed) if scenario_id == "fresh" else self.scenarios.observations(scenario_id)
        incident = Incident(
            id=f"inc_{uuid4().hex[:12]}",
            tenant_id=self.tenant_id,
            scenario_id=scenario_id,
            title=scenario["manifest"].get("title", scenario_id.replace("_", " ").title()),
            status="OPEN",
            synthetic=True,
            seed=seed,
            state={"scenario": scenario, "anomalies": [], "evidence": [], "hypotheses": [], "agents": [], "timeline": []},
        )
        self.session.add(incident)
        self.session.flush()
        self._audit(incident.id, "incident.created", self.principal.subject, {"scenario_id": scenario_id, "seed": seed})
        self.session.commit()
        return self.detail(incident.id)

    def list_incidents(self) -> list[IncidentSummary]:
        incidents = self.session.scalars(select(Incident).where(Incident.tenant_id == self.tenant_id).order_by(Incident.created_at.desc())).all()
        return [IncidentSummary.model_validate(item) for item in incidents]

    def _record(self, incident: Incident) -> dict:
        return dict(incident.state or {})

    def detail(self, incident_id: str) -> IncidentDetail:
        incident = self._incident(incident_id)
        return self._detail(incident, self._record(incident))

    def _detail(self, incident: Incident, state: dict) -> IncidentDetail:
        return IncidentDetail(
            **IncidentSummary.model_validate(incident).model_dump(),
            anomalies=state.get("anomalies", []),
            evidence=state.get("evidence", []),
            hypotheses=state.get("hypotheses", []),
            agent_findings=state.get("agents", []),
            timeline=state.get("timeline", []),
            diagnosis=state.get("diagnosis"),
        )

    def _checkout_logs(self, incident: Incident) -> list[dict]:
        if incident.scenario_id not in {"fresh", "checkout_pool_exhaustion"}:
            return []
        rows = self.session.scalars(select(TelemetryEvent).where(
            TelemetryEvent.tenant_id == self.tenant_id,
            TelemetryEvent.event_type == "log",
            TelemetryEvent.service_id == f"{self.tenant_id}:checkout",
            TelemetryEvent.payload["incident_id"].as_string() == incident.id,
        ))
        return [{
            "timestamp": row.payload["received_at"],
            "event_time": row.timestamp.replace(tzinfo=UTC).isoformat(),
            "event_id": row.payload.get("event_id") or row.id,
            "instance_id": row.payload.get("instance_id"),
            "healthy_mechanism": row.payload.get("healthy_mechanism"),
            "message": row.payload["message"],
            "service_id": "checkout",
            "ingested": True,
        } for row in rows if isinstance(row.payload.get("message"), str) and row.payload.get("received_at")]

    async def investigate(self, incident_id: str, publish, cutoff: str | None = None) -> IncidentDetail:
        incident = self._incident(incident_id)
        state = self._record(incident)
        scenario = state["scenario"]
        logs = [*scenario["logs"], *self._checkout_logs(incident)]
        historical = cutoff is not None
        cutoff = cutoff or max((r["timestamp"] for r in logs + scenario["metrics"]), key=instant)
        metrics = [row for row in scenario["metrics"] if instant(row["timestamp"]) <= instant(cutoff)]
        metric_name = next((key for row in metrics for key in row if key not in {"timestamp", "label"}), "value")
        values = [float(row[metric_name]) for row in metrics if row.get(metric_name) is not None]
        anomalies = self.anomaly.detect(values, metric_name.split(".")[0], metric_name) if len(values) >= 4 else []
        samples = [{"time": row["timestamp"], "latency": float(row["checkout.p95_latency_ms"])} for row in metrics if "checkout.p95_latency_ms" in row]
        if samples and any(row.get("ingested") and row["timestamp"] == cutoff for row in logs):
            samples.append({"time": cutoff, "latency": samples[-1]["latency"], "carried_forward": True})
        report = diagnosis_report(incident_id, logs, cutoff, samples)
        evidence = [Evidence(id=row["id"], kind="log", label=row["service"], source_id=row["service"],
                             timestamp=row["time"], reliability=1, stance="neutral", excerpt=row["message"],
                             explanation="Recorded synthetic service log") for row in report["evidence"]]
        ranked = [RankedHypothesis(hypothesis_id=f"{item['service']}/{item['mechanism']}",
                    label=f"{item['service']}: {item['mechanism']}", score=item["rank_points"], rank=i,
                    supporting_evidence_ids=item["support"], contradicting_evidence_ids=item["counter"])
                  for i, item in enumerate(report["candidates"], 1)]
        if historical:
            return self._detail(incident, {
                "diagnosis": report,
                "anomalies": [item.model_dump(mode="json") for item in anomalies],
                "evidence": [item.model_dump(mode="json") for item in evidence],
                "hypotheses": [item.model_dump(mode="json") for item in ranked],
            })
        await publish("anomaly.detected", {"results": [item.model_dump(mode="json") for item in anomalies]})
        state["diagnosis"] = report
        agents = await self.orchestrator.run(incident_id, evidence, publish)
        state.update({
            "anomalies": [item.model_dump(mode="json") for item in anomalies],
            "evidence": [item.model_dump(mode="json") for item in evidence],
            "hypotheses": [item.model_dump(mode="json") for item in ranked],
            "agents": [item.model_dump(mode="json") for item in agents],
            "timeline": [
                {"type": "incident.created", "at": incident.created_at.isoformat()},
                {"type": "anomaly.detected", "at": datetime.now(UTC).isoformat()},
                {"type": "hypothesis.updated", "at": datetime.now(UTC).isoformat()},
            ],
        })
        incident = self._incident(incident_id, lock=True)
        revision_id = f"rev_{uuid4().hex}"
        report["investigation_revision"] = revision_id
        state["investigation_revision"] = revision_id
        self.session.add(InvestigationRevision(
            id=revision_id, incident_id=incident_id,
            snapshot={"actor": self.principal.subject, "diagnosis": report, "hypotheses": state["hypotheses"]},
        ))
        incident.state = state
        if incident.status in {"OPEN", "INVESTIGATED"}:
            incident.status = "INVESTIGATED"
        self._audit(incident_id, "investigation.completed", self.principal.subject,
                    {"uncertain": report["uncertain"], "revision": revision_id})
        self.session.commit()
        await publish("hypothesis.updated", report)
        return self.detail(incident_id)

    def simulate_action(self, incident_id: str, action: ActionRequest) -> SimulationResult:
        incident = self._incident(incident_id, lock=True)
        self.policy.enforce_simulation(action)
        if incident.status != "INVESTIGATED":
            raise PolicyError("INCIDENT_STATE_CONFLICT", "This incident cannot accept another simulation.", 409)
        if action.target_service == "checkout" and action.action_type == "rollback_deployment":
            action = action.model_copy(update={"parameters": {"target_version": "v2.18.0", **action.parameters}})
        if action.target_service == "checkout" and action.action_type == "increase_connection_pool":
            capacity = action.parameters.get("capacity")
            if type(capacity) is not int or not 1 <= capacity <= 200:
                raise PolicyError("INVALID_CAPACITY", "Choose a pool capacity from 1 to 200.", 422)
        state = self._record(incident)
        if not state.get("hypotheses") or state.get("diagnosis", {}).get("uncertain", True):
            raise PolicyError("INVESTIGATION_REQUIRED", "Investigate the incident before simulation.", 409)
        edges = [tuple(edge) for edge in state["scenario"]["topology"]["edges"]]
        severity = max((item["score"] for item in state.get("anomalies", [])), default=0.0)
        normalized_severity = min(1.0, severity / 5)
        result = self.twin.simulate(incident_id, action, edges, normalized_severity, action.seed or incident.seed)
        result.investigation_revision = state.get("investigation_revision")
        if action.target_service == "checkout":
            result.verification_thresholds = CHECKOUT_THRESHOLDS
        proposed = ProposedAction(
            id=f"act_{uuid4().hex[:12]}", incident_id=incident_id, action_type=action.action_type,
            target_service=action.target_service, state=ExecutionState.SIMULATED, parameters=action.parameters,
        )
        self.session.add(proposed)
        self.session.flush()
        self.session.add(SimulationRun(
            id=result.id, incident_id=incident_id, action_id=proposed.id, seed=result.simulation_seed,
            result=result.model_dump(mode="json"),
        ))
        self._audit(incident_id, "simulation.completed", "operator", result.model_dump(mode="json"))
        self.session.commit()
        return result

    def approve(self, incident_id: str, record: ApprovalRecord) -> ApprovalRecord:
        incident = self._incident(incident_id, lock=True)
        simulation = self.session.get(SimulationRun, record.simulation_id)
        if not simulation or simulation.incident_id != incident_id:
            raise NotFoundError("Simulation", record.simulation_id)
        self._ensure_current_simulation(incident, simulation)
        if not self.policy.verify_approval(record):
            raise PolicyError("INVALID_APPROVAL", "Approval is invalid or expired.", 403)
        self.session.add(Approval(**record.model_dump()))
        self._audit(incident_id, "approval.recorded", record.actor_id, {"approval_id": record.id, "signature": record.signature})
        self.session.commit()
        return record

    def _ensure_current_simulation(self, incident: Incident, simulation: SimulationRun) -> None:
        revision = simulation.result.get("investigation_revision")
        if not revision or revision != incident.state.get("investigation_revision"):
            raise PolicyError("STALE_SIMULATION", "Simulate again against the current investigation revision.", 409)
        if incident.status != "INVESTIGATED":
            raise PolicyError("INCIDENT_STATE_CONFLICT", "This incident already has an execution.", 409)

    def execute(self, incident_id: str, simulation_id: str, approval_id: str | None, idempotency_key: str) -> ExecutionResult:
        incident = self._incident(incident_id, lock=True)
        scoped_key = hashlib.sha256(f"{self.tenant_id}:{idempotency_key}".encode()).hexdigest()
        existing = self.session.scalar(select(Execution).where(Execution.idempotency_key == scoped_key, Execution.incident_id == incident_id))
        if existing:
            if existing.simulation_id != simulation_id or ("approval_id" in existing.result and existing.result["approval_id"] != approval_id):
                raise PolicyError("IDEMPOTENCY_CONFLICT", "Key already used for another simulation.", 409)
            self.session.commit()
            return ExecutionResult(**existing.result)
        simulation = self.session.get(SimulationRun, simulation_id)
        if not simulation or simulation.incident_id != incident_id:
            raise NotFoundError("Simulation", simulation_id)
        self._ensure_current_simulation(incident, simulation)
        action = ActionRequest.model_validate(simulation.result["action"])
        action_type = action.action_type
        if action_type != "scale_replicas":
            approval = self.session.get(Approval, approval_id) if approval_id else None
            if not approval or approval.simulation_id != simulation_id:
                raise PolicyError("POLICY_APPROVAL_REQUIRED", "This action requires Incident Commander approval.", 403)
            approval_record = ApprovalRecord.model_validate(approval)
            if not self.policy.verify_approval(approval_record):
                raise PolicyError("POLICY_INVALID_SIGNATURE", "The approval signature is invalid.", 403)
        now = datetime.now(UTC)
        checkout_model = any("checkout.p95_latency_ms" in row for row in incident.state["scenario"]["metrics"])
        capacity = int(incident.state["scenario"].get("checkout_capacity", 8))
        if checkout_model and action.target_service == "checkout":
            if action_type == "rollback_deployment" and action.parameters.get("target_version") == "v2.18.0":
                capacity = 28
            elif action_type == "increase_connection_pool":
                capacity = int(action.parameters["capacity"])
        telemetry = sample_after_action(incident.seed, capacity) if checkout_model else []
        result = ExecutionResult(
            id=f"exe_{uuid4().hex[:12]}", incident_id=incident_id, state=ExecutionState.EXECUTED,
            action_type=action_type, started_at=now, completed_at=now,
            detail="Action executed only against the deterministic synthetic simulator.",
            post_action_telemetry=telemetry,
        )
        self.session.add(Execution(
            id=result.id, incident_id=incident_id, simulation_id=simulation_id,
            idempotency_key=scoped_key, state=result.state, result={
                **result.model_dump(mode="json"), "approval_id": approval_id,
                "investigation_revision": simulation.result["investigation_revision"], "checkout_capacity": capacity,
            },
        ))
        incident.status = "EXECUTED"
        self._audit(incident_id, "execution.completed", "simulator", result.model_dump(mode="json"))
        try:
            self.session.commit()
        except IntegrityError:
            self.session.rollback()
            winner = self.session.scalar(select(Execution).where(Execution.simulation_id == simulation_id, Execution.incident_id == incident_id))
            if winner and winner.idempotency_key == scoped_key and winner.result.get("approval_id") == approval_id:
                return ExecutionResult(**winner.result)
            raise PolicyError("EXECUTION_CONFLICT", "The simulation or idempotency key has already been used.", 409)
        self.transition_event = "execution.completed"
        return result

    def verify(self, incident_id: str, execution_id: str) -> VerificationResult:
        incident = self._incident(incident_id, lock=True)
        execution = self.session.get(Execution, execution_id)
        if not execution or execution.incident_id != incident_id:
            raise NotFoundError("Execution", execution_id)
        previous = self.session.scalar(select(Verification).where(Verification.execution_id == execution_id))
        if previous and previous.result is not None:
            result = VerificationResult.model_validate(previous.result)
            self.session.commit()
            return result
        if previous:
            events = self.session.scalars(select(AuditEvent).where(
                AuditEvent.incident_id == incident_id,
                AuditEvent.tenant_id == self.tenant_id,
                AuditEvent.event_type.in_(["incident.recovered", "verification.failed"]),
            )).all()
            for event in events:
                if event.detail.get("execution_id") == execution_id:
                    result = VerificationResult.model_validate(event.detail)
                    self.session.commit()
                    return result
            raise PolicyError("LEGACY_VERIFICATION_UNAVAILABLE", "The legacy verification has no saved response.", 409)
        state = self._record(incident)
        criteria = ["latency_p95_below_250_ms", "error_rate_below_1_percent"]
        metric = next((k for row in state["scenario"]["metrics"] for k in row if k not in {"timestamp", "label"}), "")
        service_check = {"checkout.p95_latency_ms": "pool_occupancy_below_70_percent", "auth.failure_rate_pct": "auth_failure_rate_below_1_percent",
                         "inventory.heap_used_mb": "heap_below_600_mb", "redis.miss_rate_pct": "miss_rate_below_15_percent",
                         "payment.provider_429_rate_pct": "provider_429_rate_below_1_percent"}.get(metric)
        if service_check:
            criteria.append(service_check)
        start = instant(execution.result["started_at"]).timestamp()
        now = datetime.now(UTC).timestamp()
        windows = []
        seen_ticks = set()
        for row in execution.result.get("post_action_telemetry", []):
            tick = row.get("simulator_tick")
            if tick is not None and tick not in seen_ticks and start < row.get("observed_at", 0) <= now:
                windows.append(row)
                seen_ticks.add(tick)
        checks = {
            "latency_p95_below_250_ms": lambda row: row["latency_p95_ms"] < 250,
            "error_rate_below_1_percent": lambda row: row["error_rate_pct"] < 1,
            "pool_occupancy_below_70_percent": lambda row: row["pool_occupancy_pct"] < 70,
            "auth_failure_rate_below_1_percent": lambda row: row["auth_failure_rate_pct"] < 1,
            "heap_below_600_mb": lambda row: row["heap_used_mb"] < 600,
            "no_oom_for_three_windows": lambda row: row["heap_used_mb"] < 900,
            "miss_rate_below_15_percent": lambda row: row["cache_miss_rate_pct"] < 15,
            "provider_429_rate_below_1_percent": lambda row: row["provider_429_rate_pct"] < 1,
        }
        conditions = {key: len(windows) >= self.settings.verification_windows and all(checks[key](row) for row in windows[-self.settings.verification_windows:]) for key in criteria if key in checks}
        verified = len(conditions) == len(criteria) and all(conditions.values())
        pending = len(windows) < self.settings.verification_windows
        result = VerificationResult(
            incident_id=incident_id, execution_id=execution_id,
            state=ExecutionState.VERIFIED if verified else (ExecutionState.VERIFYING if pending else ExecutionState.FAILED),
            windows_observed=len(windows), windows_required=self.settings.verification_windows,
            conditions=conditions, observed_windows=windows, verified_at=datetime.now(UTC) if verified else None,
        )
        if pending:
            self.session.commit()
            return result
        self.session.add(Verification(
            incident_id=incident_id, execution_id=execution_id,
            windows_observed=result.windows_observed, criteria=conditions, verified=verified,
            result=result.model_dump(mode="json"),
        ))
        incident.status = result.state.value
        execution.state = result.state.value
        event_type = "incident.recovered" if verified else "verification.failed"
        self._audit(incident_id, event_type, self.principal.subject, result.model_dump(mode="json"))
        try:
            self.session.commit()
        except IntegrityError:
            self.session.rollback()
            winner = self.session.scalar(select(Verification).where(Verification.execution_id == execution_id))
            if winner and winner.result is not None:
                return VerificationResult.model_validate(winner.result)
            raise
        self.transition_event = event_type
        return result

    def postmortem(self, incident_id: str, *, generate: bool = False) -> PostmortemDocument:
        incident = self._incident(incident_id, lock=generate)
        existing = self.session.scalar(select(Postmortem).where(Postmortem.incident_id == incident_id))
        if existing:
            return PostmortemDocument.model_validate({**existing.content, "version": existing.version})
        if not generate:
            raise NotFoundError("Postmortem", incident_id)
        if incident.status != "VERIFIED":
            raise PolicyError("VERIFICATION_REQUIRED", "Recovery must be verified before postmortem generation.", 409)
        execution = self.session.scalar(select(Execution).where(
            Execution.incident_id == incident_id, Execution.state == "VERIFIED"
        ))
        revision_id = execution.result.get("investigation_revision") if execution else None
        revision = self.session.get(InvestigationRevision, revision_id) if revision_id else None
        if not revision or revision.incident_id != incident_id:
            raise PolicyError("VERIFIED_REVISION_REQUIRED", "This execution predates recorded investigation revisions.", 409)
        hypothesis = revision.snapshot["hypotheses"][0]
        document = PostmortemDocument(
            incident_id=incident_id,
            summary=f"Synthetic incident {incident.title} reached verified recovery.",
            impact="Synthetic workload only. External customer impact was not measured.",
            root_cause=f"{hypothesis['label']} (computed score {hypothesis['score']:.3f}).",
            resolution="Simulator action recorded in the incident audit trail.",
            citations=hypothesis["supporting_evidence_ids"],
            updated_at=datetime.now(UTC),
        )
        self.session.add(Postmortem(incident_id=incident_id, content=document.model_dump(mode="json")))
        self._audit(incident_id, "postmortem.generated", self.principal.subject, {"citations": document.citations, "revision": revision_id})
        self.session.commit()
        return document
