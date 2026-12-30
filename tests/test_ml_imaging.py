import unittest

import numpy as np

from ml.catalog import CATALOG, DEMO, digest
from ml.generate import sample, truth
from ml.imaging import overlay, preprocess, quality


class ImagingTests(unittest.TestCase):
    def test_projection_preserves_rectangular_source(self):
        field = np.zeros((16, 16))
        field[4:8, 2:6] = 1.0
        rgba, bbox = overlay(field, (160, 64), 0.5)
        self.assertEqual(rgba.size, (160, 64))
        self.assertEqual(bbox, [20, 16, 60, 32])
        self.assertEqual(rgba.getpixel((120, 10))[-1], 0)
        self.assertGreater(rgba.getpixel((30, 23))[-1], 100)
        self.assertIsNone(overlay(field * 0, (160, 64), 0.2)[1])

    def test_demos(self):
        for name in DEMO:
            image = sample(name)
            row = next(r for r in CATALOG if r["id"] == name)
            self.assertEqual(digest(image.tobytes()), row["sha256"])
            self.assertEqual(preprocess(image).shape, (128, 128))
            self.assertEqual(quality(image)["dark"], name == "shift")
            self.assertEqual(quality(image)["blur"], name == "blur")
            self.assertEqual(bool(truth(name).getbbox()), name in {"dent", "scratch", "stain"})
