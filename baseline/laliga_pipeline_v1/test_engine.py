import unittest
import pandas as pd
import numpy as np

from longpan_engine import clean_matches, fit_attack_defence, score_matrix, assert_probability_integrity


class ProbabilityPipelineTests(unittest.TestCase):
    def test_matrix_and_wdl_consistency(self):
        r = score_matrix(1.55, 1.10)
        self.assertTrue(assert_probability_integrity(r))
        self.assertAlmostEqual(r["home_win"] + r["draw"] + r["away_win"], 1.0, places=10)
        self.assertGreaterEqual(r["truncated_tail_mass"], 0.0)

    def test_zero_and_nonnegative_probabilities(self):
        r = score_matrix(0.35, 0.45)
        self.assertTrue(np.all(r["matrix"] >= 0))
        self.assertTrue(assert_probability_integrity(r))

    def test_invalid_lambda_rejected(self):
        with self.assertRaises(ValueError):
            score_matrix(0.0, 1.2)

    def test_small_joint_fit_runs(self):
        rows = []
        teams = ["A", "B", "C", "D"]
        for i in range(80):
            h = teams[i % 4]
            a = teams[(i + 1 + (i // 4) % 3) % 4]
            if h == a:
                a = teams[(teams.index(h) + 1) % 4]
            rows.append({
                "match_id": str(i), "season": "test",
                "date": f"2020-01-{(i % 28) + 1:02d}",
                "home_team": h, "away_team": a,
                "home_goals": (i * 3) % 4, "away_goals": (i * 7) % 3
            })
        df = clean_matches(pd.DataFrame(rows))
        model = fit_attack_defence(df, alpha=0.1)
        lh, la = model.predict_lambda("A", "B")
        self.assertGreater(lh, 0)
        self.assertGreater(la, 0)
        self.assertTrue(assert_probability_integrity(score_matrix(lh, la)))


if __name__ == "__main__":
    unittest.main()
