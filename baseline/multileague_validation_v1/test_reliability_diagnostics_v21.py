import unittest
from reliability_diagnostics_v21 import ReliabilityError,reliability_report
DATA=[{"probabilities":[.8,.1,.1],"actual_class":0},{"probabilities":[.7,.2,.1],"actual_class":0},{"probabilities":[.1,.8,.1],"actual_class":1},{"probabilities":[.2,.2,.6],"actual_class":2}]
class T(unittest.TestCase):
 def test_shape(self):
  r=reliability_report(DATA,5); self.assertEqual(r["n"],4); self.assertEqual(len(r["classwise_bins"]["H"]),5)
 def test_perfect_top_ece(self):
  d=[{"probabilities":[1,0,0],"actual_class":0},{"probabilities":[0,1,0],"actual_class":1}]
  self.assertEqual(reliability_report(d)["top_label_ece"],0)
 def test_empty(self):
  with self.assertRaisesRegex(ReliabilityError,"at least one"): reliability_report([])
 def test_bad_bins(self):
  with self.assertRaisesRegex(ReliabilityError,"between 2 and 100"): reliability_report(DATA,1)
 def test_sum(self):
  with self.assertRaisesRegex(ReliabilityError,"sum to 1.0"): reliability_report([{"probabilities":[.4,.4,.4],"actual_class":0}])
 def test_class(self):
  with self.assertRaisesRegex(ReliabilityError,"actual_class"): reliability_report([{"probabilities":[.5,.3,.2],"actual_class":3}])
 def test_probability(self):
  with self.assertRaisesRegex(ReliabilityError,"values in"): reliability_report([{"probabilities":[1.1,0,-.1],"actual_class":0}])
if __name__=="__main__": unittest.main()
