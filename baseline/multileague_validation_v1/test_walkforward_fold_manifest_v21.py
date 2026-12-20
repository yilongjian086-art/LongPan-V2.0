from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from walkforward_fold_manifest_v21 import build_manifest, validate_fixture_rows


def fixture(fid: str, date: str, home: str = "A", away: str = "B") -> dict:
    return {"fixture_id": fid, "date": date, "home_team": home, "away_team": away,
            "ft_score": [1, 0]}


class FoldManifestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.rows = [
            fixture("m1", "2020-01-01"), fixture("m2", "2020-01-02"),
            fixture("m3", "2020-01-03"), fixture("m4", "2020-01-04"),
            fixture("m5", "2020-01-05"), fixture("m6", "2020-01-06"),
        ]
        self.folds = [{"fold_id": "f1", "train_end": "2020-01-04",
                       "test_start": "2020-01-05", "test_end": "2020-01-06"}]
        self.sha = hashlib.sha256(b"fixture archive").hexdigest()

    def test_manifest_is_reproducible_and_reports_boundary_purge(self):
        a = build_manifest(self.rows, self.folds, self.sha, "commit-abc")
        b = build_manifest(self.rows, self.folds, self.sha, "commit-abc")
        self.assertEqual(a, b)
        fold = a["folds"][0]
        self.assertEqual(fold["counts"], {
            "train": 3, "test": 1, "purged_boundary": 1, "excluded_future": 1
        })
        self.assertEqual(fold["fixture_ids"]["test"], ["m5"])
        self.assertEqual(fold["fixture_ids"]["purged_boundary"], ["m4"])
        self.assertFalse(fold["train_test_date_overlap"])
        self.assertEqual(a["status"], "manifest_only_not_a_backtest")
        self.assertFalse(a["predictions_generated"])

    def test_duplicate_fixture_ids_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate_fixture_id"):
            validate_fixture_rows([self.rows[0], self.rows[0]])

    def test_bad_score_rejected(self):
        row = fixture("bad", "2020-01-01")
        row["ft_score"] = [1, True]
        with self.assertRaisesRegex(ValueError, "valid_ft_score_required"):
            validate_fixture_rows([row])

    def test_bad_source_hash_rejected(self):
        with self.assertRaisesRegex(ValueError, "source_sha256"):
            build_manifest(self.rows, self.folds, "not-a-hash", "commit-abc")

    def test_boundary_order_rejected(self):
        bad = [{"fold_id": "bad", "train_end": "2020-01-05",
                "test_start": "2020-01-04", "test_end": "2020-01-06"}]
        with self.assertRaisesRegex(ValueError, "boundaries_must_be_strictly_increasing"):
            build_manifest(self.rows, bad, self.sha, "commit-abc")


if __name__ == "__main__":
    unittest.main()
