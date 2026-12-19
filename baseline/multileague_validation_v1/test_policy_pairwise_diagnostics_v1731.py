import unittest

import pandas as pd

from policy_pairwise_diagnostics_v1731 import cluster_bootstrap, paired_season_deltas


class PolicyPairwiseDiagnosticsTests(unittest.TestCase):
    def fixture(self):
        return pd.DataFrame([
            {"policy": "season_regression_10", "league": "epl", "season": "s1", "match_id": "m1",
             "elo_wdl_log_loss": 0.7, "elo_wdl_brier": 0.4, "elo_score_log_loss": 2.0,
             "elo_score_brier": 0.8, "elo_top_scoreline_correct": False},
            {"policy": "season_regression_10_absence_extra_10", "league": "epl", "season": "s1", "match_id": "m1",
             "elo_wdl_log_loss": 0.8, "elo_wdl_brier": 0.5, "elo_score_log_loss": 2.2,
             "elo_score_brier": 0.9, "elo_top_scoreline_correct": True},
            {"policy": "season_regression_10", "league": "epl", "season": "s2", "match_id": "m2",
             "elo_wdl_log_loss": 0.6, "elo_wdl_brier": 0.3, "elo_score_log_loss": 1.8,
             "elo_score_brier": 0.7, "elo_top_scoreline_correct": True},
            {"policy": "season_regression_10_absence_extra_10", "league": "epl", "season": "s2", "match_id": "m2",
             "elo_wdl_log_loss": 0.7, "elo_wdl_brier": 0.4, "elo_score_log_loss": 2.0,
             "elo_score_brier": 0.8, "elo_top_scoreline_correct": False},
        ])

    def test_paired_deltas_use_c_minus_b_sign(self):
        result = paired_season_deltas(self.fixture())
        self.assertEqual(len(result), 2)
        self.assertAlmostEqual(result.iloc[0]["wdl_log_loss_delta_c_minus_b"], 0.1)
        self.assertAlmostEqual(result.iloc[0]["top_scoreline_accuracy_delta_c_minus_b"], 1.0)

    def test_unpaired_match_ids_are_rejected(self):
        frame = self.fixture()
        frame = frame[~((frame.policy == "season_regression_10_absence_extra_10") & (frame.match_id == "m1"))]
        with self.assertRaises(AssertionError):
            paired_season_deltas(frame)

    def test_bootstrap_is_deterministic(self):
        deltas = paired_season_deltas(self.fixture())
        a = cluster_bootstrap(deltas, "wdl_log_loss", replicates=100, seed=17)
        b = cluster_bootstrap(deltas, "wdl_log_loss", replicates=100, seed=17)
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main()
