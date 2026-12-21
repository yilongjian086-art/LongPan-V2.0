import csv,json,tempfile,unittest
from pathlib import Path
from paired_archive_comparison_v21 import PairingError,aliases_from,load_v16,load_v21,compare

class TestPairedArchive(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory(); self.p=Path(self.t.name)
  (self.p/"a.csv").write_text("league,raw_name,canonical_name\nepl,Arsenal FC,Arsenal\n",encoding="utf-8")
  with (self.p/"v16.csv").open("w",newline="",encoding="utf-8") as f:
   w=csv.DictWriter(f,fieldnames=["league","season","date","home_team","away_team","actual_score","actual_class","p_home_win","p_draw","p_away_win","actual_score_probability"])
   w.writeheader(); w.writerow(dict(league="epl",season="2024-25",date="2024-08-10",home_team="Arsenal",away_team="Wolves",actual_score="2-0",actual_class=0,p_home_win=.6,p_draw=.2,p_away_win=.2,actual_score_probability=.12))
  m=[[.1,.1,.05],[.2,.15,.05],[.2,.1,.05]]
  self.data={"folds":[{"fold_id":"epl_2024-25","forecasts":[dict(fixture_id="x",kickoff_at="2024-08-10T15:00:00+00:00",home_team="Arsenal FC",away_team="Wolves",actual_home_goals=2,actual_away_goals=0,score_matrix=m)]}]}
  (self.p/"v21.json").write_text(json.dumps(self.data),encoding="utf-8")
 def tearDown(self): self.t.cleanup()
 def inputs(self):
  a=aliases_from(self.p/"a.csv")
  return load_v16(self.p/"v16.csv",a),load_v21([self.p/"v21.json"],a)
 def test_alias_pair_and_metrics(self):
  b,c=self.inputs(); r=compare(b,c,bootstrap=30)
  self.assertEqual(r["n_paired"],1); self.assertIn("wdl_log_loss",r["metrics"]["overall"])
 def test_actual_score_mismatch_fails(self):
  self.data["folds"][0]["forecasts"][0]["actual_home_goals"]=1
  (self.p/"v21.json").write_text(json.dumps(self.data))
  b,c=self.inputs()
  with self.assertRaises(PairingError): compare(b,c,bootstrap=10)
 def test_no_overlap_fails(self):
  self.data["folds"][0]["forecasts"][0]["away_team"]="Other"
  (self.p/"v21.json").write_text(json.dumps(self.data))
  b,c=self.inputs()
  with self.assertRaises(PairingError): compare(b,c,bootstrap=10)
if __name__=="__main__": unittest.main()
