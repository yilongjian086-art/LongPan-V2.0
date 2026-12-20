import unittest
from historical_form_features_v21 import build_form_features


class HistoricalFormFeatureTests(unittest.TestCase):
    def setUp(self):
        self.target = {"fixture_id": "T", "date": "2024-05-20",
                       "home_team": "A", "away_team": "B", "ft_score": [0, 0]}
        self.rows = [
            {"fixture_id": "1", "date": "2024-05-10", "home_team": "A",
             "away_team": "C", "ft_score": [2, 1]},
            {"fixture_id": "2", "date": "2024-05-15", "home_team": "B",
             "away_team": "D", "ft_score": [0, 3]},
            {"fixture_id": "3", "date": "2024-05-20", "home_team": "A",
             "away_team": "B", "ft_score": [9, 0]},  # same-day must be excluded
            {"fixture_id": "4", "date": "2024-05-21", "home_team": "A",
             "away_team": "B", "ft_score": [9, 0]},  # future must be excluded
        ]

    def test_only_strictly_prior_calendar_dates_used(self):
        out = build_form_features(self.rows, self.target)
        a = out["features"]["A"]["last_5"]
        b = out["features"]["B"]["last_5"]
        self.assertEqual(a["matches"], 1)
        self.assertEqual(a["goals_for_per_match"], 2)
        self.assertEqual(b["matches"], 1)
        self.assertEqual(b["goals_against_per_match"], 3)
        self.assertTrue(out["same_day_excluded"])
        self.assertFalse(out["source_capture_timestamp_verified"])

    def test_no_history_returns_null_means(self):
        out = build_form_features([], self.target)
        self.assertIsNone(out["features"]["A"]["last_5"]["points_per_match"])
        self.assertEqual(out["features"]["A"]["last_5"]["coverage"], 0)

    def test_duplicate_fixture_rejected(self):
        rows = [self.rows[0], self.rows[0]]
        with self.assertRaisesRegex(ValueError, "duplicate_fixture_id"):
            build_form_features(rows, self.target)

    def test_bad_score_rejected(self):
        rows = [dict(self.rows[0], ft_score=[-1, 0])]
        with self.assertRaisesRegex(ValueError, "valid_ft_score_required"):
            build_form_features(rows, self.target)

    def test_invalid_target_date_rejected(self):
        target = dict(self.target, date="20/05/2024")
        with self.assertRaisesRegex(ValueError, "match_date_must_be_iso_date"):
            build_form_features([], target)


if __name__ == "__main__":
    unittest.main()
