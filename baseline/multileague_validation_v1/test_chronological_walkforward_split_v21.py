import unittest
from chronological_walkforward_split_v21 import chronological_split


class WalkForwardSplitTests(unittest.TestCase):
    def test_train_test_are_strictly_chronological_and_boundary_purged(self):
        rows = [
            {"fixture_id": "a", "date": "2024-01-01"},
            {"fixture_id": "b", "date": "2024-02-01"},
            {"fixture_id": "c", "date": "2024-02-10"},
            {"fixture_id": "d", "date": "2024-02-11"},
            {"fixture_id": "e", "date": "2024-03-01"},
            {"fixture_id": "f", "date": "2024-03-02"},
        ]
        out = chronological_split(rows, "2024-02-01", "2024-02-10", "2024-03-01")
        self.assertEqual([x["fixture_id"] for x in out["train"]], ["a"])
        self.assertEqual([x["fixture_id"] for x in out["test"]], ["d", "e"])
        self.assertEqual([x["fixture_id"] for x in out["purged_boundary_rows"]], ["b", "c"])
        self.assertEqual([x["fixture_id"] for x in out["excluded_future_rows"]], ["f"])
        self.assertFalse(out["random_split_used"])

    def test_duplicate_id_rejected(self):
        row = {"fixture_id": "x", "date": "2024-01-01"}
        with self.assertRaisesRegex(ValueError, "duplicate_fixture_id"):
            chronological_split([row, row], "2024-02-01", "2024-02-10", "2024-03-01")

    def test_bad_boundaries_rejected(self):
        with self.assertRaisesRegex(ValueError, "boundaries_must_be_strictly_increasing"):
            chronological_split([], "2024-02-10", "2024-02-01", "2024-03-01")

    def test_invalid_date_rejected(self):
        row = {"fixture_id": "x", "date": "01-01-2024"}
        with self.assertRaisesRegex(ValueError, "date_must_be_iso"):
            chronological_split([row], "2024-02-01", "2024-02-10", "2024-03-01")

    def test_empty_sets_are_valid(self):
        out = chronological_split([], "2024-02-01", "2024-02-10", "2024-03-01")
        self.assertEqual(out["train"], [])
        self.assertEqual(out["test"], [])


if __name__ == "__main__":
    unittest.main()
