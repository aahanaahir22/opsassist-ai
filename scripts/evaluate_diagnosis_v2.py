"""Paired evaluation of the unchanged public rules, prior candidate and opt-in v2."""
import argparse
from hashlib import sha256
import json

from _bootstrap import ROOT
from app.services.diagnosis import diagnose
from app.services.diagnosis_v2 import diagnose_v2
from evaluate_portfolio import adjudicate, evaluate, grouped_lift, prediction_record, summary
from portfolio_corpus import corpus
from portfolio_ranker import candidate

RANKERS = {"reference": diagnose, "candidate": candidate, "v2": diagnose_v2}
FILES = {
    "engine": "apps/api/app/services/diagnosis.py",
    "prior_candidate": "scripts/portfolio_ranker.py",
    "v2": "apps/api/app/services/diagnosis_v2.py",
    "challenge": "data/evaluation/incident-challenge.json",
    "challenge_labels": "data/evaluation/incident-labels.json",
    "portfolio_corpus": "scripts/portfolio_corpus.py",
    "portfolio_manifest": "data/evaluation/portfolio-manifest.json",
}


def decisions(rows, prediction_key="prediction"):
    n = len(rows)
    answered = [row for row in rows if row[prediction_key] is not None]
    correct = sum(row[prediction_key] == row["expected"] for row in rows)
    known = [row for row in rows if row["expected"] is not None]
    hits = sum(row[prediction_key] == row["expected"] for row in known)
    wrong = sum(row[prediction_key] != row["expected"] for row in answered)
    return {
        "cases": n, "answerable": len(known), "correct_diagnoses": hits,
        "correct_decisions": correct, "answered": len(answered),
        "abstentions": n - len(answered), "false_diagnoses": wrong,
        "appropriate_abstentions": sum(
            row[prediction_key] is None and row["expected"] is None for row in rows
        ),
        "answerable_accuracy": hits / len(known) if known else None,
        "decision_accuracy": correct / n if n else None,
        "abstention_rate": (n - len(answered)) / n if n else None,
    }


def compare(split):
    report = evaluate(split)
    inputs, labels = corpus()
    cases = []
    for case in inputs:
        if case["split"] != split:
            continue
        row = adjudicate(prediction_record("v2", diagnose_v2, case), labels[case["id"]])
        del row["latency_ms"]
        cases.append(dict(row, group=case["group"], split=split, cutoff=case["cutoff"]))
    report["runs"]["v2"] = {"metrics": summary(cases), "cases": cases}
    for run in report["runs"].values():
        run["comparison"] = decisions(run["cases"])
    report["v2_vs_prior_grouped_lift_95_interval_pp"] = grouped_lift(
        cases, {r["incident_id"]: r["correct"] for r in report["runs"]["candidate"]["cases"]}
    )
    challenge = json.loads((ROOT / FILES["challenge"]).read_text())
    truth = json.loads((ROOT / FILES["challenge_labels"]).read_text())
    report["challenge"] = {}
    for name, ranker in RANKERS.items():
        rows = []
        for case in challenge:
            if case["split"] != split:
                continue
            result = prediction_record(name, ranker, case)
            del result["latency_ms"]
            rows.append(dict(result, expected=truth[case["id"]]))
        report["challenge"][name] = {"comparison": decisions(rows), "cases": rows}
    report["file_sha256"] = {
        name: sha256((ROOT / path).read_bytes()).hexdigest() for name, path in FILES.items()
    }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=["development", "validation", "test"])
    print(json.dumps(compare(parser.parse_args().split), indent=2))
