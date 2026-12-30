import unittest

from ml.catalog import inventory, verify


class SplitTests(unittest.TestCase):
    def test_locked_groups(self):
        rows = list(inventory())
        self.assertTrue(all(r["label"] == "normal" for r in rows if r["split"] == "train"))
        self.assertEqual(len({r["seed"] for r in rows}), 270)
        for i, row in enumerate(rows):
            row.update(sha256=i, texture_hash=i)
        verify(rows)
        rows[-1]["texture_hash"] = rows[0]["texture_hash"]
        with self.assertRaises(ValueError):
            verify(rows)
