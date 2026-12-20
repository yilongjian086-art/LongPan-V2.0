import json, tempfile, unittest
from pathlib import Path
from paired_forecast_comparison_v21 import compare, CompareError

def row(fid, league="EPL", season="2020-21", score=(1,0), matrix=None):
    if matrix is None: matrix=[[.25,.25],[.25,.25]]
    return {"fixture_id":fid,"league":league,"season":season,"actual":list(score),"matrix":matrix}

class PairedComparisonTests(unittest.TestCase):
    def test_same_fixture_scores_and_delta(self):
        base={"m1":row("m1",matrix=[[.2,.3],[.3,.2]])}
        cand={"m1":row("m1",matrix=[[.4,.1],[.1,.4]])}
        out=compare(base,cand,bootstrap=100)
        self.assertEqual(out["n_fixtures"],1)
        self.assertEqual(out["metrics"]["wdl_log_loss"]["n"],1)
        self.assertGreater(out["metrics"]["wdl_log_loss"]["baseline_minus_challenger"],0)

    def test_fixture_mismatch_rejected(self):
        with self.assertRaisesRegex(CompareError,"fixture_set_mismatch"):
            compare({"a":row("a")},{"b":row("b")},bootstrap=10)

    def test_actual_score_mismatch_rejected(self):
        with self.assertRaisesRegex(CompareError,"actual_score_mismatch"):
            compare({"a":row("a",score=(1,0))},{"a":row("a",score=(0,1))},bootstrap=10)

    def test_matrix_not_normalized_rejected(self):
        with self.assertRaisesRegex(CompareError,"matrix_not_normalized"):
            compare({"a":row("a",matrix=[[.1,.1],[.1,.1]])},{"a":row("a")},bootstrap=10)

if __name__=="__main__": unittest.main()
