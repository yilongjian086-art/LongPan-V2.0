import unittest

import numpy as np
import pandas as pd

from diagnose_elo_stability_v171 import safe_correlation, split_latest_training_season


class EloStabilityDiagnosticTests(unittest.TestCase):
    def test_latest_training_season_is_excluded_from_diagnostic_fit(self):
        frame = pd.DataFrame({
            "season": ["2018-19", "2018-19", "2019-20", "2019-20", "2020-21"],
            "value": [1, 2, 3, 4, 5],
        })
        fit, holdout, heldout_season = split_latest_training_season(
            frame, ["2018-19", "2019-20", "2020-21"]
        )
        self.assertEqual(heldout_season, "2020-21")
        self.assertEqual(set(fit.season), {"2018-19", "2019-20"})
        self.assertEqual(set(holdout.season), {"2020-21"})
        self.assertLess(fit.season.max(), heldout_season)

    def test_split_rejects_single_training_season(self):
        frame = pd.DataFrame({"season": ["2020-21"], "value": [1]})
        with self.assertRaises(ValueError):
            split_latest_training_season(frame, ["2020-21"])

    def test_safe_correlation_detects_linear_relationship(self):
        x = np.arange(10, dtype=float)
        y = 2.0 * x + 1.0
        self.assertAlmostEqual(safe_correlation(x, y, "pearson"), 1.0, places=10)
        self.assertAlmostEqual(safe_correlation(x, y, "spearman"), 1.0, places=10)

    def test_safe_correlation_returns_nan_for_constant_feature(self):
        self.assertTrue(np.isnan(safe_correlation(np.ones(5), np.arange(5))))


if __name__ == "__main__":
    unittest.main()
