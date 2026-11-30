# OpsAssist engineering review, 29 November 2026

Environment: Linux x86-64, CPython 3.12.14, Node 24.22.3, local SQLite. Source baseline 74b160a. Raw files are in data/evaluation/review. Install the API development extras, then set PYTHONPATH=apps/api from the repository root.

## Results and reproduction

| Check | Reproduction | Result |
|---|---|---|
| Fixture labels and predictions | python scripts/check_fixture_baseline.py | Four of five final-point anomalies detected. No healthy final points. |
| Rolling detector comparison | python scripts/evaluate_streams.py --split test | Sixty held-out streams. See streams-test.json for the confusion matrices. |
| Runbook retrieval | python scripts/build_index.py then python scripts/evaluate_retrieval.py | Five labeled queries. Precision@3 corrected from 0.900 to 0.333. Recall@3 1.000. Same retrieved documents. |
| Incident detail reads | Start uvicorn app.main:app --port 8182 with OPSASSIST_DATA_DIR pointing to data and OPSASSIST_DATABASE_URL pointing to a disposable SQLite database. Run python scripts/benchmark_incident_read.py. | 200 requests after one warm-up, eight concurrent clients, 0 errors. Nearest-rank p50 29.0 ms, p95 42.9 ms, p99 49.3 ms. One local run on one incident. |
| Regression tests | pytest apps/api/tests -q | Baseline 21 passed. Updated 22 passed. |
| Statement coverage | coverage run --source=apps/api/app -m pytest apps/api/tests then coverage report | 82%, 1,547 statements. |
| Static security scan | bandit -r apps/api/app | Zero findings from this scan. |
| Offline Pages export | npm ci then npm run build:pages | Build and type check passed. Removed one 2,466,946-byte decorative PNG. |
| Replay | python scripts/export_replay.py then pytest apps/api/tests/test_public_replay.py | Seven original metric samples and four original log entries match the versioned checkout scenario. |

The stream generator uses 120 training, 40 validation and 60 test streams with disjoint seeds, missing values and five signal shapes. All 220 traces were distinct. This evaluates single-metric windows, not 220 complete service incidents. Both detectors use a trailing window of up to 20 observed values and a fixed three-deviation threshold. Labels score every observed positive time point after warm-up, including prolonged changes. The methods are experimental baselines outside the API. No test-set parameter fitting was performed.

There is no measured before/after API speedup. Production PostgreSQL load, failover, Lighthouse, LLM groundedness and independent root-cause accuracy are unmeasured. The archived latest.json comes from an older evaluation; use review/retrieval.json for corrected retrieval metrics. The browser evaluation tab uses the new raw reports.

## Demonstration

Open the landing page. Play the checkout replay or move its slider. At 09:42 UTC the checkout metric is 318 ms. At the final sample it is 1,240 ms. Expand Service logs to inspect the pool timeout, downstream payment error and successful provider response in timestamp order. Open the guided workflow to explore simulated remediation. Open Evaluation for held-out detector and runbook results.
