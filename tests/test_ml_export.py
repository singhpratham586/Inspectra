import importlib.util
import tempfile
import unittest
from pathlib import Path

import ml


@unittest.skipUnless(
    importlib.util.find_spec("onnx") and importlib.util.find_spec("onnxruntime"),
    "Install the development ONNX packages for export parity",
)
class ExportTests(unittest.TestCase):
    def test_export_keeps_demo_scores(self):
        from ml.benchmark import export, parity

        meta, state = ml.load_model("recon-v1")
        with tempfile.TemporaryDirectory() as temp:
            optimized = export(state, Path(temp) / "model.onnx")
            report = parity(
                [ml.sample("normal"), ml.sample("scratch")], state, optimized, meta["threshold"]
            )
            self.assertEqual(report["decision_differences"], 0)
            self.assertLess(report["max_score_error"], 1e-4)
