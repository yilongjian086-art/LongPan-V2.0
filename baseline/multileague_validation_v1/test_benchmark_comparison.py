import unittest

import numpy as np
import pandas as pd

from benchmark_comparison import build_comparison, paired_bootstrap_ci, per_match_losses


class BenchmarkComparisonTests(unittest.TestCase):
    def test_per_match_losses_are_finite(self):
        p = np.array([[0.6, 0.2, 0.2], [0.2, 0.5, 0.3]])
        ll, brier = per_match_losses(p, np.array([0, 1]))
        self.assertTrue(np.isfinite(ll).all())
        self.assertTrue(np.isfinite(brier).all())

    def test_paired_bootstrap_is_reproducible(self):
        model = np.array([0.2, 0.3, 0.4, 0.5])
        baseline = np.array([0.3, 0.4, 0.5, 0.6])
        a = paired_bootstrap_ci(model, baseline, seed=7, replicates=1000)
        b = paired_bootstrap_ci(model, baseline, seed=7, replicates=1000)
        self.assertEqual(a, b)
        self.assertAlmostEqual(a[0], -0.1)

    def test_comparison_includes_overall_league_and_season_rows(self):
        rows = []
        for league in ["epl", "bundesliga"]:
            for season in ["2019-20", "2020-21"]:
                for outcome in [0, 1, 2]:
                    rows.append({
                        "league": league,
                        "season": season,
                        "actual_class": outcome,
                        "p_home_win": 0.8 if outcome == 0 else 0.1,
                        "p_draw": 0.8 if outcome == 1 else 0.1,
                        "p_away_win": 0.8 if outcome == 2 else 0.1,
                        "baseline_p_home_win": 1/3,
                        "baseline_p_draw": 1/3,
                        "baseline_p_away_win": 1/3,
                    })
        result = build_comparison(pd.DataFrame(rows))
        self.assertEqual(len(result), 7)
        self.assertEqual(result.iloc[0]["scope_type"], "overall")
        self.assertEqual(int(result.iloc[0]["matches"]), 12)

    def test_missing_baseline_columns_fail_loudly(self):
        with self.assertRaises(ValueError):
            build_comparison(pd.DataFrame({"league": ["epl"]}))


if __name__ == "__main__":
    unittest.main()
