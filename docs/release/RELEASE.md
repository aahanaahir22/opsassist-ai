# Staged release decision

**Hold production promotion.** Public sample: https://opsassist-ai-fawn.vercel.app/. The recorded replay and benchmark dashboard are available on the public deployment. Candidate diagnosis runs on demand. The durable approval workflow currently requires configuration of a separate authenticated FastAPI service and persistent database. Railway's configured public health URL returned HTTP 404, “Application not found.” No paid service or production data was used.

## Engineering evidence

- The baseline, including commands, is in BASELINE.md. The original live workflow could access answers. The candidate calls the observation loader, while the evaluation loader separately reads labels. The pure diagnostic function receives incident ID, timestamped service logs and a cutoff. SHA-derived evidence references include incident identity. The current ranker recognizes explicit message patterns; it does not infer unseen causes from traces or topology. Runbooks are retrieved separately for operator review.
- Twenty-six backend tests passed with 82% application statement coverage. Tests include fixture renaming, physically missing answer files, equivalent predictions after label changes, future-event filtering, citation scope, ambiguity, authorization, signed approval expiry, and missing/stale/unhealthy recovery windows.
- The challenge contains 2 development, 3 validation and 10 test incident cases with separate answer files. Among eight answerable test cases the first choice was correct five times. Five of ten cases received answers, all five correct. Three answerable cases elicited abstention. The other two abstentions were appropriate. The earliest-warning baseline selected the affected consumer on all eight answerable cases and identified zero correct causal services. The challenge design biases against this baseline. No test case supplied three distinct ranked candidates; the top-three statistic should not be interpreted as a meaningful three-way ranking benchmark.
- By answerable family, top-1 hits were pool exhaustion 1/1, expired certificate 1/2, memory exhaustion 1/2, throttling 1/2 and cache burst 1/1. Case test-7 said “peer validity ended yesterday”; the rules missed that paraphrase. In test-6 historical OOM and current certificate messages tied. These authored cases do not establish generalization to real incidents. The workload generator produces fresh variations of checkout contention; other mechanisms are exercised by separate tests.
- The stream benchmark is separate: 220 synthetic streams total, 60 held out. Freezing the baseline during alarms changed point recall from 47/486 to 267/486. Both methods detected 31/36 events. False alert starts rose from 0.30 to 0.47 per observed healthy hour. This comparison is exploratory because the test distribution had been seen. No detector was promoted on its strength.
- In disposable PostgreSQL 16.2, 12 four-client lifecycles took 2.99 seconds and produced zero failed requests. Each lifecycle included concurrent same-key execution retries. HTTP diagnosis p95 was 583 ms. Each simulation produced one committed execution audit record. See evidence/lifecycle.json for counts and all timing distributions. Small per-route samples make p99 unstable.
- Local staging Chromium verified one unique incident to VERIFIED with three simulated observation windows and checked the unavailable state. A separate restart drill recovered the same execution ID after API restart, restored execution identity and idempotency key into a clean database, and passed upgrade–downgrade–upgrade migrations. This tested restart after commit and before client retry; a forced crash midway through an uncommitted transaction and deployed WebSocket reconnect remain unverified.
- Bandit reported two low-severity uses of a pseudorandom generator in synthetic workload sampling. Python dependency-audit output and the frontend advisory results are retained under evidence/. The original npm production dependency scan reported eight findings, including one critical. Next.js was upgraded to 16.4.6 and four transitive dependencies were updated. The final production dependency scan reported zero known advisories. The Python environment audit reported zero known advisories. These are scan results only.

## Reproduce

Run from repository root, using CPython 3.12 and Node 22 or 24:

~~~sh
python -m venv .venv
. .venv/bin/activate
pip install -e 'apps/api[dev]' coverage
export PYTHONPATH="$PWD/apps/api" OPSASSIST_DATA_DIR="$PWD/data"
coverage run --source=apps/api/app -m pytest apps/api/tests -q
coverage report
python scripts/build_index.py
python scripts/evaluate_retrieval.py
python scripts/evaluate_diagnosis.py test
python scripts/evaluate_alerts.py
npm ci
npm run build:pages
~~~

For a persistent operator staging session, configure OPSASSIST_DATABASE_URL to a disposable PostgreSQL database, migrate with (cd apps/api && alembic upgrade head), and start uvicorn app.main:app --port 8182 with OPSASSIST_AUTO_CREATE_SCHEMA=false. Restrict binding to loopback. Add the precise frontend origin to OPSASSIST_CORS_ORIGINS. Build/start the frontend with NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8182/api/v1 to enable the durable workflow. For an isolated local run, use npx next dev --port 3000 and open /sandbox. With no public API variable, the Vercel preview calls the disposable same-origin server function.

Run python scripts/benchmark_lifecycle.py against the warmed local port 8182. Run python scripts/check_staging_recovery.py with PostgreSQL server and client binaries on PATH as a non-root user for the disposable migration/restart/dump/restore drill. Browser tests are under tests/e2e; the tested widths and earlier browser checks are documented separately. Raw outputs are under docs/release/evidence.

## Rollback and decision

Production deployment dpl_33sMEKeJoE7Fp2cP35pvDHyR83gX is the previously verified public release. Preview deployments do not assign the production alias. Discard an unsuccessful preview. If a future promotion regresses, restore the previous deployment to the production alias, verify the homepage and replay, and check database compatibility before reverting any schema. Rehearse migration rollback only on a disposable clone first.

**Independent diagnosis — PARTIAL.** Evidence-backed diagnosis of five explicit synthetic failure mechanisms with meaningful abstention. Next gate: an independently authored blind challenge with paraphrases, ambiguous logs, multi-service traces and healthy controls.

**Production readiness — PARTIAL for a synthetic training sandbox; persistent public release blocked.** Next gate: one continuous authenticated run against the intended durable host, with the same incident ID surviving retry, verification, event reconnect and audit retrieval.

Résumé: Built an incident-investigation sandbox backed by FastAPI and PostgreSQL; verified 12 concurrent-batch incident lifecycles with zero request failures, including execution retries, and tested database restore and API restart recovery.
