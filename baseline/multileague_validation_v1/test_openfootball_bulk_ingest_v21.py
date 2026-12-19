import unittest
from openfootball_bulk_ingest_v21 import build_source_plan

class OpenFootballBulkIngestV21Tests(unittest.TestCase):
    def test_source_plan_has_expected_113_files(self):
        plan=build_source_plan()
        self.assertEqual(len(plan),113)
        keys=[(x["competition_id"],x["season"]) for x in plan]
        self.assertEqual(len(keys),len(set(keys)))
    def test_five_leagues_have_twelve_season_files_each(self):
        plan=build_source_plan()
        for comp in ("ENG-PL","ESP-LL","GER-BUN","ITA-SA","FRA-L1"):
            rows=[x for x in plan if x["competition_id"]==comp]
            self.assertEqual(len(rows),12)
            self.assertEqual(rows[0]["season"],"2015-16")
            self.assertEqual(rows[-1]["season"],"2026-27")
            self.assertTrue(all(x["format"]=="json" for x in rows))
    def test_cup_and_uefa_coverage_matches_audited_inventory(self):
        plan=build_source_plan(); counts={}
        for row in plan: counts[row["competition_id"]]=counts.get(row["competition_id"],0)+1
        expected={"ENG-FA":7,"ENG-EFL":7,"GER-DFB":8,"ESP-CDR":5,"ITA-CI":5,"FRA-CDF":1,"UEFA-UCL":11,"UEFA-UEL":5,"UEFA-UECL":4}
        for key,value in expected.items(): self.assertEqual(counts[key],value)
    def test_all_source_commits_are_pinned(self):
        for row in build_source_plan():
            self.assertEqual(len(row["commit_sha"]),40)
            self.assertTrue(all(ch in "0123456789abcdef" for ch in row["commit_sha"]))

if __name__=="__main__": unittest.main()
