"""Compare the release ranker and an evaluation-only candidate on grouped synthetic cases."""
import argparse
from collections import Counter, defaultdict
import json
import random
import time

from _bootstrap import ROOT
from app.services.diagnosis import diagnose, instant
from portfolio_corpus import MANIFEST, SPLITS, corpus, digest, manifest
from portfolio_ranker import candidate

RANKERS = {"reference": diagnose, "candidate": candidate}
ALL = (*SPLITS, "all")


def prediction_record(name, ranker, case):
    start = time.perf_counter_ns()
    report = ranker(case["id"], case["logs"], case["cutoff"])
    latency_ms = (time.perf_counter_ns() - start) / 1_000_000
    winner = None if report["uncertain"] else report["candidates"][0]
    evidence = {row["id"]: row for row in report["evidence"]}
    citations = [evidence.get(cid) for cid in winner["support"]] if winner else []
    good_boundary = all(
        row is not None and instant(row["time"]) <= instant(case["cutoff"])
        and "excluded_from_scoring" not in row and row["service"] == winner["service"]
        for row in citations
    )
    if not good_boundary or (winner and not citations):
        raise ValueError(f"Broken support boundary in {name}/{case['id']}")
    return {
        "ranker": name, "incident_id": case["id"], "input_sha256": digest(case),
        "prediction": [winner["service"], winner["mechanism"]] if winner else None,
        "decision": report["decision"], "evidence": report["evidence"],
        "support": [row["id"] for row in citations], "latency_ms": latency_ms,
    }


def adjudicate(prediction, label):
    expected, actual = label["expected"], prediction["prediction"]
    citation_messages = {row["message"] for row in prediction["evidence"]
                         if row["id"] in prediction["support"]}
    return {
        **prediction, "expected": expected, "family": label["family"],
        "context": label["context"], "rationale": label["rationale"],
        "expected_evidence": label["evidence"], "correct": expected == actual,
        "citation_correct": (set(label["evidence"]) <= citation_messages
                             if actual and expected and actual == expected else None),
    }


def summary(rows):
    known = [row for row in rows if row["expected"]]
    answered = [row for row in rows if row["prediction"]]
    healthy = [row for row in rows if row["family"] == "healthy"]
    return {
        "cases": len(rows), "answerable": len(known), "answered": len(answered),
        "top1_hits": sum(row["correct"] for row in known),
        "correct_among_answered": sum(row["correct"] for row in answered),
        "appropriate_abstentions": sum(not row["expected"] and row["correct"] for row in rows),
        "wrong_services": sum(row["prediction"][0] != row["expected"][0]
                              for row in answered if row["expected"]),
        "wrong_mechanisms": sum(row["prediction"][1] != row["expected"][1]
                                for row in answered if row["expected"]),
        "healthy": len(healthy),
        "healthy_false_diagnoses": sum(bool(row["prediction"]) for row in healthy),
        "correct_citations": sum(row["citation_correct"] is True for row in rows),
        "citation_opportunities": sum(row["citation_correct"] is not None for row in rows),
        "decisions": dict(Counter(row["decision"] for row in rows)),
    }


def grouped_lift(rows, prior):
    grouped = defaultdict(list)
    for row in rows:
        if row["expected"]:
            grouped[row["group"]].append(int(row["correct"]) - int(prior[row["incident_id"]]))
    groups = list(grouped.values())
    if len(groups) < 2:
        return None
    rng = random.Random(847)
    draws = []
    for _ in range(2000):
        observations = [delta for group in rng.choices(groups, k=len(groups)) for delta in group]
        draws.append(100 * sum(observations) / len(observations))
    draws.sort()
    return [round(draws[50], 2), round(draws[1949], 2)]


def evaluate(split, include_timings=False):
    inputs, labels = corpus()
    lock = manifest(inputs, labels)
    if lock != json.loads(MANIFEST.read_text()):
        raise ValueError("Corpus differs from the checked-in manifest")
    runs = {}
    for name, ranker in RANKERS.items():
        assessments = []
        for case in inputs:
            if split != "all" and case["split"] != split:
                continue
            prediction = prediction_record(name, ranker, case)
            if not include_timings:
                del prediction["latency_ms"]
            assessments.append(dict(adjudicate(prediction, labels[case["id"]]),
                                    group=case["group"], split=case["split"], cutoff=case["cutoff"]))
        runs[name] = {
            "metrics": summary(assessments),
            "families": {family: summary([row for row in assessments if row["family"] == family])
                         for family in sorted({row["family"] for row in assessments})},
            "cases": assessments,
        }
    prior = {row["incident_id"]: row["correct"] for row in runs["reference"]["cases"]}
    return {
        "split": split, "manifest": lock, "runs": runs,
        "paired_top1_lift_95_interval_pp": grouped_lift(runs["candidate"]["cases"], prior),
        "ranker_sha256": {
            name: digest((ROOT / path).read_text()) for name, path in
            (("reference", "apps/api/app/services/diagnosis.py"), ("candidate", "scripts/portfolio_ranker.py"))
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=ALL)
    parser.add_argument("--timings", action="store_true")
    args = parser.parse_args()
    print(json.dumps(evaluate(args.split, args.timings), indent=2))
