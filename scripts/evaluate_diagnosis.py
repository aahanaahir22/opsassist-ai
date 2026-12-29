"""Small authored incident challenge; each topology and log template belongs to one split."""
import argparse
import hashlib
import json

from _bootstrap import ROOT
from app.services.diagnosis import diagnose


SPLITS = ('development', 'validation', 'test')


def validate_corpus(corpus, labels):
    """Reject malformed coverage before scoring any split."""
    ids = set()
    patterns = set()
    splits = set()
    for case in corpus:
        case_id = case['id']
        if case_id in ids:
            raise ValueError(f'Duplicate incident ID: {case_id}')
        ids.add(case_id)
        split = case['split']
        if split not in SPLITS:
            raise ValueError(f'Unknown split for {case_id}: {split}')
        splits.add(split)
        pattern = tuple(log['message'].lower() for log in case['logs'])
        if pattern in patterns:
            raise ValueError(f'Duplicate observation template: {case_id}')
        patterns.add(pattern)
    missing = ids - labels.keys()
    orphaned = labels.keys() - ids
    if missing or orphaned:
        raise ValueError(f'Label/corpus mismatch: missing={sorted(missing)}, orphaned={sorted(orphaned)}')
    absent = set(SPLITS) - splits
    if absent:
        raise ValueError(f'Empty evaluation splits: {sorted(absent)}')


def evaluate(split):
    corpus = json.loads((ROOT / "data/evaluation/incident-challenge.json").read_text())
    labels = json.loads((ROOT / "data/evaluation/incident-labels.json").read_text())
    validate_corpus(corpus, labels)
    if split not in SPLITS:
        raise ValueError(f'Unknown evaluation split: {split}')
    rows = []
    for case in corpus:
        if case["split"] != split:
            continue
        report = diagnose(case["id"], case["logs"], case["cutoff"])
        expected = labels[case["id"]]
        options = [[c["service"], c["mechanism"]] for c in report["candidates"]]
        prediction = None if report["uncertain"] else options[0]
        baseline_service = next((log["service_id"] for log in case["logs"] if log["level"] != "INFO"), None)
        rows.append({"id": case["id"], "expected": expected, "prediction": prediction,
                     "correct_decision": prediction == expected, "top3_hit": expected in options[:3],
                     "answered": prediction is not None, "baseline_service": baseline_service,
                     "baseline_service_hit": bool(expected and baseline_service == expected[0]),
                     "top_service_hit": bool(expected and prediction and prediction[0] == expected[0])})
    known = [r for r in rows if r["expected"]]
    answered = [r for r in rows if r["answered"]]
    return {"split":split, "n":len(rows), "answerable":len(known), "answered":len(answered),
            "top1_hits":sum(r["correct_decision"] for r in known), "top3_hits":sum(r["top3_hit"] for r in known),
            "correct_among_answered":sum(r["correct_decision"] for r in answered),
            "cases":rows, "engine_sha256":hashlib.sha256((ROOT/"apps/api/app/services/diagnosis.py").read_bytes()).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=SPLITS)
    print(json.dumps(evaluate(parser.parse_args().split), indent=2))
