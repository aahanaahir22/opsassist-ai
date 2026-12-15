# Diagnosis v2: exploratory evidence review (2026-12-15)

**Decision: hold production promotion.** This branch implements an opt-in engine candidate, not a deployed model. The public ranker, prior candidate, evaluation labels and corpus generator are unchanged. The repository's locked manifest requires a contributor-authored blind comparison before promotion.

## Evidence provenance

- Starting revision: `ca19f9de3836a46e270304f7ce03ae71858c8f34`.
- Baseline-only workflow revision: `13eacc9a59753cac510a366af02a2a933a3e3d83`.
- Paired evaluation revision: `af9506df48a60d68a1825bdaaf204804e6415efa`.
- Baseline [run 49515640725](https://github.com/aahanaahir22/opsassist-ai/actions/runs/49515640725), [artifact 16866352367](https://github.com/aahanaahir22/opsassist-ai/actions/runs/49515640725/artifacts/16866352367), ZIP SHA-256 `9d85220aa031bd7e7481d4382be159d42dfc305ff244d673743cc5a0f12d3e82`.
- Paired [run 49516112263](https://github.com/aahanaahir22/opsassist-ai/actions/runs/49516112263), [artifact 16864949640](https://github.com/aahanaahir22/opsassist-ai/actions/runs/49516112263/artifacts/16864949640), ZIP SHA-256 `d304cd22f90652494972729baa88b2592ac1333449eaf227a41c16e4d0a9e36d`.
- Both targeted jobs completed successfully using CPython 3.12.16. Artifacts contain raw per-case predictions, evidence and labels, file hashes and, for paired run, test output. GitHub Actions artifacts have retention limits; rerun from the pinned revision to recreate JSON. Summary JSON below was extracted from the successful paired job log, not estimated.

## Failure analysis

The public reference misses 24/30 answerable grouped test cases: 18 have no matching rule and six have nonpositive scores after healthy observations. The earlier experimental candidate already corrects 18 misses via expanded patterns and liveness handling; six misses remain, belonging to three groups (pool occupancy and blocked leases, resource-limited memory allocation, and origin traffic growth accompanying uncached keys). The corpus and prior per-case results were inspected before implementation, so the new candidate's comparison is explicitly post-hoc and not blind.

The original challenge reproduces 5/8 correct answerable cases and 5/10 abstentions, with zero incorrect answers. Its top-three hits are 6 rather than the archived 7, reflecting a different public-engine hash and historical evidence exclusion. The ambiguous mixed historical/current message in test-6 has a historical-memory label, and current TLS text; do not change that label or force a diagnosis. Test-7 is a certificate paraphrase without explicit certificate terminology; test-10 has competing signals. V2 does not resolve these.

## Implementation decision

`apps/api/app/services/diagnosis_v2.py` retains the earlier experimental pattern/scoring policy as a candidate starting point, with independent unchanged baseline and prior candidate code for comparison. Conjunctive matching adds bounded, co-occurring resource and failure indicators. The public engine continues to build evidence and enforce event cutoffs, source freshness and deduplication. The new match clause is limited to 256 characters and rejects explicit nonasserted wording. A successful liveness probe is not a fault-specific contradiction (the prior experimental policy); non-liveness healthy signals still subtract points. Each matched log contributes once per candidate; ties and nonpositive scores abstain. No label or case-ID lookup enters the engine.

This is a deliberate lexical rather than trained-model improvement. It does not lower the decision threshold or add hidden ground truth, and it keeps v2 opt-in. The previous expanded candidate has no independent promotion evidence, so it would be misleading to switch the live engine to this descendant solely on these numbers.

## Results

Accuracy on answerable = correct diagnoses / answerable cases. Decision accuracy includes correct abstentions. False diagnosis = any non-null prediction differing from the expected label, including in healthy or indeterminate cases.

| Grouped test (39 cases; 30 answerable) | Reference | Prior candidate | V2 |
|---|---:|---:|---:|
| Correct diagnoses | 6 | 24 | 30 |
| Answerable accuracy | 20% | 80% | 100% |
| Decision accuracy | 38.46% | 84.62% | 100% |
| Abstentions | 33 | 15 | 9 |
| Abstention rate | 84.62% | 38.46% | 23.08% |
| False diagnoses | 0 | 0 | 0 |
| Appropriate abstentions | 9 | 9 | 9 |

V2 versus prior candidate lift is 20 percentage points; the 2,000-draw grouped resampling interval is [0, 40] pp on the inspected test corpus, not population uncertainty. No improvement on validation (28/30) or the original compact challenge test (5/8). Development is already saturated for both candidates (45/45). All six focused unittest methods passed, including three varied positive examples and seven negative controls. No claim is made that full repository CI was run to completion by the targeted job.

## Reproduction

From the pinned paired revision, Python 3.12+; no API key, model download or database required:

```sh
git checkout af9506df48a60d68a1825bdaaf204804e6415efa
mkdir -p diagnosis-evidence
for split in development validation test; do
  python scripts/evaluate_diagnosis.py "$split" > "diagnosis-evidence/challenge-$split.json"
  python scripts/evaluate_portfolio.py "$split" > "diagnosis-evidence/portfolio-$split.json"
  python scripts/evaluate_diagnosis_v2.py "$split" > "diagnosis-evidence/paired-$split.json"
done
PYTHONPATH=apps/api python -m unittest discover -s apps/api/tests -p test_diagnosis_v2.py -v
```

The paired evaluator validates the existing portfolio manifest; SHA-256 values for the original challenge and label file match the initial baseline run. See the [pinned source diff](https://github.com/aahanaahir22/opsassist-ai/compare/ca19f9de3836a46e270304f7ce03ae71858c8f34...af9506df48a60d68a1825bdaaf204804e6415efa).

## Limitations and trade-offs

- Test vocabulary was visible, so perfect performance on this authored test is evidence of repaired failure cases, not a generalization estimate. The grouping interval includes zero incremental lift.
- Only three healthy and six other indeterminate test cases; zero observed false diagnoses does not establish a zero false-positive rate.
- Conjunctions can miss long, reordered, multilingual or distributed messages, and can mistake co-occurrence or nonlocal negation for causality. The guard is not full natural-language understanding. Previously matched patterns are not changed by the new negation guard.
- Evidence is service-scoped, not instance-, request- or dependency-aware. Ties remain conservative and normal traffic may still offset a real failure. Freshness without source metadata is limited.
- No real incidents, pretrained model, production latency, remediation safety or deployed performance were evaluated in this experiment. Runtime overhead of additional regex searches is unmeasured.
- Keep the public engine unchanged until an independently held-out, source-scoped dataset is created; freeze labels, criteria, model and code before evaluation, compare all three methods and review incorrect citations. Use the existing locked promotion gate (at least 10 pp answerable lift vs public baseline and no added healthy false diagnoses), and assess performance against prior experimental candidate too.

## Machine-readable summary from paired CI log

```json
{
  "development": {
    "challenge": {
      "candidate": {
        "abstention_rate": 0,
        "abstentions": 0,
        "answerable": 2,
        "answerable_accuracy": 1,
        "answered": 2,
        "appropriate_abstentions": 0,
        "cases": 2,
        "correct_decisions": 2,
        "correct_diagnoses": 2,
        "decision_accuracy": 1,
        "false_diagnoses": 0
      },
      "reference": {
        "abstention_rate": 0,
        "abstentions": 0,
        "answerable": 2,
        "answerable_accuracy": 1,
        "answered": 2,
        "appropriate_abstentions": 0,
        "cases": 2,
        "correct_decisions": 2,
        "correct_diagnoses": 2,
        "decision_accuracy": 1,
        "false_diagnoses": 0
      },
      "v2": {
        "abstention_rate": 0,
        "abstentions": 0,
        "answerable": 2,
        "answerable_accuracy": 1,
        "answered": 2,
        "appropriate_abstentions": 0,
        "cases": 2,
        "correct_decisions": 2,
        "correct_diagnoses": 2,
        "decision_accuracy": 1,
        "false_diagnoses": 0
      }
    },
    "file_sha256": {
      "challenge": "20bcd5fe6070cecd1385d5bb089c84e32f4b883596f9e2b150492fc935404a17",
      "challenge_labels": "9871181bb5f69d6521205520ea2560cd4f99a20b4f08d04da2e467a2d98006f1",
      "engine": "243a123b3c049c62c62550e19afbb6b719eee7235b3ee77396c756aa9e39910c",
      "portfolio_corpus": "4de396114b3e0f16956156f3dd0d89e5933dac75b04989289e9d6ffc4be9e85b",
      "portfolio_manifest": "380541c9fbf55ba682a28c57fadc45fff52b7c2900616c20ba5899151daf3dd7",
      "prior_candidate": "4aaca2c00a3a976b6a6a37270d27c5889ba00e1fdf8df9e52d9427d956ff9fef",
      "v2": "6acc727f15d79976cfb2cf33b577f679642aeaca890b120c0633d9fbeea395f5"
    },
    "portfolio": {
      "candidate": {
        "abstention_rate": 0.16666666666666666,
        "abstentions": 9,
        "answerable": 45,
        "answerable_accuracy": 1,
        "answered": 45,
        "appropriate_abstentions": 9,
        "cases": 54,
        "correct_decisions": 54,
        "correct_diagnoses": 45,
        "decision_accuracy": 1,
        "false_diagnoses": 0
      },
      "reference": {
        "abstention_rate": 0.7037037037037037,
        "abstentions": 38,
        "answerable": 45,
        "answerable_accuracy": 0.35555555555555557,
        "answered": 16,
        "appropriate_abstentions": 9,
        "cases": 54,
        "correct_decisions": 25,
        "correct_diagnoses": 16,
        "decision_accuracy": 0.46296296296296297,
        "false_diagnoses": 0
      },
      "v2": {
        "abstention_rate": 0.16666666666666666,
        "abstentions": 9,
        "answerable": 45,
        "answerable_accuracy": 1,
        "answered": 45,
        "appropriate_abstentions": 9,
        "cases": 54,
        "correct_decisions": 54,
        "correct_diagnoses": 45,
        "decision_accuracy": 1,
        "false_diagnoses": 0
      }
    },
    "v2_vs_prior_grouped_lift_95_interval_pp": [
      0,
      0
    ]
  },
  "test": {
    "challenge": {
      "candidate": {
        "abstention_rate": 0.5,
        "abstentions": 5,
        "answerable": 8,
        "answerable_accuracy": 0.625,
        "answered": 5,
        "appropriate_abstentions": 2,
        "cases": 10,
        "correct_decisions": 7,
        "correct_diagnoses": 5,
        "decision_accuracy": 0.7,
        "false_diagnoses": 0
      },
      "reference": {
        "abstention_rate": 0.5,
        "abstentions": 5,
        "answerable": 8,
        "answerable_accuracy": 0.625,
        "answered": 5,
        "appropriate_abstentions": 2,
        "cases": 10,
        "correct_decisions": 7,
        "correct_diagnoses": 5,
        "decision_accuracy": 0.7,
        "false_diagnoses": 0
      },
      "v2": {
        "abstention_rate": 0.5,
        "abstentions": 5,
        "answerable": 8,
        "answerable_accuracy": 0.625,
        "answered": 5,
        "appropriate_abstentions": 2,
        "cases": 10,
        "correct_decisions": 7,
        "correct_diagnoses": 5,
        "decision_accuracy": 0.7,
        "false_diagnoses": 0
      }
    },
    "file_sha256": {
      "challenge": "20bcd5fe6070cecd1385d5bb089c84e32f4b883596f9e2b150492fc935404a17",
      "challenge_labels": "9871181bb5f69d6521205520ea2560cd4f99a20b4f08d04da2e467a2d98006f1",
      "engine": "243a123b3c049c62c62550e19afbb6b719eee7235b3ee77396c756aa9e39910c",
      "portfolio_corpus": "4de396114b3e0f16956156f3dd0d89e5933dac75b04989289e9d6ffc4be9e85b",
      "portfolio_manifest": "380541c9fbf55ba682a28c57fadc45fff52b7c2900616c20ba5899151daf3dd7",
      "prior_candidate": "4aaca2c00a3a976b6a6a37270d27c5889ba00e1fdf8df9e52d9427d956ff9fef",
      "v2": "6acc727f15d79976cfb2cf33b577f679642aeaca890b120c0633d9fbeea395f5"
    },
    "portfolio": {
      "candidate": {
        "abstention_rate": 0.38461538461538464,
        "abstentions": 15,
        "answerable": 30,
        "answerable_accuracy": 0.8,
        "answered": 24,
        "appropriate_abstentions": 9,
        "cases": 39,
        "correct_decisions": 33,
        "correct_diagnoses": 24,
        "decision_accuracy": 0.8461538461538461,
        "false_diagnoses": 0
      },
      "reference": {
        "abstention_rate": 0.8461538461538461,
        "abstentions": 33,
        "answerable": 30,
        "answerable_accuracy": 0.2,
        "answered": 6,
        "appropriate_abstentions": 9,
        "cases": 39,
        "correct_decisions": 15,
        "correct_diagnoses": 6,
        "decision_accuracy": 0.38461538461538464,
        "false_diagnoses": 0
      },
      "v2": {
        "abstention_rate": 0.23076923076923078,
        "abstentions": 9,
        "answerable": 30,
        "answerable_accuracy": 1,
        "answered": 30,
        "appropriate_abstentions": 9,
        "cases": 39,
        "correct_decisions": 39,
        "correct_diagnoses": 30,
        "decision_accuracy": 1,
        "false_diagnoses": 0
      }
    },
    "v2_vs_prior_grouped_lift_95_interval_pp": [
      0,
      40
    ]
  },
  "validation": {
    "challenge": {
      "candidate": {
        "abstention_rate": 0.3333333333333333,
        "abstentions": 1,
        "answerable": 2,
        "answerable_accuracy": 1,
        "answered": 2,
        "appropriate_abstentions": 1,
        "cases": 3,
        "correct_decisions": 3,
        "correct_diagnoses": 2,
        "decision_accuracy": 1,
        "false_diagnoses": 0
      },
      "reference": {
        "abstention_rate": 0.3333333333333333,
        "abstentions": 1,
        "answerable": 2,
        "answerable_accuracy": 1,
        "answered": 2,
        "appropriate_abstentions": 1,
        "cases": 3,
        "correct_decisions": 3,
        "correct_diagnoses": 2,
        "decision_accuracy": 1,
        "false_diagnoses": 0
      },
      "v2": {
        "abstention_rate": 0.3333333333333333,
        "abstentions": 1,
        "answerable": 2,
        "answerable_accuracy": 1,
        "answered": 2,
        "appropriate_abstentions": 1,
        "cases": 3,
        "correct_decisions": 3,
        "correct_diagnoses": 2,
        "decision_accuracy": 1,
        "false_diagnoses": 0
      }
    },
    "file_sha256": {
      "challenge": "20bcd5fe6070cecd1385d5bb089c84e32f4b883596f9e2b150492fc935404a17",
      "challenge_labels": "9871181bb5f69d6521205520ea2560cd4f99a20b4f08d04da2e467a2d98006f1",
      "engine": "243a123b3c049c62c62550e19afbb6b719eee7235b3ee77396c756aa9e39910c",
      "portfolio_corpus": "4de396114b3e0f16956156f3dd0d89e5933dac75b04989289e9d6ffc4be9e85b",
      "portfolio_manifest": "380541c9fbf55ba682a28c57fadc45fff52b7c2900616c20ba5899151daf3dd7",
      "prior_candidate": "4aaca2c00a3a976b6a6a37270d27c5889ba00e1fdf8df9e52d9427d956ff9fef",
      "v2": "6acc727f15d79976cfb2cf33b577f679642aeaca890b120c0633d9fbeea395f5"
    },
    "portfolio": {
      "candidate": {
        "abstention_rate": 0.28205128205128205,
        "abstentions": 11,
        "answerable": 30,
        "answerable_accuracy": 0.9333333333333333,
        "answered": 28,
        "appropriate_abstentions": 9,
        "cases": 39,
        "correct_decisions": 37,
        "correct_diagnoses": 28,
        "decision_accuracy": 0.9487179487179487,
        "false_diagnoses": 0
      },
      "reference": {
        "abstention_rate": 0.9487179487179487,
        "abstentions": 37,
        "answerable": 30,
        "answerable_accuracy": 0.06666666666666667,
        "answered": 2,
        "appropriate_abstentions": 9,
        "cases": 39,
        "correct_decisions": 11,
        "correct_diagnoses": 2,
        "decision_accuracy": 0.28205128205128205,
        "false_diagnoses": 0
      },
      "v2": {
        "abstention_rate": 0.28205128205128205,
        "abstentions": 11,
        "answerable": 30,
        "answerable_accuracy": 0.9333333333333333,
        "answered": 28,
        "appropriate_abstentions": 9,
        "cases": 39,
        "correct_decisions": 37,
        "correct_diagnoses": 28,
        "decision_accuracy": 0.9487179487179487,
        "false_diagnoses": 0
      }
    },
    "v2_vs_prior_grouped_lift_95_interval_pp": [
      0,
      0
    ]
  }
}
```
