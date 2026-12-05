# OpsAssist review candidate

This candidate keeps the public replay and the disposable Vercel function separate from the durable checkout workflow. No remediation leaves the simulator.

## Verification

| Scope | Evidence |
| --- | --- |
| Paired loopback drills | The pre-change rerun and candidate rerun both diagnosed 36/48 faults, produced 0/12 healthy false alerts, and abstained on 12 faults and 12 healthy cases. Frozen earlier comparator: 24/48 fault diagnoses and 3/12 healthy false alerts. These are repeated controlled conditions. |
| Original authored test split | The pre-change rerun and [candidate output](evidence/diagnosis-candidate.json) both found 5/8 answerable cases at rank one and answered 5/10 overall. |
| New authored holdout | [Case-level output](../../public/engineering/checkout-holdout.json) records 2/4 correct first choices on answerable cases and 2/8 answered. The other two answerable cases were opaque pool and paraphrased certificate failures. |
| Durable local API | [Four-client PostgreSQL 16.16 run](../../public/engineering/lifecycle-candidate.json) completed 12 checkouts. Execution and verification retries returned stored responses and each committed one logical audit transition. Local diagnosis p95 was 543.07 ms over 12 requests. Restarting the API against a separate physical restore preserved checkout `inc_4f1874396830`, execution `exe_37cd5ad2c377`, and audit event `e08e57ee-aa4c-4a73-83e9-2e5ac08b73b2`. The previous 0003 schema upgraded while preserving pre-upgrade incident data. The older 582.57 ms result used a separate PostgreSQL 16.2 run; compare this as context, not as a speedup. |
| Browser | The local desktop lifecycle, fallback and critical accessibility checks passed. A 390 px reduced-motion check covered sandbox, engineering, and keyboard citation focus. New topology JavaScript is loaded separately after opening the animation; the minified initial page chunk was approximately 703 KiB, versus approximately 1.6 MB in the audited local build. In a [matched local mobile-throttled Next production comparison](evidence/mobile-route-candidate.json), initial JavaScript transfer fell from 665,170 to 420,686 bytes. Median first contentful paint was 1,320 ms before and 1,400 ms after across three cold runs each. This sample does not establish a paint improvement. |
| Authenticated staging | Use two Auth0 organizations with appropriate incident and approval roles. Capture one hosted incident's revision, approval actor, execution and verification IDs, then rehearse the staging save/restore and rollback before promotion. |
| Release | The hosted acceptance checks are separate from local evidence. The Pages deployment runs the public smoke job after deployment. Run the same check manually to verify a Vercel-only release. |

The public function has no model calls. Optional OpenAI provider behavior and token use require a configured model and a separate groundedness study. Offline agent summaries do not influence ranking. The bundled runbook catalog is read-only in this release. The process-local WebSocket feed can be refreshed from the REST audit after a reconnect.

## Reproduce

```sh
python scripts/build_evaluation_release.py
python scripts/benchmark_service_drills.py
python scripts/evaluate_diagnosis.py test
python scripts/evaluate_diagnosis.py test --checkout-holdout
python scripts/evaluate_evidence_quality.py
npm run build:pages
npm test
npm run test:e2e
node scripts/smoke_public.mjs
```

Use a fresh disposable PostgreSQL database for the lifecycle benchmark. Install the API development dependencies, set `OPSASSIST_DATABASE_URL`, run `alembic -c apps/api/alembic.ini upgrade head`, and start Uvicorn on loopback port 8182. Run `OPSASSIST_BENCHMARK_DATABASE="disposable PostgreSQL 16" python scripts/benchmark_lifecycle.py`. The health endpoint reports API process availability. Readiness checks database connectivity and the published evaluation artifact. Verify any optional retrieval, model, or Auth0 provider separately.

## Migration and API changes

- Back up before applying `0004_investigation_history`. It adds the revision table and a nullable verification result column. Existing incident and audit rows remain readable. Existing verifications can be returned from their persisted audit result. Pre-migration pending simulations lack revision binding and must be recreated after reinvestigation.
- Passing a cutoff to the investigation request is a read-only calculation. A full investigation saves a revision ID in its diagnosis response. Subsequent simulations show that revision, the action parameters and verification thresholds.
- Pending verification returns `VERIFYING`. A completed result returns `VERIFIED` or `FAILED` and is reused on retry. Audit and the incident state record the committed transition.
- Create a postmortem with POST, read it with GET, and include its current version in PATCH. The bundled corpus write route reports its read-only scope explicitly. The evaluation endpoint retains its response envelope with additive provenance fields and replaces the fixture-era metrics.
- To roll back a release, restore the prior application deployment first and leave the additive migration in place. A destructive downgrade removes investigation revisions and saved verification results; use a tested backup and an explicit data-loss decision before downgrading the database.

CI separates the health smoke test from the PostgreSQL workflow benchmark. The public deployment smoke checks redirect destinations, two distinct fresh incident IDs, evidence navigation, and recorded fallback.
