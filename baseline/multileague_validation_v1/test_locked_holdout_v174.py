import unittest

import numpy as np
import pandas as pd

from locked_holdout_v174 import date_block_bootstrap, validate_temporal_split


class LockedHoldoutV174Tests(unittest.TestCase):
    def test_temporal_split_rejects_test_season_in_training(self):
        train = pd.DataFrame({"season": ["2024-25"], "match_id": ["a"]})
        test = pd.DataFrame({"season": ["2025-26"], "match_id": ["b"]})
        validate_temporal_split(train, test)
        bad_train = pd.DataFrame({"season": ["2025-26"], "match_id": ["a"]})
        with self.assertRaises(AssertionError):
            validate_temporal_split(bad_train, test)

    def test_temporal_split_rejects_match_id_overlap(self):
        train = pd.DataFrame({"season": ["2024-25"], "match_id": ["same"]})
        test = pd.DataFrame({"season": ["2025-26"], "match_id": ["same"]})
        with self.assertRaises(AssertionError):
            validate_temporal_split(train, test)

    def test_loss_delta_sign_favors_lower_candidate_loss(self):
        candidate = pd.DataFrame([
            {"match_id": "1", "date": "2025-08-01", "loss": 0.5},
            {"match_id": "2", "date": "2025-08-01", "loss": 0.6},
            {"match_id": "3", "date": "2025-08-08", "loss": 0.4},
        ])
        reference = pd.DataFrame([
            {"match_id": "1", "date": "2025-08-01", "loss": 0.7},
            {"match_id": "2", "date": "2025-08-01", "loss": 0.8},
            {"match_id": "3", "date": "2025-08-08", "loss": 0.6},
        ])
        point, low, high, clusters = date_block_bootstrap(
            candidate, reference, "loss", replicates=100, seed=4
        )
        self.assertAlmostEqual(point, 0.2)
        self.assertEqual(clusters, 2)
        self.assertAlmostEqual(low, 0.2)
        self.assertAlmostEqual(high, 0.2)

    def test_accuracy_delta_sign_favors_higher_candidate_accuracy(self):
        candidate = pd.DataFrame([
            {"match_id": "1", "date": "2025-08-01", "acc": 1},
            {"match_id": "2", "date": "2025-08-08", "acc": 1},
        ])
        reference = pd.DataFrame([
            {"match_id": "1", "date": "2025-08-01", "acc": 0},
            {"match_id": "2", "date": "2025-08-08", "acc": 0},
        ])
        point, low, high, _ = date_block_bootstrap(
            candidate, reference, "acc", is_accuracy=True, replicates=100, seed=5
        )
        self.assertEqual((point, low, high), (1.0, 1.0, 1.0))


if __name__ == "__main__":
    unittest.main()
