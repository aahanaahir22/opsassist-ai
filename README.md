# OpsAssist AI

**Evidence-driven incident investigation and safe remediation simulation** · Python, FastAPI, React, PostgreSQL and FAISS.

Investigate a service incident, compare ranked root-cause hypotheses against timestamped evidence, and see why a diagnosis is returned or withheld. Remediation is restricted to a synthetic simulator; the project does not control production infrastructure.

[Recorded checkout replay](https://opsassist-ai-fawn.vercel.app/) · [Fresh investigation sandbox](https://opsassist-ai-fawn.vercel.app/sandbox) · [Engineering review](https://opsassist-ai-fawn.vercel.app/engineering) · [CI](https://github.com/aahanaahir22/opsassist-ai/actions/workflows/ci.yml)

## Results a reviewer can reproduce

| Evaluation | Observed result |
|---|---|
| Held-out synthetic incident diagnosis | 5 correct, 5 abstentions across 10 incidents. Three abstentions were answerable. [Raw results](docs/release/evidence/diagnosis-test.json) |
| Experimental ranker | 24/30 answerable cases correct versus 6/30 for public rules, on a project-authored synthetic test split. [Method and evidence](docs/release/PORTFOLIO.md) |
| Durable investigation workflow | PostgreSQL-backed approvals, recovery and verification against simulated remediation. [Reproduction guide](docs/release/PORTFOLIO.md) |

These results characterize the recorded test corpus and controlled workflow, not real incident response accuracy or production automation.

**Archived versus current diagnosis results.** The linked held-out report is an archived run (engine SHA-256 `ebec88aad9392930f2457f4c1088a345f5c4e78f31fb33e5746da300d119b064`). A December 29, 2026 rerun of the current engine (`243a123b3c049c62c62550e19afbb6b719eee7235b3ee77396c756aa9e39910c`) reproduced five correct answers and five abstentions, with six of eight answerable cases appearing in the top three rather than seven in the archive. Check the engine hash when comparing results. Run `python scripts/evaluate_diagnosis.py test` and `python -m unittest discover -s scripts -p test_evaluate_diagnosis.py` from the repository root to reproduce the current result and dataset-validation checks.

## Walk through one incident

1. In the recorded replay, follow the checkout latency spike to a connection-pool warning, then to the log that says the pool reached its limit.
2. Open the ranked explanations in the sandbox. The pool timeout contributes one point. The downstream payment timeout and successful provider probe help assess the provider-outage explanation. A candidate must have a positive score and lead outright. Ties and weak evidence produce abstentions.
3. Run a fresh investigation to generate synthetic checkout observations through the Python API. The [engineering review](https://opsassist-ai-fawn.vercel.app/engineering) includes a generic-error abstention and an earlier run where a historical message misled the ranker.

On ten held-out synthetic incidents, the release evaluator answered five correctly and abstained on five, including three cases with an answer in the fixture. The durable approval and recovery workflow was tested separately on local PostgreSQL with simulated remediation.

The portfolio suite compares the public rules with an experimental ranker on 132 project-authored scenarios across 54 groups. On its 30 answerable test cases, the experimental ranker diagnosed 24 correctly versus 6 for the public rules. The result measures sensitivity to this synthetic corpus. [Reproduce the SQL dashboard and PostgreSQL recovery drill](docs/release/PORTFOLIO.md)

[Diagnosis implementation](apps/api/app/services/diagnosis.py) · [Evaluation command](docs/release/RELEASE.md) · [Raw held-out results](docs/release/evidence/diagnosis-test.json) · [Release walkthrough](docs/release/WALKTHROUGH.md)

## What is real

- FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL with SQLite fallback, structured logs, OpenAPI and WebSockets.
- Rolling Z-score, Isolation Forest, change-point and rate-of-change detectors with deterministic tests.
- TF-IDF features plus DBSCAN, temporal/trace/service/dependency evidence and secret redaction for correlation.
- Versioned chunks with exact citations, metadata/trust filters and injection detection. A dedicated Sentence Transformer + FAISS service atomically promotes persistent index versions; transparent TF-IDF remains the local no-download fallback.
- Eleven independently invoked, schema-constrained OpenAI agents coordinated by an async state machine, with evidence-ID validation and typed partial fallback. Offline mode remains deterministic and reproducible.
- Auth0 Universal Login and Organizations, RS256/JWKS token verification, endpoint permissions and database-enforced tenant filters. The public portfolio profile stays explicitly unauthenticated; the production profile fails closed when Auth0 is incomplete.
- Configurable weighted root-cause ranking with contradiction penalties.
- Deterministic graph-based estimates for rollback, restart, scaling, pool-size and integration-disable actions.
- Backend policy enforcement, signed approvals, role checks, idempotent execution, immutable-style audit events and verification gates.
- Five versioned scenario datasets and generated evaluation artifacts.

## Architecture

```mermaid
flowchart TD
  UI["Next.js / Auth0 SPA"] -->|JWT · REST · WebSocket| API["FastAPI + RBAC"]
  API --> CORE["Typed investigation agents"]
  CORE --> DB[("PostgreSQL")]
  CORE --> RAG["FAISS indexer"]
  API --> REDIS["Redis limits"]
  API --> SAFE["Policy + synthetic simulator"]
  API --> OBS["OTel · Prometheus · Grafana"]
  SAFE --> AUDIT["Signed approval · verification"]
```

The frontend remains at repository root because moving it would break the existing Sites deployment contract. The Python application lives under `apps/api`.

## Incident lifecycle

```mermaid
stateDiagram-v2
  [*] --> OPEN
  OPEN --> INVESTIGATED: detect · correlate · retrieve
  INVESTIGATED --> SIMULATED: estimate action
  SIMULATED --> APPROVED: signed role approval
  APPROVED --> EXECUTED: simulator only
  EXECUTED --> VERIFYING: observe telemetry
  VERIFYING --> VERIFIED: 3 passing windows
  VERIFYING --> FAILED: criteria fail
  VERIFIED --> POSTMORTEM
```

## Repository shape

```text
app/                       existing visual frontend
lib/                       typed browser API client
apps/api/app/              FastAPI, schemas, database and services
apps/api/migrations/       Alembic migration
apps/api/tests/            backend and workflow tests
apps/indexer/              persistent Sentence Transformer + FAISS service
apps/backup/               PostgreSQL backup runner
ai/                        package boundaries for AI/ML extensions
simulator/                 package boundaries for twin extensions
data/scenarios/            five reproducible incident datasets
data/runbooks/             versioned knowledge documents
data/evaluation/           queries and generated results
scripts/                   index, seed and evaluation commands
docs/                      architecture, API, RAG, safety and demo docs
infra/                     OTel Collector, Prometheus alerts and Grafana dashboard
.github/workflows/ci.yml   Python, frontend, containers and secret scan
```

## Local setup

### Docker

```bash
cp .env.example .env
docker compose up --build
```

The UI is available at `http://localhost:3000`; API docs are at `http://localhost:8000/docs`.

### Without Docker

Run these commands from a checkout without the Compose `.env` file. The API
loads `.env` automatically, and the Compose example points to hostnames such
as `postgres` and `redis` that are only available on the Docker network. With
no `.env`, the local API uses SQLite and offline diagnosis by default.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e 'apps/api[dev]'
export PYTHONPATH="$PWD/apps/api"
export OPSASSIST_DATA_DIR="$PWD/data"
uvicorn app.main:app --app-dir apps/api --reload
```

In a second terminal:

```bash
npm ci
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1 \
NEXT_PUBLIC_WS_URL=ws://localhost:8000/api/v1/events npm run dev -- --host localhost --port 5173 --strictPort
```

Open `http://localhost:5173/sandbox`. Use `localhost` in the browser URL to
match the API's default allowed origins. To check that the API can reach its
database, run `curl -fsS http://localhost:8000/api/v1/ready`.

## Reproducible commands

```bash
python scripts/build_index.py
python scripts/evaluate_retrieval.py
python scripts/seed_demo.py
python scripts/evaluate_all.py
pytest apps/api/tests -q
npm run lint
npx tsc --noEmit
npm test
```

For semantic embeddings and FAISS:

```bash
OPSASSIST_EMBEDDING_BACKEND=sentence_transformer python scripts/build_index.py
```

The default local TF-IDF index avoids a model download. The production Compose/Railway indexer uses `sentence-transformers/all-MiniLM-L6-v2`, writes a versioned FAISS artifact, validates its manifest and promotes it atomically through `current.json`. Generated indexes, databases and model caches are intentionally ignored; rebuild them from source.

## Production profile

The production-like topology is API + PostgreSQL + Redis + semantic indexer, with optional OTel Collector, Prometheus and Grafana services. Configure Auth0 Organizations and the OpenAI key as deployment secrets, then set:

```bash
OPSASSIST_ENVIRONMENT=production
OPSASSIST_AUTO_CREATE_SCHEMA=false
OPSASSIST_AUTH_REQUIRED=true
OPSASSIST_AI_MODE=openai
```

Alembic must succeed before Uvicorn starts. Railway currently enforces this as a single-replica container startup gate because its pre-deploy phase could not reach the private database; larger deployments should move the same command to a serialized release job. See [docs/authentication.md](docs/authentication.md) and [docs/production-operations.md](docs/production-operations.md).

## API example

```bash
curl -s http://localhost:8000/api/v1/incidents/simulate \
  -H 'content-type: application/json' \
  -d '{"scenario_id":"checkout_pool_exhaustion","seed":847}'
```

Connect to `ws://localhost:8000/api/v1/events?incident_id=inc_...` for events such as `agent.started`, `evidence.created`, `hypothesis.updated`, `simulation.completed`, `approval.recorded`, and `incident.recovered`.

## Methods and evaluation

Root-cause scores are a normalized weighted sum of temporal precedence, anomaly severity, dependency centrality, trace relationships, deployment proximity, historical similarity, runbook relevance and agent agreement, multiplied by a contradiction penalty. The UI can display the returned components directly.

Evaluation scripts compute anomaly precision/recall/F1 and retrieval Precision@K, Recall@K and MRR from checked-in files. The current compact benchmark is intentionally small; scores demonstrate reproducibility, not production validity. See [docs/evaluation.md](docs/evaluation.md).

## Safety and limitations

- No production infrastructure connector exists.
- Remediation always targets the checked-in synthetic simulator. Auth0, PostgreSQL, Redis, OpenAI and telemetry integrations do not add a connector to customer infrastructure.
- The datasets are compact and synthetic; evaluation numbers do not predict real-world SRE performance.
- The agent state machine returns evidence summaries, not hidden chain-of-thought.
- OpenAI mode requires an operator-supplied secret and emits schema-validated findings with exact evidence references. It falls back to a labelled partial offline result on provider failure.
- Simulation is deterministic counterfactual estimation, not a production guarantee.

See [docs/safety.md](docs/safety.md), [SECURITY.md](SECURITY.md), and [CONTRIBUTING.md](CONTRIBUTING.md).

## Review the replay and diagnosis locally

The homepage is the offline recorded workspace. Its storyboard is defined in `lib/checkout-snapshot.ts`. At each observation it uses one frame for headline metrics, chart history, checkout health and visible evidence. The error-rate and pool series are authored synthetic replay values. The public sandbox runs fresh synthetic observations through the Python investigator; it displays incoming telemetry separately from log-rule ranking and abstains when the evidence ties or is insufficient. Hardware, external SaaS and real incidents are outside these evaluations.

- **Replay regression** — `node --test tests/checkout-snapshot.test.mjs`.
- **Independent inference and citation cutoffs** — `PYTHONPATH=apps/api python -m pytest apps/api/tests/test_independent_diagnosis.py`.
- **Sample checkout trace** — `data/scenarios/checkout_pool_exhaustion/traces.jsonl`, with associated logs and metrics beside it.
- **Ranking and failure cases** — [Engineering Review](https://opsassist-ai-fawn.vercel.app/engineering). Run `python scripts/evaluate_diagnosis.py test` and `python scripts/evaluate_evidence_quality.py` for the raw output.
- **Docker** — From the repository root, `docker compose up --build`. Use the endpoints in the setup section above. The locally hosted backend is the persistent simulated workflow.

### Sandbox request flow and reproducible sample

```mermaid
flowchart TD
    A["Sandbox opens"] --> F["Recorded report plus trace"]
    B["Run investigation"] --> C["Python API generates observations"]
    C --> D["Cutoff filters logs and ranker scores evidence"]
    D --> E["Validate and display live report"]
    C -->|"Failure or 12-second deadline"| F
    E -->|"Invalid response"| F
```

The recorded report is computed from `lib/checkout-replay.json` by the same deterministic ranker as the live sandbox. `lib/checkout-sample-diagnosis.json` is both a checked-in fixture and a complete example response. Supporting links reference logs present by the observation cutoff. The provider probe is separately annotated as counter-evidence for an alternative explanation. It does not penalize the checkout candidate or imply that every provider request succeeded. Rank points are rule weights. Reworded errors and retries with changed timestamps remain documented failure cases.

```bash
# Node 22+, Python 3.12+; from the repository root
npm ci
python scripts/export_sample_diagnosis.py --check
node --test tests/sandbox-report.test.mjs tests/checkout-snapshot.test.mjs
npm run build:pages

# Run the browser workflow against the locally running FastAPI profile
python -m pip install -e 'apps/api[dev]'
npx playwright install chromium
npm run test:e2e -- tests/e2e/staged-release.spec.ts
```

Use `python scripts/export_sample_diagnosis.py` to regenerate the fixture after changing the inputs or ranker. For a local Docker stack see the Docker setup above. The Vercel public sandbox uses its same-origin Python function. A configured FastAPI deployment uses the same 12-second budget across token acquisition, creation, investigation, and response loading. The sample remains inspectable while requests run and after failures. Cancel stops the browser waiting. A persistent backend may already have created an incident by then.

### Audit the investigation cutoff

The latency slider selects a server-scored observation window. The metric sample and decision cutoff share a timestamp. Logs are events and only appear if they occurred at or before that cutoff. Their latest timestamp may precede a later metric sample. The chart identifies p95 as a synthetic checkout measurement. The diagnosis uses the log prefix.

The backend returns a decision code per scored window: `no_matches`, `nonpositive`, `tie`, or `ranked`. Each distinct matching log contributes +1 and a same-service healthy signal contributes −1. A winner needs a strictly positive score and must outrank every alternative. Authored benchmark results and limitations are presented in the [Engineering Review](https://opsassist-ai-fawn.vercel.app/engineering).

To inspect a real API response locally, start the public Python handler from the repository root:

```bash
python -c 'from http.server import HTTPServer; from api.sandbox import handler; HTTPServer(("127.0.0.1", 8089), handler).serve_forever()'
# In a second terminal
curl -fsS -X POST http://127.0.0.1:8089/api/sandbox | python -m json.tool
```

### Ingest logs from a running service

The JSONL adapter accepts one trusted, pre-scoped incident export. Each line needs a timezone-aware timestamp, a service ID, and a short message. The limits are 2 MiB, 10,000 records, and 4,096 characters per message. The adapter rejects malformed rows with a line number, excludes future events, and passes normalized records to the same ranker used by the sandbox. Keep sensitive logs local. Redact credentials and personal data before sharing an export.

```mermaid
flowchart LR
  A["Instrumented HTTP service"] --> B["JSONL export"]
  B --> C["Validate and normalize"]
  C --> D["Apply cutoff and rank"]
  D --> E["Cited diagnosis or abstention"]
```

```bash
python scripts/benchmark_service_drills.py --logs-dir ops-drill-logs > drill-results.json
python scripts/ingest_telemetry.py ops-drill-logs/pool-1.jsonl \
  --incident-id pool-1 --cutoff "$(python -c 'import json;print(next(r["cutoff"] for r in json.load(open("drill-results.json"))["cases"] if r["id"]=="pool-1"))')"
PYTHONPATH=apps/api python -m pytest apps/api/tests/test_file_ingestion.py -q
```

The [engineering page](https://opsassist-ai-fawn.vercel.app/engineering) links the raw output and emitted logs. The timings measure loopback traffic and file ranking on the recorded environment. The five conditions repeat under a two-client workload. This measures controlled service behavior, not operational accuracy at scale. The file adapter does not implement stream checkpoints or tenant authorization. Scope external telemetry by incident and tenant before passing a trusted export to it.

**Why rules?** We can trace every point to an observed log and reproduce the decision without training data. The cost is sensitivity to paraphrases and stale events. Evidence timestamps and ingestion timestamps should be separate in a streaming design. A learned scorer would need representative labels and a blinded comparison against this baseline before replacing it.

The public sandbox can display three captured drill reports alongside the recorded checkout timeline. The [plain-text results](https://opsassist-ai-fawn.vercel.app/engineering/quick-proof.txt) and [standalone reproduction bundle](https://opsassist-ai-fawn.vercel.app/engineering/opsassist-proof.zip) can be opened without JavaScript or a GitHub session. Regenerate the captured examples with `python scripts/export_drill_examples.py`.

### Verify the historical replay fix

The file adapter accepts optional `event_id` and `event_time` fields. `timestamp` is arrival time. The ranker deduplicates IDs within a service and marks source events older than five minutes at the selected cutoff as excluded. Source timestamps later than arrival time are discarded as inconsistent. Without source metadata, explicit previous-pod and previous-container OOM messages stay visible as context with zero points. A generic historical message without trustworthy metadata can still be mistaken for a current event.

Run `python scripts/benchmark_service_drills.py --logs-dir fresh-capture > paired-results.json` to exercise both implementations on the same newly emitted logs. The frozen baseline is copied from `f03c05b`. Each JSON result includes both predictions. The [paired report](https://opsassist-ai-fawn.vercel.app/engineering/freshness-drills.json) is separate from the original archived report.
