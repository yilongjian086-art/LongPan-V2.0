import unittest
import numpy as np

from longpan_engine import score_matrix
from dixon_coles_compare import dixon_coles_matrix
from rolling_backtest import wdl


class DixonColesTests(unittest.TestCase):
    def test_zero_rho_matches_independent_poisson(self):
        base = score_matrix(1.4, 1.1)["matrix"]
        corrected = dixon_coles_matrix(1.4, 1.1, 0.0)
        self.assertTrue(np.allclose(base, corrected, atol=1e-12))

    def test_corrected_matrix_and_wdl_are_normalized(self):
        corrected = dixon_coles_matrix(1.6, 1.0, -0.06)
        self.assertAlmostEqual(float(corrected.sum()), 1.0, places=12)
        self.assertAlmostEqual(float(wdl(corrected).sum()), 1.0, places=12)
        self.assertTrue(np.all(corrected >= 0))

    def test_invalid_correction_factor_rejected(self):
        with self.assertRaises(ValueError):
            dixon_coles_matrix(5.0, 5.0, 0.1)


if __name__ == "__main__":
    unittest.main()
