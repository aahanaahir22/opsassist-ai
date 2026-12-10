# Portfolio release evidence

**Staged for review.** The public ranker remains deterministic. The experimental ranker stays in the evaluator while independent diagnosis validation is pending.

## Baseline and paired experiment

The upgrade started at e79bd15. Baseline [CI](https://github.com/aahanaahir22/opsassist-ai/actions/runs/47634799688) and [Pages](https://github.com/aahanaahir22/opsassist-ai/actions/runs/47634799752) passed on that revision. The prior public homepage, analysis page, sandbox and fresh Python endpoint responded during baseline verification. The exact production deployment revision was unavailable in the public response. Replaying the baseline reproduced 36/48 correct fault diagnoses versus 24/48 on the original HTTP drill, and 5/8 correct first choices on answerable cases from the original 10-case challenge.

The new corpus contains 132 scenarios in 54 groups. Its development, validation, and test splits have 54, 39, and 39 scenarios. Twenty-seven are healthy, opaque, or ambiguous. The same causal message within a topology group stays in one split. The cases and the candidate share project authorship. Treat the result as a sensitivity experiment and the interval as resampling uncertainty within this corpus.

| Test metric | Current rules | Experimental rules |
| --- | ---: | ---: |
| Correct first choice on answerable cases | 6/30 | 24/30 |
| Answer coverage | 6/39 | 24/39 |
| Correct among answers | 6/6 | 24/24 |
| Correct abstention on indeterminate or healthy cases | 9/9 | 9/9 |
| False diagnoses on healthy cases | 0/3 | 0/3 |
| Correct support citation on correctly diagnosed cases | 6/6 | 24/24 |

The lift was 60 points, with a grouped-bootstrap 95% interval of 40 to 76.67 points using 2,000 draws. Only three healthy test cases inform the false-diagnosis result. The experimental rules still abstained on six answerable cases, including descriptions of borrowed leases and uncached keys that the patterns do not recognize. A liveness probe can coexist with a pool failure. Ignoring that probe for fault scoring and adding synonyms improved coverage in this corpus. Review the raw outcomes before adopting a narrower, independently tested counter-evidence policy. A learned candidate needs a larger set of independent labeled groups, so this release leaves the statistical-model gate open.

Reproduce from the repo root with Python 3.12 or later:

```sh
python scripts/evaluate_diagnosis.py test
python scripts/benchmark_service_drills.py --logs-dir /tmp/opsassist-drill-logs
python scripts/evaluate_portfolio.py validation
python scripts/evaluate_portfolio.py test
```

See [locked manifest](../../data/evaluation/portfolio-manifest.json) and [public per-case results](../../public/engineering/portfolio-test.json). Input and label hashes are based on canonical UTF-8 JSON. The evaluator supplies observations only to the rankers and applies labels afterward. Candidate source is in [portfolio_ranker.py](../../scripts/portfolio_ranker.py).

### Independent benchmark handoff

Give a contributor the five mechanism descriptions and the input shape, with the current rule vocabulary and predictions withheld. Ask them to author or label complete timestamped incident windows and separate truth records. Each truth record needs a group, expected service and mechanism or an abstention reason, the supporting observation where identifiable, and a rationale. Ask for healthy, ambiguous, paraphrased, and unfamiliar failures. Preserve contributor and adjudicator provenance. Record label access and freeze digests and thresholds before running either ranker. Use a new sealed set for later promotion attempts once results are revealed.

## Data pipeline

```sh
pip install -e 'apps/api[dev]'
OPSASSIST_PORTFOLIO_DB=sqlite:////tmp/opsassist-analytics.db \
  python scripts/publish_portfolio.py --out /tmp/opsassist-metrics
# Use a disposable postgresql+psycopg URL in OPSASSIST_PORTFOLIO_DB for PostgreSQL.
# Use --timings and a fresh database to capture local ranking-call percentiles.
```

The command loads the sanitized synthetic inputs and separate evaluation labels into an isolated analytics schema. The existing bounded JSONL importer remains the operator path for one trusted export. The new publication command accepts the bundled synthetic corpus. The analytics database stores service and timing facts, evaluation records and provenance with no raw log message column. The public JSON sample includes only the project's synthetic messages.

| Table | Grain |
| --- | --- |
| portfolio_batches | One schema, corpus, and ranker-hash combination, plus timing mode |
| portfolio_incidents | One row per batch and incident |
| portfolio_observations | One row per observed input, including exclusions |
| portfolio_predictions | One row per incident and ranker |

The batch key changes on a new manifest, ranker revision, schema version, or timing mode. Identical reruns reuse the committed batch. The insert, facts, and aggregate read run in one transaction. A failed insert rolls back the batch and can be retried. Changing source data deliberately requires a new manifest. Backfill new versions as new batches and query a specific batch ID. Only advance schema with a new compatible schema version or a fresh disposable analytics database. Within each case, observations are ordered by arrival, with supplied order preserved for exact timestamp ties. The first in-boundary source ID per service wins. IDs are scoped within incident. Source times are distinct from observation times. The runtime discards source times later than arrival and displays events older than five minutes as excluded context. Measurements are local ranking-call latency when requested, with nearest-rank p50 and p95 and their sample counts. Zero denominators display as “No eligible cases.”

SQL entry points: [metrics and freshness](../../data/evaluation/sql/portfolio_metrics.sql), [incident volume](../../data/evaluation/sql/portfolio_volume.sql), [ranking latency](../../data/evaluation/sql/portfolio_latency.sql). The dashboard defaults to the test split and separately filters incident family, ranker and source freshness. A test regenerates the published CSV and JSON and checks the aggregates against the per-case evaluator.

## Durable synthetic workflow

New simulations carry a SHA-256 revision of the diagnostic evidence. The server signs the simulation content and revision, scoped to its incident and tenant. A changed evidence revision requires a new simulation. An altered signed simulation fails verification. Existing signed approvals remain compatible with simulations that predate evidence binding. Read-only idempotent retries return the already committed result. The application continues to enforce reviewer roles and expiration.

Run `python scripts/check_staging_recovery.py` with PostgreSQL server and client binaries on PATH as a non-root user. The [PostgreSQL 17.12 receipt](evidence/portfolio-recovery.json) records concurrent same-key retries, mismatched simulated action rejection, process interruption before commit, after-commit retry following restart, WebSocket reconnect, migration cycle, dump/restore, and analytics deduplication. This used disposable loopback PostgreSQL with synthetic data and local test identities. Hosted authentication and the hosted persistent profile require separate staging verification. Existing verification tests cover missing, stale, and unhealthy observation windows.

## Promotion gates

| Area | Result | Evidence |
| --- | --- | --- |
| Diagnosis | Partial | Grouped comparison, inputs, labels and citations are reproducible. Independently authored blind evidence remains open. |
| Data | Pass locally | Published SQL totals match evaluator rows and identical PostgreSQL reruns. |
| Backend | Pass locally | New signed-approval test and PostgreSQL recovery receipt. Hosted Auth0 proof remains open. |
| Product | Pass locally | Browser suite checks fresh and fallback modes, supporting log anchors, abstention, benchmark keyboard filters and CSV download at 375 px. The public release still serves its previous revision. |
| Reproducibility | Pass locally | Committed manifest, raw test output, SQL exports, scripts and recovery receipt. Check branch Actions before release. |

Portfolio readiness is supported by the checks above. Candidate promotion requires the independent evaluation gate. Hosted production promotion additionally requires a staged smoke test and rollback readiness.

## Résumé wording

- Backend/platform — Bound simulated remediation approvals to the evidence revision and action, then verified crash rollback, concurrent idempotency, and database restore on disposable PostgreSQL.
- Analytics/data engineering — Built a rerunnable SQL pipeline and dashboard spanning 132 synthetic incidents and 414 observations, with separate counts for duplicate, stale, and after-cutoff events.
- Applied data science — Compared two explainable diagnosis methods on 54 grouped synthetic scenario variants, measuring correct diagnoses, abstentions, false diagnoses, evidence citations, and uncertainty.
