# Public incident diagnosis evaluation

The production rules correctly ranked **1 of 20** answerable cases first. The evaluation candidate correctly ranked **2 of 20** first. The two rankers each abstained on **9 of 10** insufficient-evidence cases. This is an offline study of the diagnosis rankers on reconstructed observations from real incidents.

## Design

- **Development:** Five distinct incidents for checking the input format and scoring. Three have answerable observations outside the current taxonomy; two have insufficient evidence. The rankers and their abstention rules stayed fixed.
- **Held-out test:** Thirty other incidents across ten organizations. Twenty have an answerable reconstruction, with four inside the application's five-mechanism taxonomy. Ten contain only limited observations and have abstention as the expected decision.
- **Evidence:** Reports supply the original incident context. Each case uses short, authored paraphrases of evidence that responders could have examined before resolution. Times in the input are normalized sequence markers. The original incident date and report URL are in the source manifest. The reconstructions can include observations that the report describes retrospectively; the sequence does not establish their original timestamps.
- **Ranking:** The production diagnosis rules and the existing evaluation-only candidate see the same input and use the same mechanism taxonomy. The existing decision rules govern abstention. The runner finalizes both sets of predictions before opening the answer key or source manifest. A hit requires both the component and the mechanism to match. The scored mechanism can be the immediate failure mode, as documented in the answer key. An abstention contributes zero hits to top-1 and top-3.
- **Limitations:** One author selected the incidents, reconstructed the observations, and labeled them after reading the public reports. Some reports cover more than one distinct incident. The fixtures supply component names, so the task evaluates ranking from component-attributed evidence. Coverage and paraphrase choices can materially change these small-sample results. The development split checks the pipeline; the existing synthetic evaluation exercises positive in-taxonomy development cases.

## Held-out results

| Metric | Production rules | Evaluation candidate |
| --- | ---: | ---: |
| Top-1 on answerable cases | 1/20 | 2/20 |
| Top-3 on answerable cases | 1/20 | 2/20 |
| Top-1 on taxonomy-supported cases | 1/4 | 2/4 |
| Abstentions on answerable cases | 19/20 | 18/20 |
| Abstentions on insufficient-evidence cases | 9/10 | 9/10 |
| Diagnoses on insufficient-evidence cases | 1/10 | 1/10 |
| Overall abstention | 28/30 (93.3%) | 27/30 (90.0%) |

The additional candidate hit was the Slack cache incident. Every returned ranking had one entry on this set, so top-3 equaled top-1. Sixteen answerable cases had mechanisms outside the current taxonomy, and both rankers abstained on all sixteen.

## Examples

| Case | Observed behavior | What the evidence showed |
| --- | --- | --- |
| `public-07` · GitHub Git operations | Both abstained where the expected failure mode was an expired internal certificate. | The pre-resolution fixture describes an internal certificate past its validity window. The frozen patterns missed that wording. |
| `public-09` · Slack cache incident | The candidate ranked cache-miss amplification first; the production rules abstained. | The fixture describes rising misses and datastore reads. The answer key scores the immediate cache-miss mechanism and records the deeper Consul rollout trigger. |
| `public-35` · OpenAI API quota errors | Both ranked provider throttling on an insufficient-evidence case. | The partial fixture records HTTP 429 and a quota message. The public write-up traced the incident to an account migration that changed billing configuration. |
| `public-31` · GitHub migration tools | Both appropriately abstained. | The early view records generic migration failures. It omits the dependency evidence needed to localize the failure. |

## Reproduce

From the repository root, run both splits with Python 3.12.

```bash
python scripts/evaluate_public_incidents.py development
python scripts/evaluate_public_incidents.py test
```

- [Observations](../data/evaluation/public-incidents/inputs.json)
- [Source manifest](../data/evaluation/public-incidents/sources.json)
- [Answer key and evidence rationale](../data/evaluation/public-incidents/labels.json)
- [Development results](../data/evaluation/public-incidents/results-development.json)
- [Held-out predictions and metrics](../data/evaluation/public-incidents/results-test.json)
