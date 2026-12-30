import unittest

import numpy as np

from ml.metrics import calibrate, operating_point, rank_metrics


class MetricTests(unittest.TestCase):
    def test_known_case(self):
        y = np.array([0, 0, 1, 1], bool)
        scores = np.array([0.1, 0.4, 0.35, 0.8])
        result = rank_metrics(y, scores)
        self.assertAlmostEqual(result["auroc"], 0.75)
        self.assertAlmostEqual(result["ap"], 5 / 6)
        counts = operating_point(y, scores, 0.4, 0.06)
        self.assertEqual([counts[k] for k in ["tn", "fp", "fn", "tp"]], [1] * 4)
        self.assertEqual(counts["review_count"], 2)
        self.assertEqual(counts["misses_outside_review"], 0)
        self.assertEqual(counts["fnr"], 0.5)

    def test_rank_ties_and_single_class(self):
        self.assertEqual(rank_metrics(np.array([1, 0], bool), np.ones(2)), {"auroc": 0.5, "ap": 0.5})
        self.assertIsNone(rank_metrics(np.zeros(2, bool), np.ones(2))["ap"])

    def test_calibration_guard(self):
        rows = [{"y": i, "score": i, "split": "validation"} for i in range(2)]
        self.assertEqual(calibrate(rows, split="validation"), 0.5)
        with self.assertRaises(ValueError):
            calibrate(rows, split="test")
        rows[1]["split"] = "test"
        with self.assertRaises(ValueError):
            calibrate(rows, split="validation")
