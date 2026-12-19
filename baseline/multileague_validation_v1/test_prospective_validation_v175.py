import unittest

import pandas as pd

from prospective_validation_v175 import date_block_bootstrap, validate_temporal_split, validate_upcoming_fixture_snapshot


class ProspectiveValidationV175Tests(unittest.TestCase):
    def test_temporal_boundary_allows_training_through_2025_26(self):
        training = pd.DataFrame({"season": ["2024-25", "2025-26"], "match_id": ["a", "b"]})
        test = pd.DataFrame({"season": ["2026-27"], "match_id": ["c"], "date": ["2026-12-18"]})
        validate_temporal_split(training, test)

    def test_temporal_boundary_rejects_future_test_date(self):
        training = pd.DataFrame({"season": ["2025-26"], "match_id": ["a"]})
        test = pd.DataFrame({"season": ["2026-27"], "match_id": ["b"], "date": ["2026-12-19"]})
        with self.assertRaises(AssertionError):
            validate_temporal_split(training, test)

    def test_temporal_boundary_rejects_2026_27_in_training(self):
        training = pd.DataFrame({"season": ["2026-27"], "match_id": ["a"]})
        test = pd.DataFrame({"season": ["2026-27"], "match_id": ["b"], "date": ["2026-12-18"]})
        with self.assertRaises(AssertionError):
            validate_temporal_split(training, test)

    def test_date_block_bootstrap_loss_sign(self):
        candidate = pd.DataFrame([
            {"match_id": "1", "date": "2026-08-21", "loss": 0.5},
            {"match_id": "2", "date": "2026-08-21", "loss": 0.6},
            {"match_id": "3", "date": "2026-08-28", "loss": 0.4},
        ])
        reference = pd.DataFrame([
            {"match_id": "1", "date": "2026-08-21", "loss": 0.7},
            {"match_id": "2", "date": "2026-08-21", "loss": 0.8},
            {"match_id": "3", "date": "2026-08-28", "loss": 0.6},
        ])
        point, low, high, clusters = date_block_bootstrap(candidate, reference, "loss", replicates=100, seed=7)
        self.assertAlmostEqual(point, 0.2)
        self.assertAlmostEqual(low, 0.2)
        self.assertAlmostEqual(high, 0.2)
        self.assertEqual(clusters, 2)

    def test_bundesliga_upcoming_schedule_allows_only_supplemented_cutoff_fixture(self):
        rows = [
            {"gw": "14", "date": "2026-12-18", "home": "FC Bayern München", "away": "SV Werder Bremen"},
            {"gw": "14", "date": "2026-12-19", "home": "1. FSV Mainz 05", "away": "1. FC Köln"},
        ]
        before, future, first = validate_upcoming_fixture_snapshot("bundesliga", rows)
        self.assertEqual((before, future, first), (1, 1, "2026-12-19"))

    def test_bundesliga_rejects_unexpected_past_fixture(self):
        rows = [
            {"gw": "14", "date": "2026-12-18", "home": "FC Bayern München", "away": "SV Werder Bremen"},
            {"gw": "14", "date": "2026-12-18", "home": "1. FC Union Berlin", "away": "TSG Hoffenheim"},
        ]
        with self.assertRaises(AssertionError):
            validate_upcoming_fixture_snapshot("bundesliga", rows)

    def test_epl_upcoming_schedule_must_be_after_cutoff(self):
        rows = [{"gw": "16", "date": "2026-12-19", "home": "Brentford", "away": "Newcastle"}]
        self.assertEqual(validate_upcoming_fixture_snapshot("epl", rows), (0, 1, "2026-12-19"))


if __name__ == "__main__":
    unittest.main()
