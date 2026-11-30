# OpsAssist AI baseline review

Reviewed revision 74b160a4ee4c7e5d27cd4f03ca718c4ba1324321. This is a partial source and fixture audit. Full application, deployment and security verification are pending.

| Priority | Finding | Required verification or repair |
|---|---|---|
| High | scripts/evaluate_all.py builds the expected hypothesis from ground_truth and compares it with a deliberately weakened alternative. Top-3 includes both candidates. | Generate candidates from observable inputs only. Score frozen predictions against labels in a separate step. Include ambiguous and multi-service failures. |
| High | Citation coverage measures overlap between two fixture evidence lists. No generated answer participates. | Score claims against retrieved source passages and independently labeled supporting evidence. |
| High | The evaluator scores only the final observation of the first metric in each scenario. All five final labels are positive. | Evaluate healthy controls and incident windows. Report denominators and detection delay. |
| Medium | The z-score implementation assigns zero when historical variance is zero, including when the latest value changes. | Define a per-metric tolerance and verify flat, noisy and step-change inputs before changing detector behavior. |
| Medium | app/page.tsx presents the phase-driven graph as live and shows a fixed checkout p95 value. | Replace the orbit scene with a selectable incident replay driven by timestamped scenario observations. Label units and source, offer pause/step and reduced motion, and distinguish observed values from inferred causes. |
| Medium | The evaluation timer includes fixture loading, policy and scoring work. | Instrument each production call path and report latency distributions under a documented load. |

## Reproduced baseline

Run `python scripts/check_fixture_baseline.py` from the checkout. This independent arithmetic check compares expected labels and last-point z-score decisions with the stored report. Five synthetic scenarios contain 32 observations. Four final-point anomalies were detected. Inventory memory leak was missed. Recall is 4/5. False-positive rate is undefined because there are zero negative final points. This check does not execute the backend.

Two existing client source checks passed with `node --test tests/opsassist-api-client.test.mjs`. Python syntax compilation passed with `python -m compileall -q apps/api scripts`. The baseline FastAPI suite passed 21 tests. After the replay change, 22 tests passed with 82% statement coverage across apps/api/app. The Pages release build passed. Bandit reported zero findings scanning apps/api/app. Production reliability, live authorization configuration, external model behavior and dependency security remain unverified.

The application investigation path itself (apps/api/app/services/workflow.py) also reads ground-truth ranking components and evidence. Treat the guided diagnosis as a scripted synthetic workflow. Its accuracy on independently diagnosed incidents is unmeasured.
