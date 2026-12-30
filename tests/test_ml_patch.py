import json
import unittest

import numpy as np

from ml import patch
from ml.catalog import HERE


class MemoryTests(unittest.TestCase):
    def test_coreset_nearest_at_fixed_location(self):
        config = json.loads((HERE / "configs/smoke.json").read_text())
        normal = np.random.default_rng(7).random((8, 128, 128), dtype="float32")
        state, losses = patch.fit(normal, config, lambda *_: None)
        self.assertEqual(losses, [])
        self.assertEqual(len(set(state["indices"])), 6)
        present = normal[state["indices"][0]]
        self.assertLess(float(patch.distance(present, state).max()), 0.001)
        modified = present.copy()
        modified[4:10, 8:14] = 1
        self.assertGreater(patch.distance(modified, state)[3, 5], 0.01)
