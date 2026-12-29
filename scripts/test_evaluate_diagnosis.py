"""Regression checks for the evaluator's dataset boundaries."""
import copy
import json
import unittest

from _bootstrap import ROOT
from evaluate_diagnosis import evaluate, validate_corpus


class DiagnosisEvaluationContractTests(unittest.TestCase):
    def setUp(self):
        self.corpus = json.loads((ROOT / "data/evaluation/incident-challenge.json").read_text())
        self.labels = json.loads((ROOT / "data/evaluation/incident-labels.json").read_text())

    def test_committed_corpus_passes(self):
        validate_corpus(self.corpus, self.labels)

    def test_duplicate_id_with_distinct_message_is_rejected(self):
        duplicate = copy.deepcopy(self.corpus[0])
        duplicate["logs"][0]["message"] += " distinct"
        with self.assertRaisesRegex(ValueError, "Duplicate incident ID"):
            validate_corpus(self.corpus + [duplicate], self.labels)

    def test_duplicate_message_template_is_rejected(self):
        duplicate = copy.deepcopy(self.corpus[0])
        duplicate["id"] = "another-id"
        self.labels[duplicate["id"]] = None
        with self.assertRaisesRegex(ValueError, "Duplicate observation template"):
            validate_corpus(self.corpus + [duplicate], self.labels)

    def test_unknown_split_is_rejected(self):
        self.corpus[0]["split"] = "typo"
        with self.assertRaisesRegex(ValueError, "Unknown split"):
            validate_corpus(self.corpus, self.labels)

    def test_missing_and_orphaned_labels_are_rejected(self):
        del self.labels[self.corpus[0]["id"]]
        self.labels["unmatched"] = None
        with self.assertRaisesRegex(ValueError, "Label/corpus mismatch"):
            validate_corpus(self.corpus, self.labels)

    def test_empty_split_is_rejected(self):
        filtered = [case for case in self.corpus if case["split"] != "test"]
        labels = {case["id"]: self.labels[case["id"]] for case in filtered}
        with self.assertRaisesRegex(ValueError, "Empty evaluation splits"):
            validate_corpus(filtered, labels)

    def test_test_split_headline_is_reproducible(self):
        report = evaluate("test")
        self.assertEqual(report["n"], 10)
        self.assertEqual(report["answerable"], 8)
        self.assertEqual(report["answered"], 5)
        self.assertEqual(report["correct_among_answered"], 5)
        self.assertEqual(report["top1_hits"], 5)
        self.assertEqual(report["top3_hits"], 6)


if __name__ == "__main__":
    unittest.main()
