import unittest

import numpy as np
import pandas as pd

from diagnose_policy_beta_stability_v176 import (
    build_expanding_windows,
    count_sign_switches,
    safe_correlation,
    validate_training_only,
)


class PolicyBetaStabilityV176Tests(unittest.TestCase):
    def test_expanding_windows_cover_through_2025_26_only(self):
        seasons = [
            "2015-16", "2016-17", "2017-18", "2018-19", "2019-20",
            "2020-21", "2021-22", "2022-23", "2023-24", "2024-25", "2025-26",
        ]
        windows = build_expanding_windows(seasons)
        self.assertEqual(len(windows), 9)
        self.assertEqual(windows[0], seasons[:3])
        self.assertEqual(windows[-1], seasons)
        self.assertTrue(all("2026-27" not in window for window in windows))

    def test_training_only_guard_rejects_2026_27(self):
        frame = pd.DataFrame({
            "season": ["2025-26", "2026-27"],
            "match_id": ["a", "b"],
        })
        with self.assertRaises(AssertionError):
            validate_training_only(frame)

    def test_training_only_guard_accepts_through_2025_26(self):
        frame = pd.DataFrame({
            "season": ["2024-25", "2025-26"],
            "match_id": ["a", "b"],
        })
        validate_training_only(frame)

    def test_sign_switch_count_ignores_zero_values(self):
        self.assertEqual(count_sign_switches([0.1, 0.2, -0.1, 0.0, -0.2, 0.3]), 2)

    def test_safe_correlation_returns_nan_for_constant_input(self):
        value = safe_correlation([1, 1, 1], [2, 3, 4], "pearson")
        self.assertTrue(np.isnan(value))


if __name__ == "__main__":
    unittest.main()
