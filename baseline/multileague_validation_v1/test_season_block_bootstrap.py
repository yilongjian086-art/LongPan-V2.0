import unittest

import numpy as np
import pandas as pd

from season_block_bootstrap import (
    build_block_comparisons,
    season_cluster_sums,
    stratified_season_block_ci,
)


def make_predictions():
    rows = []
    for league in ["epl", "bundesliga"]:
        for season_index, season in enumerate(["s1", "s2", "s3"]):
            for match_index in range(4):
                outcome = (season_index + match_index) % 3
                p = np.array([0.65, 0.2, 0.15])
                if outcome == 1:
                    p = np.array([0.2, 0.6, 0.2])
                elif outcome == 2:
                    p = np.array([0.15, 0.2, 0.65])
                row = {
                    "league": league,
                    "season": season,
                    "actual_class": outcome,
                }
                for name, value in zip(
                    ["p_home_win", "p_draw", "p_away_win"], p
                ):
                    row[name] = value
                for prefix in ["elo", "baseline", "cal"]:
                    for suffix, value in zip(
                        ["p_home_win", "p_draw", "p_away_win"], p
                    ):
                        row[f"{prefix}_{suffix}"] = value
                rows.append(row)
    return pd.DataFrame(rows)


class SeasonBlockBootstrapTests(unittest.TestCase):
    def test_cluster_sums_keep_season_as_resampling_unit(self):
        frame = make_predictions()
        labels, sums, counts = season_cluster_sums(
            frame[frame["league"] == "epl"],
            ["elo_p_home_win", "elo_p_draw", "elo_p_away_win"],
            "log_loss",
        )
        self.assertEqual(len(labels), 3)
        self.assertTrue(all(count == 4 for count in counts))
        self.assertTrue(np.allclose(sums, 0.0))

    def test_identical_models_have_zero_delta_and_zero_width_interval(self):
        frame = make_predictions()
        delta, low, high, clusters = stratified_season_block_ci(
            frame,
            ["elo_p_home_win", "elo_p_draw", "elo_p_away_win"],
            "log_loss",
            seed=123,
            replicates=2000,
        )
        self.assertAlmostEqual(delta, 0.0, places=12)
        self.assertAlmostEqual(low, 0.0, places=12)
        self.assertAlmostEqual(high, 0.0, places=12)
        self.assertEqual(clusters, 6)

    def test_comparison_reports_overall_and_league_scopes(self):
        result = build_block_comparisons(make_predictions(), replicates=2000)
        self.assertEqual(set(result["scope_type"]), {"overall", "league"})
        self.assertEqual(len(result), 3)
        self.assertTrue((result["resampling_unit"] == "whole_league_season").all())

    def test_requires_multiple_season_clusters_per_league(self):
        frame = make_predictions()
        frame = frame[frame["season"] == "s1"]
        with self.assertRaises(ValueError):
            stratified_season_block_ci(
                frame,
                ["elo_p_home_win", "elo_p_draw", "elo_p_away_win"],
                "brier",
                seed=1,
                replicates=1000,
            )


if __name__ == "__main__":
    unittest.main()
