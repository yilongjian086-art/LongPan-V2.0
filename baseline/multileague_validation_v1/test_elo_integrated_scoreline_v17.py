import unittest

import numpy as np
import pandas as pd

from elo_integrated_scoreline_v17 import (
    fit_elo_poisson,
    matrix_wdl,
    pre_match_elo_features,
    predict_lambdas,
    update_elo,
)
from longpan_engine import score_matrix


class EloIntegratedScorelineTests(unittest.TestCase):
    def make_matches(self):
        return pd.DataFrame([
            {"match_id": "m1", "league": "x", "date": "2020-01-01", "home_team": "A", "away_team": "B", "home_goals": 2, "away_goals": 0},
            {"match_id": "m2", "league": "x", "date": "2020-01-01", "home_team": "C", "away_team": "D", "home_goals": 0, "away_goals": 1},
            {"match_id": "m3", "league": "x", "date": "2020-01-02", "home_team": "A", "away_team": "B", "home_goals": 1, "away_goals": 0},
            {"match_id": "m4", "league": "x", "date": "2020-01-03", "home_team": "B", "away_team": "C", "home_goals": 0, "away_goals": 0},
        ])

    def test_same_date_results_do_not_change_same_date_features(self):
        frame = self.make_matches()
        features = pre_match_elo_features(frame).set_index("match_id")
        self.assertAlmostEqual(features.loc["m1", "elo_diff_pre"], features.loc["m2", "elo_diff_pre"])
        self.assertAlmostEqual(features.loc["m1", "elo_home_pre"], 1500.0)
        self.assertAlmostEqual(features.loc["m2", "elo_home_pre"], 1500.0)

    def test_prior_results_change_later_date_rating(self):
        features = pre_match_elo_features(self.make_matches()).set_index("match_id")
        self.assertGreater(features.loc["m3", "elo_home_pre"], 1500.0)

    def test_future_result_mutation_cannot_change_earlier_features(self):
        frame = self.make_matches()
        original = pre_match_elo_features(frame).set_index("match_id")
        changed = frame.copy()
        changed.loc[changed.match_id == "m4", "home_goals"] = 7
        revised = pre_match_elo_features(changed).set_index("match_id")
        for match_id in ["m1", "m2", "m3"]:
            self.assertAlmostEqual(original.loc[match_id, "elo_diff_pre"], revised.loc[match_id, "elo_diff_pre"])

    def test_elo_update_is_zero_sum(self):
        ratings = {"A": 1500.0, "B": 1500.0}
        update_elo(ratings, "A", "B", 0)
        self.assertAlmostEqual(ratings["A"] + ratings["B"], 3000.0)
        self.assertGreater(ratings["A"], 1500.0)

    def test_fitted_model_produces_valid_lambdas_and_matrix_wdl(self):
        rows = []
        teams = ["A", "B", "C", "D"]
        for i in range(48):
            home = teams[i % 4]
            away = teams[(i + 1 + (i % 3)) % 4]
            if home == away:
                away = teams[(i + 2) % 4]
            rows.append({
                "home_team": home, "away_team": away,
                "home_goals": int((i * 3) % 4), "away_goals": int((i * 5) % 3),
                "elo_diff_scaled": ((i % 7) - 3) / 4.0,
            })
        model = fit_elo_poisson(pd.DataFrame(rows))
        lh, la = predict_lambdas(model, "A", "B", 0.25)
        self.assertTrue(np.isfinite([lh, la]).all())
        self.assertGreater(lh, 0.0)
        self.assertGreater(la, 0.0)
        result = score_matrix(lh, la)
        wdl = matrix_wdl(result["matrix"])
        self.assertAlmostEqual(float(result["matrix"].sum()), 1.0, places=10)
        self.assertAlmostEqual(float(wdl.sum()), 1.0, places=10)
        self.assertAlmostEqual(wdl[0], result["home_win"], places=10)
        self.assertAlmostEqual(wdl[1], result["draw"], places=10)
        self.assertAlmostEqual(wdl[2], result["away_win"], places=10)


if __name__ == "__main__":
    unittest.main()
