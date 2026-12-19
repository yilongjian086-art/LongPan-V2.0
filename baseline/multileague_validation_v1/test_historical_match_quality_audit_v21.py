import unittest
from historical_match_quality_audit_v21 import audit_records, canonical_json_sha256

def row(**kw):
    r={"fixture_id":"fx-1","competition_id":"ENG-PL","season":"2024-25","kickoff_local_date":"2024-08-16","home_team":"Manchester United","away_team":"Fulham","result_status":"played","half_time_score":[0,0],"regulation_score":[1,0],"extra_time_score":None,"penalties_score":None,"observed_at_utc":None}
    r.update(kw); return r

class QualityAuditTests(unittest.TestCase):
    def audit(self, rows): return audit_records(rows,competition_id="ENG-PL",season="2024-25")
    def test_clean(self):
        x=self.audit([row()]); self.assertEqual(x["clean_rows"],1); self.assertEqual(x["training_eligible_fixture_ids"],["fx-1"])
    def test_missing_score_quarantined(self):
        x=self.audit([row(regulation_score=None)]); self.assertIn("played_without_regulation_score",x["rows"][0]["issues"]); self.assertEqual(x["training_eligible_fixture_ids"],[])
    def test_duplicate_id(self):
        x=self.audit([row(),row(kickoff_local_date="2024-08-17")]); self.assertEqual(x["quarantined_rows"],2)
    def test_duplicate_identity(self):
        x=self.audit([row(),row(fixture_id="fx-2")]); self.assertEqual(x["duplicate_fixture_identity_count"],1)
    def test_bad_date_and_team(self):
        x=self.audit([row(kickoff_local_date="2024-99-99",home_team="")]); self.assertIn("invalid_local_date",x["rows"][0]["issues"]); self.assertIn("invalid_home_team_name",x["rows"][0]["issues"])
    def test_competition_season_mismatch(self):
        x=self.audit([row(competition_id="GER-BUN",season="2023-24")]); self.assertIn("competition_mismatch",x["rows"][0]["issues"])
    def test_penalty_score_not_merged(self):
        x=self.audit([row(penalties_score=[4,3])]); self.assertIn("penalties_without_extra_time_score",x["rows"][0]["issues"])
    def test_invalid_score_and_scheduled_score(self):
        x=self.audit([row(regulation_score=[1,-1]),row(fixture_id="fx-2",result_status="scheduled",regulation_score=[0,0])]); self.assertIn("invalid_regulation_score",x["rows"][0]["issues"]); self.assertIn("score_on_non_final_status",x["rows"][1]["issues"])
    def test_timestamp_must_be_utc_z(self):
        x=self.audit([row(observed_at_utc="2024-08-16T12:00:00+01:00")]); self.assertIn("observed_at_not_utc_z",x["rows"][0]["issues"])
    def test_stable_hash(self): self.assertEqual(canonical_json_sha256([row()]),canonical_json_sha256([row()]))

if __name__=="__main__": unittest.main()
