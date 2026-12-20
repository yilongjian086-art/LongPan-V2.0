import math, unittest
from review_metrics_v21 import ReviewMetricError, evaluate_forecasts, score_forecast

def rec(fid="g1", score=(1,0), issued="2026-01-01T12:00:00Z"):
    return {"fixture_id":fid,"forecast_at":issued,"kickoff_at":"2026-01-01T18:00:00Z",
            "actual_home_goals":score[0],"actual_away_goals":score[1],
            "score_matrix":[[0.10,0.15],[0.55,0.20]]}

class MetricsTests(unittest.TestCase):
    def test_wdl_derived_from_matrix(self):
        x=score_forecast(rec())
        self.assertEqual(x["wdl_probabilities"],{"H":0.55,"D":0.20,"A":0.25})
        self.assertTrue(x["wdl_correct"])
    def test_exact_score_loss(self):
        self.assertAlmostEqual(score_forecast(rec())["exact_score_log_loss"],-math.log(0.55))
    def test_aggregate(self):
        x=evaluate_forecasts([rec(),rec("g2",(0,1))])
        self.assertEqual(x["n"],2); self.assertEqual(len(x["per_match"]),2)
        self.assertAlmostEqual(x["wdl_accuracy"],0.5)
    def test_duplicate_rejected(self):
        with self.assertRaisesRegex(ReviewMetricError,"duplicate fixture_id"): evaluate_forecasts([rec(),rec()])
    def test_forecast_must_precede_kickoff(self):
        with self.assertRaisesRegex(ReviewMetricError,"strictly before kickoff"): score_forecast(rec(issued="2026-01-01T19:00:00Z"))
    def test_timezone_required(self):
        with self.assertRaisesRegex(ReviewMetricError,"explicit timezone"): score_forecast(rec(issued="2026-01-01T12:00:00"))
    def test_matrix_sum(self):
        x=rec(); x["score_matrix"]=[[.2,.2],[.2,.2]]
        with self.assertRaisesRegex(ReviewMetricError,"sum to 1.0"): score_forecast(x)
    def test_rectangular(self):
        x=rec(); x["score_matrix"]=[[.5,.5],[0]]
        with self.assertRaisesRegex(ReviewMetricError,"rectangular"): score_forecast(x)
    def test_actual_outside_matrix(self):
        with self.assertRaisesRegex(ReviewMetricError,"outside score_matrix"): score_forecast(rec(score=(2,0)))
    def test_negative_score(self):
        with self.assertRaisesRegex(ReviewMetricError,"non-negative integer"): score_forecast(rec(score=(-1,0)))
    def test_empty_input(self):
        with self.assertRaisesRegex(ReviewMetricError,"at least one"): evaluate_forecasts([])
if __name__=="__main__": unittest.main()
