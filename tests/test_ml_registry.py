import json
import shutil
import tempfile
import unittest
from pathlib import Path

import ml
from ml.evaluate import frozen_pair
from ml.runner import assess


class RegistryTests(unittest.TestCase):
    def test_frozen_pair_and_known_cases(self):
        for key, (meta, _) in frozen_pair(ml.ROOT).items():
            threshold = meta["threshold"]
            normal = ml.predict(ml.sample("normal"), key)
            abnormal = ml.predict(ml.sample("scratch"), key)
            self.assertLess(normal["score"], threshold - 0.03)
            self.assertGreater(abnormal["score"], threshold + 0.03)
            self.assertEqual(abnormal["heatmap"].size, (256, 256))
            left, top, right, bottom = abnormal["bbox"]
            self.assertTrue(left < 200 < right and top < 98 < bottom)
            self.assertEqual(meta["test"]["threshold"], threshold)
            self.assertEqual(meta["test"]["n"], 120)

    def test_untrusted_checkpoint_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            model = "patch-v1"
            path = Path(temp) / model
            shutil.copytree(ml.ROOT / model, path)
            file = path / "manifest.json"
            meta = json.loads(file.read_text())
            file.write_text(json.dumps({**meta, "preprocess": "different"}))
            with self.assertRaises(ValueError):
                ml.load_model(model, temp)
            file.write_text(json.dumps(meta))
            weights = path / "weights.npz"
            weights.write_bytes(b"X" + weights.read_bytes()[1:])
            with self.assertRaisesRegex(ValueError, "checksum"):
                ml.load_model(model, temp)
            with self.assertRaises(ValueError):
                ml.load_model("../patch-v1", temp)

    def test_heldout_guards(self):
        with self.assertRaises(ValueError):
            ml.reference_check(ml.sample("test-007"))
        with self.assertRaises(ValueError):
            assess("patch", {}, {}, "test", None)

    def test_candidate_smoke_and_cancellation(self):
        with tempfile.TemporaryDirectory() as temp:
            model = ml.fit("patch", temp, "run-1", profile="smoke")
            self.assertEqual(ml.validate("run-1", temp), model["validation"])
            self.assertIsNone(model["test"])
            with self.assertRaises(FileExistsError):
                ml.fit("patch", temp, "run-1", profile="smoke")

            def stop(*args):
                raise TimeoutError

            with self.assertRaises(TimeoutError):
                ml.fit("recon", temp, "run-2", stop, profile="smoke")
            self.assertFalse((Path(temp) / "run-2").exists())
