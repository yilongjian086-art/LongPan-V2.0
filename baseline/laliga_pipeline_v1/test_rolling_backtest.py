import unittest
import numpy as np

from longpan_engine import score_matrix
from rolling_backtest import fit_temperature, temperature_matrix, wdl


class RollingCalibrationTests(unittest.TestCase):
    def test_temperature_one_preserves_matrix(self):
        matrix = score_matrix(1.45, 1.10)["matrix"]
        calibrated = temperature_matrix(matrix, 1.0)
        self.assertTrue(np.allclose(matrix, calibrated, atol=1e-12))

    def test_calibrated_matrix_and_wdl_are_normalized(self):
        matrix = score_matrix(1.70, 0.95)["matrix"]
        calibrated = temperature_matrix(matrix, 1.35)
        self.assertAlmostEqual(float(calibrated.sum()), 1.0, places=12)
        self.assertAlmostEqual(float(wdl(calibrated).sum()), 1.0, places=12)
        self.assertTrue(np.all(calibrated >= 0))

    def test_temperature_fit_uses_valid_positive_value(self):
        rows = [
            {"lambda_home": 1.4, "lambda_away": 1.0, "actual_class": 0},
            {"lambda_home": 0.9, "lambda_away": 1.3, "actual_class": 2},
            {"lambda_home": 1.1, "lambda_away": 1.1, "actual_class": 1},
            {"lambda_home": 1.8, "lambda_away": 0.8, "actual_class": 0},
        ] * 10
        temperature, train_loss = fit_temperature(rows)
        self.assertGreater(temperature, 0)
        self.assertTrue(np.isfinite(train_loss))


if __name__ == "__main__":
    unittest.main()
