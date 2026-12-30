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

    def test_stream_is_replayable_and_outside_splits(self):
        from ml import CATALOG, sample, stream_sample
        from ml.catalog import digest

        known = {r["sha256"] for r in CATALOG}
        hashes = {digest(stream_sample(i).tobytes()) for i in range(8)}
        self.assertEqual(len(hashes), 8)
        self.assertFalse(known & hashes)
        self.assertEqual(sample("stream-000005").tobytes(), stream_sample(5).tobytes())
        with self.assertRaises(KeyError):
            stream_sample(10000)
