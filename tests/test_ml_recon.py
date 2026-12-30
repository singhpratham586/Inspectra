import json
import unittest

import numpy as np

from ml import recon
from ml.catalog import HERE


class ReconstructionTests(unittest.TestCase):
    def test_sgd_learns_illumination(self):
        config = json.loads((HERE / "configs/smoke.json").read_text())
        pattern = np.random.default_rng(25).uniform(0.1, 0.9, (128, 128)).astype("float32")
        train = pattern * np.linspace(0.7, 1.2, 8, dtype=np.float32)[:, None, None]
        state, losses = recon.fit(train, config, lambda *_: None)
        self.assertLess(losses[-1], losses[0])
        self.assertEqual(len(losses), config["epochs"])
        self.assertLess(recon.distance(train[2], state).mean(), 0.02)
        defective = train[2].copy()
        defective[10:22, 10:22] = 0
        self.assertGreater(recon.distance(defective, state)[15, 15], 0.15)
