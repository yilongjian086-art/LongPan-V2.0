import unittest
from chronological_elo_v21 import reconstruct_elo


class EloReconstructionTests(unittest.TestCase):
    def setUp(self):
        self.target = {"fixture_id": "T", "date": "2024-05-20",
                       "home_team": "A", "away_team": "B", "ft_score": [0, 0]}
        self.matches = [
            {"fixture_id": "1", "date": "2024-05-10", "home_team": "A",
             "away_team": "B", "ft_score": [3, 0]},
            {"fixture_id": "2", "date": "2024-05-15", "home_team": "B",
             "away_team": "C", "ft_score": [1, 0]},
            {"fixture_id": "3", "date": "2024-05-20", "home_team": "A",
             "away_team": "B", "ft_score": [0, 8]},
            {"fixture_id": "4", "date": "2024-05-21", "home_team": "A",
             "away_team": "B", "ft_score": [0, 8]},
        ]

    def test_prior_results_update_ratings_only(self):
        out = reconstruct_elo(self.matches, self.target)
        self.assertEqual(out["prior_fixture_count"], 2)
        self.assertGreater(out["home_elo_pre_match"], out["away_elo_pre_match"])
        self.assertTrue(out["same_day_and_future_excluded"])
        self.assertFalse(out["source_capture_timestamp_verified"])

    def test_no_history_uses_initial_ratings(self):
        out = reconstruct_elo([], self.target)
        self.assertEqual(out["home_elo_pre_match"], 1500)
        self.assertEqual(out["away_elo_pre_match"], 1500)
        self.assertAlmostEqual(out["expected_home_score"], 1 / (1 + 10 ** (-60 / 400)))

    def test_duplicate_fixture_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate_fixture_id"):
            reconstruct_elo([self.matches[0], self.matches[0]], self.target)

    def test_invalid_score_rejected(self):
        row = dict(self.matches[0], ft_score=[True, 0])
        with self.assertRaisesRegex(ValueError, "valid_ft_score_required"):
            reconstruct_elo([row], self.target)

    def test_future_result_does_not_change_rating(self):
        out1 = reconstruct_elo([], self.target)
        out2 = reconstruct_elo([self.matches[-1]], self.target)
        self.assertEqual(out1["home_elo_pre_match"], out2["home_elo_pre_match"])
        self.assertEqual(out1["away_elo_pre_match"], out2["away_elo_pre_match"])


if __name__ == "__main__":
    unittest.main()
