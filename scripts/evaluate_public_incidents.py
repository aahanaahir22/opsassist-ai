"""Score frozen diagnostic rankers on reconstructed public incident observations."""

import argparse
from hashlib import sha256
import json

from _bootstrap import ROOT
from app.services.diagnosis import RULES, diagnose, instant
from portfolio_ranker import candidate


DATA = ROOT / "data/evaluation/public-incidents"
FILES = ("inputs.json", "labels.json", "sources.json")
RANKERS = {"production_rules": diagnose, "evaluation_candidate": candidate}
SPLIT_SIZES = {"development": (3, 2), "test": (20, 10)}


def read_json(filename):
    return json.loads((DATA / filename).read_text())


def predict(ranker, case):
    report = ranker(case["id"], case["logs"], case["cutoff"])
    evidence = {row["id"]: row for row in report["evidence"]}
    cutoff = instant(case["cutoff"])
    for option in report["candidates"]:
        if not option["support"] or any(
            row["service"] != option["service"]
            or "excluded_from_scoring" in row
            or instant(row["time"]) > cutoff
            for row in (evidence[key] for key in option["support"])
        ):
            raise ValueError(f"Invalid evidence support in {case['id']}")
    ranked = [[option["service"], option["mechanism"]] for option in report["candidates"]]
    return {
        "decision": report["decision"],
        "prediction": None if report["uncertain"] else ranked[0],
        "ranked": ranked,
    }


def summarize(assessments):
    answerable = [row for row in assessments if row["expected"] is not None]
    insufficient = [row for row in assessments if row["expected"] is None]
    supported = [row for row in answerable if row["expected"][1] in RULES]
    answered = [row for row in assessments if row["prediction"] is not None]
    return {
        "cases": len(assessments),
        "answered": len(answered),
        "abstained": len(assessments) - len(answered),
        "answerable": len(answerable),
        "top1_hits": sum(row["prediction"] == row["expected"] for row in answerable),
        "top3_hits": sum(
            row["prediction"] is not None and row["expected"] in row["ranked"][:3]
            for row in answerable
        ),
        "answerable_abstentions": sum(row["prediction"] is None for row in answerable),
        "taxonomy_supported": len(supported),
        "taxonomy_supported_top1_hits": sum(row["prediction"] == row["expected"] for row in supported),
        "insufficient": len(insufficient),
        "insufficient_abstentions": sum(row["prediction"] is None for row in insufficient),
        "insufficient_diagnoses": sum(row["prediction"] is not None for row in insufficient),
    }


def evaluate(split):
    cases = read_json("inputs.json")
    if any(set(case) != {"id", "logs", "cutoff", "split"} for case in cases):
        raise ValueError("Inputs may only contain observations, a cutoff, an ID and a split")
    ids = {case["id"] for case in cases}
    if len(ids) != len(cases) or {case["split"] for case in cases} != set(SPLIT_SIZES):
        raise ValueError("Invalid case IDs or split names")
    selected = [case for case in cases if case["split"] == split]
    # Generate both prediction sets before loading the answer key or source metadata.
    predictions = {
        name: {case["id"]: predict(ranker, case) for case in selected}
        for name, ranker in RANKERS.items()
    }
    labels = read_json("labels.json")
    sources = read_json("sources.json")
    if ids != labels.keys() or ids != sources.keys():
        raise ValueError("Input, label, and source IDs must match")
    incidents = {(source["publisher"], source["date"], source["incident"]) for source in sources.values()}
    if len(incidents) != len(sources):
        raise ValueError("A public incident can only appear once")
    answerable = sum(labels[case["id"]]["expected"] is not None for case in selected)
    if (answerable, len(selected) - answerable) != SPLIT_SIZES[split]:
        raise ValueError(f"Unexpected case composition for {split}")

    runs = {}
    for name, rows in predictions.items():
        assessments = [
            {"id": case_id, **prediction, "expected": labels[case_id]["expected"]}
            for case_id, prediction in rows.items()
        ]
        runs[name] = {"metrics": summarize(assessments), "cases": assessments}
    return {
        "split": split,
        "input_sha256": {filename: sha256((DATA / filename).read_bytes()).hexdigest() for filename in FILES},
        "ranker_sha256": {
            path: sha256((ROOT / path).read_bytes()).hexdigest()
            for path in ("apps/api/app/services/diagnosis.py", "scripts/portfolio_ranker.py")
        },
        "runs": runs,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=SPLIT_SIZES)
    print(json.dumps(evaluate(parser.parse_args().split), indent=2))
