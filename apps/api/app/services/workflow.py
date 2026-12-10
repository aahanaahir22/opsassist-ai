from __future__ import annotations

import hashlib
import json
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
    Postmortem,
    ProposedAction,
    SimulationRun,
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

    def _incident(self, incident_id: str, *, for_update: bool = False) -> Incident:
        query = select(Incident).where(Incident.id == incident_id, Incident.tenant_id == self.tenant_id)
        if for_update:
            query = query.with_for_update()
        incident = self.session.scalar(query)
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
        state = self._record(incident)
        return IncidentDetail(
            **IncidentSummary.model_validate(incident).model_dump(),
            anomalies=state.get("anomalies", []),
            evidence=state.get("evidence", []),
            hypotheses=state.get("hypotheses", []),
            agent_findings=state.get("agents", []),
            timeline=state.get("timeline", []),
            diagnosis=state.get("diagnosis"),
        )

    async def investigate(self, incident_id: str, publish, cutoff: str | None = None) -> IncidentDetail:
        incident = self._incident(incident_id)
        state = self._record(incident)
        scenario = state["scenario"]
        cutoff = cutoff or max((r["timestamp"] for r in scenario["logs"] + scenario["metrics"]), key=instant)
        metrics = [row for row in scenario["metrics"] if instant(row["timestamp"]) <= instant(cutoff)]
        metric_name = next((key for row in metrics for key in row if key not in {"timestamp", "label"}), "value")
        values = [float(row[metric_name]) for row in metrics]
        anomalies = self.anomaly.detect(values, metric_name.split(".")[0], metric_name) if len(values) >= 4 else []
        samples = [{"time": row["timestamp"], "latency": float(row["checkout.p95_latency_ms"])} for row in metrics if "checkout.p95_latency_ms" in row]
        report = diagnosis_report(incident_id, scenario["logs"], cutoff, samples)
        evidence = [Evidence(id=row["id"], kind="log", label=row["service"], source_id=row["service"],
                             timestamp=row["time"], reliability=1, stance="neutral", excerpt=row["message"],
                             explanation="Recorded synthetic service log") for row in report["evidence"]]
        ranked = [RankedHypothesis(hypothesis_id=f"{item['service']}/{item['mechanism']}",
                    label=f"{item['service']}: {item['mechanism']}", score=item["rank_points"], rank=i,
                    supporting_evidence_ids=item["support"], contradicting_evidence_ids=item["counter"])
                  for i, item in enumerate(report["candidates"], 1)]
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
        incident.state = state
        incident.status = "INVESTIGATED"
        self._audit(incident_id, "investigation.completed", "agent_council", {"uncertain": report["uncertain"]})
        self.session.commit()
        await publish("hypothesis.updated", report)
        return self.detail(incident_id)

    @staticmethod
    def _revision(value: object) -> str:
        payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(payload.encode()).hexdigest()

    def _simulation_scope(self, incident: Incident, simulation: SimulationRun) -> str | None:
        evidence_revision = simulation.result.get("evidence_revision")
        if not evidence_revision:
            return None  # Approvals created before evidence binding retain their original contract.
        if self._revision(self._record(incident).get("diagnosis")) != evidence_revision:
            raise PolicyError("EVIDENCE_CHANGED", "Investigate and simulate again using the current evidence.", 409)
        return self._revision([self.tenant_id, incident.id, simulation.result])

    def simulate_action(self, incident_id: str, action: ActionRequest) -> SimulationResult:
        incident = self._incident(incident_id)
        self.policy.enforce_simulation(action)
        state = self._record(incident)
        if not state.get("hypotheses") or state.get("diagnosis", {}).get("uncertain", True):
            raise PolicyError("INVESTIGATION_REQUIRED", "Investigate the incident before simulation.", 409)
        edges = [tuple(edge) for edge in state["scenario"]["topology"]["edges"]]
        severity = max((item["score"] for item in state.get("anomalies", [])), default=0.0)
        normalized_severity = min(1.0, severity / 5)
        result = self.twin.simulate(incident_id, action, edges, normalized_severity, action.seed or incident.seed)
        result.evidence_revision = self._revision(state["diagnosis"])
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

    def approve(self, incident_id: str, simulation_id: str, actor_id: str,
                actor_role: str, acknowledgement: bool) -> ApprovalRecord:
        incident = self._incident(incident_id, for_update=True)
        simulation = self.session.get(SimulationRun, simulation_id)
        if not simulation or simulation.incident_id != incident_id:
            raise NotFoundError("Simulation", simulation_id)
        scope = self._simulation_scope(incident, simulation)
        record = self.policy.approve(simulation_id, actor_id, actor_role, acknowledgement, scope)
        self.session.add(Approval(**record.model_dump()))
        self._audit(incident_id, "approval.recorded", record.actor_id, {
            "approval_id": record.id, "signature": record.signature,
            "simulation_id": simulation_id, "evidence_revision": simulation.result.get("evidence_revision"),
        })
        self.session.commit()
        return record

    def execute(self, incident_id: str, simulation_id: str, approval_id: str | None, idempotency_key: str) -> ExecutionResult:
        incident = self._incident(incident_id, for_update=True)
        scoped_key = hashlib.sha256(f"{self.tenant_id}:{idempotency_key}".encode()).hexdigest()
        existing = self.session.scalar(select(Execution).where(Execution.idempotency_key == scoped_key, Execution.incident_id == incident_id))
        if existing:
            if existing.simulation_id != simulation_id:
                raise PolicyError("IDEMPOTENCY_CONFLICT", "Key already used for another simulation.", 409)
            return ExecutionResult(**existing.result)
        simulation = self.session.get(SimulationRun, simulation_id)
        if not simulation or simulation.incident_id != incident_id:
            raise NotFoundError("Simulation", simulation_id)
        scope = self._simulation_scope(incident, simulation)
        action_type = simulation.result["action"]["action_type"]
        if action_type != "scale_replicas":
            approval = self.session.get(Approval, approval_id) if approval_id else None
            if not approval or approval.simulation_id != simulation_id:
                raise PolicyError("POLICY_APPROVAL_REQUIRED", "This action requires Incident Commander approval.", 403)
            approval_record = ApprovalRecord.model_validate(approval)
            if not self.policy.verify_approval(approval_record, scope):
                raise PolicyError("POLICY_INVALID_SIGNATURE", "The approval signature is invalid.", 403)
        now = datetime.now(UTC)
        checkout_model = any("checkout.p95_latency_ms" in row for row in incident.state["scenario"]["metrics"])
        restored = action_type in {"rollback_deployment", "increase_connection_pool"} and simulation.result["action"]["target_service"] == "checkout"
        telemetry = sample_after_action(incident.seed, restored) if checkout_model else []
        result = ExecutionResult(
            id=f"exe_{uuid4().hex[:12]}", incident_id=incident_id, state=ExecutionState.EXECUTED,
            action_type=action_type, started_at=now, completed_at=now,
            detail="Action executed only against the deterministic synthetic simulator.",
            post_action_telemetry=telemetry,
        )
        self.session.add(Execution(
            id=result.id, incident_id=incident_id, simulation_id=simulation_id,
            idempotency_key=scoped_key, state=result.state, result=result.model_dump(mode="json"),
        ))
        self._audit(incident_id, "execution.completed", "simulator", result.model_dump(mode="json"))
        try:
            self.session.commit()
        except IntegrityError:
            self.session.rollback()
            winner = self.session.scalar(select(Execution).where(Execution.simulation_id == simulation_id, Execution.incident_id == incident_id))
            if winner and winner.idempotency_key == scoped_key:
                return ExecutionResult(**winner.result)
            raise PolicyError("EXECUTION_CONFLICT", "The simulation or idempotency key has already been used.", 409)
        return result

    def verify(self, incident_id: str, execution_id: str) -> VerificationResult:
        self._incident(incident_id)
        execution = self.session.get(Execution, execution_id)
        if not execution or execution.incident_id != incident_id:
            raise NotFoundError("Execution", execution_id)
        state = self._record(self._incident(incident_id))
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
        result = VerificationResult(
            incident_id=incident_id, execution_id=execution_id, state=ExecutionState.VERIFIED if verified else ExecutionState.FAILED,
            windows_observed=len(windows), windows_required=self.settings.verification_windows,
            conditions=conditions, observed_windows=windows, verified_at=datetime.now(UTC) if verified else None,
        )
        verification_row = self.session.scalar(select(Verification).where(Verification.execution_id == execution_id))
        if verification_row:
            return result
        self.session.add(Verification(
            incident_id=incident_id, execution_id=execution_id,
            windows_observed=result.windows_observed, criteria=conditions, verified=verified,
        ))
        incident = self._incident(incident_id)
        incident.status = "VERIFIED" if verified else "FAILED"
        self._audit(incident_id, "incident.recovered" if verified else "verification.failed", "verification_agent", result.model_dump(mode="json"))
        self.session.commit()
        return result

    def postmortem(self, incident_id: str) -> PostmortemDocument:
        incident = self._incident(incident_id)
        if incident.status != "VERIFIED":
            raise PolicyError("VERIFICATION_REQUIRED", "Recovery must be verified before postmortem generation.", 409)
        state = self._record(incident)
        hypothesis = state["hypotheses"][0]
        existing = self.session.scalar(select(Postmortem).where(Postmortem.incident_id == incident_id))
        if existing:
            return PostmortemDocument(**existing.content)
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
        self._audit(incident_id, "postmortem.generated", "postmortem_writer", {"citations": document.citations})
        self.session.commit()
        return document
