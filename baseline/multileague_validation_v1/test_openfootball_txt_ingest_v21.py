import unittest

from openfootball_txt_ingest_v21 import parse_football_txt


META = dict(
    competition_id="GER-DFB",
    season="2024-25",
    source_snapshot_id="dfb-2024-test",
    source_repository="openfootball/deutschland",
    source_commit_sha="b" * 40,
    source_path="2024-25/cup.txt",
    captured_at_utc="2026-12-19T07:00:00Z",
)


class OpenFootballTxtIngestV21Tests(unittest.TestCase):
    def test_parses_regulation_and_halftime_score(self):
        source = """= DFB Pokal 2024/25
▪ Round 1
  Fri Aug 16 2024
    20:45  SSV Ulm 1846            v Bayern München           0-4 (0-2)
"""
        row = parse_football_txt(source, **META)["fixtures"][0]
        self.assertEqual(row["home_team"], "SSV Ulm 1846")
        self.assertEqual(row["away_team"], "Bayern München")
        self.assertEqual(row["regulation_score"], [0, 4])
        self.assertEqual(row["half_time_score"], [0, 2])
        self.assertEqual(row["score_status"], "regulation")

    def test_accepts_source_format_with_single_space_after_v(self):
        source = """= FA Cup 2024/25
▪ Round 1
  Fri Nov 1 2024
    19:45  Tamworth FC             v Huddersfield Town        1-0 (1-0)
"""
        row = parse_football_txt(source, **META)["fixtures"][0]
        self.assertEqual(row["home_team"], "Tamworth FC")
        self.assertEqual(row["away_team"], "Huddersfield Town")
        self.assertEqual(row["regulation_score"], [1, 0])

    def test_parses_extra_time_and_regulation_when_unambiguous(self):
        source = """= DFB Pokal 2024/25
▪ Round 1
  Fri Aug 16 2024
    18:00  SV Wehen Wiesbaden      v 1. FSV Mainz 05          1-3 a.e.t. (1-1, 1-0)
"""
        row = parse_football_txt(source, **META)["fixtures"][0]
        self.assertEqual(row["extra_time_score"], [1, 3])
        self.assertEqual(row["regulation_score"], [1, 1])
        self.assertEqual(row["half_time_score"], [1, 0])

    def test_parses_penalty_score_separately(self):
        source = """= DFB Pokal 2024/25
▪ Round 1
  Fri Aug 16 2024
    18:00  Würzburger Kickers      v 1899 Hoffenheim          3-5 pen. 2-2 a.e.t. (1-1, 1-1)
"""
        row = parse_football_txt(source, **META)["fixtures"][0]
        self.assertEqual(row["penalties_score"], [3, 5])
        self.assertEqual(row["extra_time_score"], [2, 2])
        self.assertEqual(row["regulation_score"], [1, 1])
        self.assertEqual(row["half_time_score"], [1, 1])

    def test_preserves_date_without_inventing_year_timezone_or_observation_time(self):
        source = """= FA Cup 2024/25
▪ Round 1
  Sat Nov 2 2024
    15:00  Barrow AFC              v Doncaster Rovers         0-1 (0-0)
"""
        row = parse_football_txt(source, **META)["fixtures"][0]
        self.assertEqual(row["kickoff_date_raw"], "Sat Nov 2 2024")
        self.assertIsNone(row["kickoff_local_date"])
        self.assertIsNone(row["kickoff_utc"])
        self.assertIsNone(row["source_provenance"]["observed_at_utc"])
        self.assertFalse(row["pre_match_feature_eligible"])

    def test_rejects_empty_source_and_naive_capture_timestamp(self):
        with self.assertRaises(ValueError):
            parse_football_txt("", **META)
        bad = dict(META)
        bad["captured_at_utc"] = "2026-12-19T07:00:00"
        with self.assertRaises(ValueError):
            parse_football_txt("= Cup\n▪ Round\n  15:00  A FC  v  B FC  1-0", **bad)


if __name__ == "__main__":
    unittest.main()
