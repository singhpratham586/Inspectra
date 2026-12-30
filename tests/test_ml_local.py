import json
import tempfile
import unittest
from pathlib import Path

import ml
from ml.local import run


class LocalBenchmarkTests(unittest.TestCase):
    def test_isolated_private_path_and_terms(self):
        # Generated fixtures exercise the local adapter. No real data or claims.
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            file = base / "spec.json"
            out = base / "report"
            with self.assertRaisesRegex(ValueError, "accept-terms"):
                run(file, out, False)
            records = []
            for split, count in (("train", 8), ("validation", 2), ("test", 2)):
                for i in range(count):
                    key = f"{split}-{i:03}"
                    ml.sample(key).save(base / f"{key}.png")
                    row = {"path": f"{key}.png", "label": "normal", "group": split, "split": split}
                    if i == 1 and split != "train":
                        row["label"] = "scratch"
                        if split == "test":
                            row["mask"] = f"{key}-mask.png"
                            ml.truth(key).save(base / row["mask"])
                    records.append(row)
            source = {
                "id": "unit-test",
                "license": "project fixture",
                "source": "ml.generate",
                "category": "fixture",
                "records": records,
            }
            file.write_text(json.dumps(source))
            report = run(file, out, True)
            self.assertEqual(report["config"]["train_count"], 8)
            for model in report["results"].values():
                self.assertIsNone(model["validation"]["iou"])
                self.assertIsNotNone(model["test"]["iou"])
                self.assertEqual(model["test"]["threshold"], model["validation"]["threshold"])
            records[-1]["group"] = "train"
            file.write_text(json.dumps(source))
            with self.assertRaisesRegex(ValueError, "overlaps"):
                run(file, base / "bad", True)
