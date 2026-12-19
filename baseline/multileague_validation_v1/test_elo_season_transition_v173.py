import unittest

import pandas as pd

from elo_season_transition_v173 import cluster_bootstrap_delta, pre_match_elo_features_policy


class EloSeasonTransitionPolicyTests(unittest.TestCase):
    def sample(self):
        return pd.DataFrame([
            {"league": "x", "season": "2015-16", "match_id": "m1", "date": "2015-08-01", "home_team": "A", "away_team": "B", "home_goals": 3, "away_goals": 0},
            {"league": "x", "season": "2015-16", "match_id": "m2", "date": "2015-08-01", "home_team": "C", "away_team": "D", "home_goals": 2, "away_goals": 0},
            {"league": "x", "season": "2016-17", "match_id": "m3", "date": "2016-08-01", "home_team": "A", "away_team": "B", "home_goals": 1, "away_goals": 0},
            {"league": "x", "season": "2017-18", "match_id": "m4", "date": "2017-08-01", "home_team": "C", "away_team": "A", "home_goals": 0, "away_goals": 1},
            {"league": "x", "season": "2017-18", "match_id": "m5", "date": "2017-08-01", "home_team": "B", "away_team": "D", "home_goals": 0, "away_goals": 0},
        ])

    def build(self, frame, base=0.0, extra=0.0):
        return pre_match_elo_features_policy(
            frame,
            ["2015-16", "2016-17", "2017-18"],
            base_decay=base,
            absence_extra_decay=extra,
        ).set_index("match_id")

    def test_same_date_matches_use_same_pre_date_ratings(self):
        features = self.build(self.sample())
        self.assertAlmostEqual(features.loc["m1", "elo_home_pre"], 1500.0)
        self.assertAlmostEqual(features.loc["m2", "elo_home_pre"], 1500.0)

    def test_season_regression_shrinks_rating_toward_neutral(self):
        frame = self.sample()
        carry = self.build(frame, 0.0, 0.0)
        regressed = self.build(frame, 0.10, 0.0)
        self.assertGreater(carry.loc["m3", "elo_home_pre"], 1500.0)
        self.assertAlmostEqual(
            regressed.loc["m3", "elo_home_pre"] - 1500.0,
            0.90 * (carry.loc["m3", "elo_home_pre"] - 1500.0),
            places=8,
        )

    def test_absent_team_receives_extra_decay(self):
        frame = self.sample()
        base = self.build(frame, 0.10, 0.0)
        extra = self.build(frame, 0.10, 0.10)
        base_offset = base.loc["m4", "elo_home_pre"] - 1500.0
        extra_offset = extra.loc["m4", "elo_home_pre"] - 1500.0
        self.assertNotEqual(base_offset, 0.0)
        self.assertAlmostEqual(extra_offset, 0.90 * base_offset, places=8)

    def test_future_result_mutation_does_not_change_earlier_features(self):
        frame = self.sample()
        original = self.build(frame)
        changed = frame.copy()
        changed.loc[changed.match_id == "m5", "home_goals"] = 8
        revised = self.build(changed)
        for match_id in ["m1", "m2", "m3", "m4"]:
            self.assertAlmostEqual(
                original.loc[match_id, "elo_diff_pre"],
                revised.loc[match_id, "elo_diff_pre"],
            )

    def test_new_team_starts_at_neutral_rating_under_every_policy(self):
        frame = self.sample()
        frame.loc[len(frame)] = {
            "league": "x", "season": "2017-18", "match_id": "m6",
            "date": "2017-08-02", "home_team": "NEW", "away_team": "A",
            "home_goals": 0, "away_goals": 0,
        }
        features = self.build(frame, 0.10, 0.10)
        self.assertAlmostEqual(features.loc["m6", "elo_home_pre"], 1500.0)

    def test_paired_bootstrap_supports_same_metric_column_names(self):
        candidate = pd.DataFrame([
            {"league": "x", "season": "s1", "match_id": "1", "loss": 0.8},
            {"league": "x", "season": "s2", "match_id": "2", "loss": 0.7},
        ])
        reference = pd.DataFrame([
            {"league": "x", "season": "s1", "match_id": "1", "loss": 1.0},
            {"league": "x", "season": "s2", "match_id": "2", "loss": 0.9},
        ])
        point, low, high = cluster_bootstrap_delta(
            candidate, reference, "loss", "loss", seed=7, replicates=100
        )
        self.assertAlmostEqual(point, 0.2, places=10)
        self.assertAlmostEqual(low, 0.2, places=10)
        self.assertAlmostEqual(high, 0.2, places=10)


if __name__ == "__main__":
    unittest.main()
