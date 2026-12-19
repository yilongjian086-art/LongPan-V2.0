import unittest

import numpy as np
import pandas as pd

from elo_calibration import (
    add_walk_forward_calibration,
    build_elo_predictions,
    elo_probabilities,
    fit_draw_parameter,
    temperature_scale,
    update_ratings,
)


class EloCalibrationTests(unittest.TestCase):
    def test_davidson_probabilities_are_valid_and_symmetric(self):
        home_favored = elo_probabilities(100.0, 0.7)
        away_favored = elo_probabilities(-100.0, 0.7)
        self.assertAlmostEqual(float(home_favored.sum()), 1.0, places=12)
        self.assertAlmostEqual(home_favored[0], away_favored[2], places=12)
        self.assertAlmostEqual(home_favored[2], away_favored[0], places=12)
        self.assertGreater(home_favored[1], 0.0)

    def test_rating_update_is_zero_sum_and_rewards_winner(self):
        ratings = {"Home": 1500.0, "Away": 1500.0}
        update_ratings(ratings, "Home", "Away", 0)
        self.assertGreater(ratings["Home"], 1500.0)
        self.assertLess(ratings["Away"], 1500.0)
        self.assertAlmostEqual(ratings["Home"] + ratings["Away"], 3000.0, places=10)

    def test_draw_parameter_uses_aligned_training_data(self):
        value = fit_draw_parameter(
            np.array([65.0, 65.0, -35.0, 85.0]),
            np.array([0, 1, 2, 1]),
        )
        self.assertTrue(np.isfinite(value))
        self.assertGreater(value, 0.0)

    def test_expanding_elo_generates_only_future_season_predictions(self):
        rows = []
        fixtures = [
            ("2015-16", "2015-08-01", "A", "B", 2, 0),
            ("2015-16", "2015-08-08", "B", "A", 1, 1),
            ("2016-17", "2016-08-01", "A", "B", 0, 1),
            ("2016-17", "2016-08-08", "B", "A", 2, 2),
            ("2017-18", "2017-08-01", "A", "B", 1, 0),
            ("2017-18", "2017-08-01", "C", "D", 0, 0),
        ]
        for index, (season, date, home, away, hg, ag) in enumerate(fixtures):
            rows.append({
                "league": "test",
                "season": season,
                "date": pd.Timestamp(date),
                "home_team": home,
                "away_team": away,
                "home_goals": hg,
                "away_goals": ag,
                "match_id": str(index),
            })
        config = {
            "seasons": ["2015-16", "2016-17", "2017-18"],
            "leagues": {"test": {}},
        }
        result = build_elo_predictions(pd.DataFrame(rows), config)
        self.assertEqual(len(result), 2)
        self.assertTrue((result["season"] == "2017-18").all())
        self.assertTrue(np.allclose(
            result[["elo_p_home_win", "elo_p_draw", "elo_p_away_win"]].sum(axis=1),
            1.0,
        ))

    def test_walk_forward_temperature_never_uses_current_season(self):
        frame = pd.DataFrame([
            {"league": "test", "season": "s1", "actual_class": 0,
             "p_home_win": 0.8, "p_draw": 0.1, "p_away_win": 0.1},
            {"league": "test", "season": "s1", "actual_class": 1,
             "p_home_win": 0.2, "p_draw": 0.6, "p_away_win": 0.2},
            {"league": "test", "season": "s2", "actual_class": 2,
             "p_home_win": 0.2, "p_draw": 0.2, "p_away_win": 0.6},
        ])
        result = add_walk_forward_calibration(frame, ["s1", "s2"])
        first = result[result["season"] == "s1"]
        second = result[result["season"] == "s2"]
        self.assertTrue((first["temperature"] == 1.0).all())
        self.assertTrue((first["calibration_history_matches"] == 0).all())
        self.assertTrue((second["calibration_history_matches"] == 2).all())
        self.assertTrue((second["calibration_method"] == "temperature_from_prior_oos_only").all())

    def test_temperature_scaling_preserves_probability_sum(self):
        raw = np.array([[0.7, 0.2, 0.1], [0.2, 0.5, 0.3]])
        scaled = temperature_scale(raw, 1.4)
        self.assertTrue(np.allclose(scaled.sum(axis=1), 1.0))
        self.assertTrue(np.all(scaled > 0.0))


if __name__ == "__main__":
    unittest.main()
