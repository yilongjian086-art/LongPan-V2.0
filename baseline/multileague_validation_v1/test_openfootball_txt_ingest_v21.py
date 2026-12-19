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
        self.assertEqual(row["kickoff_local_date"], "2024-11-02")
        self.assertIsNone(row["kickoff_utc"])
        self.assertIsNone(row["source_provenance"]["observed_at_utc"])
        self.assertFalse(row["pre_match_feature_eligible"])


    def test_parses_real_openfootball_score_between_teams_layout(self):
        source = """= Copa del Rey de España 2020/21
▪ Preliminary round
Wed Nov 11
  18:00  AUGC Deportiva Ceuta     0-3  Racing Murcia FC
         CF Rusadir               1-2  CD Rincón
         CD Cardassar             -  AD CF Épila
"""
        result = parse_football_txt(source, **META)
        self.assertEqual(result["fixture_count"], 3)
        first, second, postponed = result["fixtures"]
        self.assertEqual(first["home_team"], "AUGC Deportiva Ceuta")
        self.assertEqual(first["away_team"], "Racing Murcia FC")
        self.assertEqual(first["regulation_score"], [0, 3])
        self.assertEqual(second["regulation_score"], [1, 2])
        self.assertIsNone(postponed["regulation_score"])
        self.assertEqual(postponed["score_status"], "unknown")
        self.assertEqual(postponed["result_status"], "unknown")
        self.assertEqual(postponed["raw_score"], "-")

    def test_parses_real_openfootball_extra_time_and_penalty_layout(self):
        source = """= Copa del Rey 2020/21
▪ Round 1
Tue Dec 15
  19:00  CD Marchamalo            2-3 a.e.t. (1-1, 0-1)  SD Huesca
  20:00  Miengo FC                4-5 pen. 0-0 a.e.t. (0-0)  CD Marchamalo
"""
        rows = parse_football_txt(source, **META)["fixtures"]
        self.assertEqual(rows[0]["extra_time_score"], [2, 3])
        self.assertEqual(rows[0]["regulation_score"], [1, 1])
        self.assertEqual(rows[0]["half_time_score"], [0, 1])
        self.assertEqual(rows[1]["penalties_score"], [4, 5])
        self.assertEqual(rows[1]["extra_time_score"], [0, 0])

    def test_rejects_empty_source_and_naive_capture_timestamp(self):
        with self.assertRaises(ValueError):
            parse_football_txt("", **META)
        bad = dict(META)
        bad["captured_at_utc"] = "2026-12-19T07:00:00"
        with self.assertRaises(ValueError):
            parse_football_txt("= Cup\n▪ Round\n  15:00  A FC  v  B FC  1-0", **bad)


    def test_resolves_yearless_cup_date_from_season_and_checks_weekday(self):
        source = """= FA Cup 2024/25
▪ Round 1
  Sat Nov 2
    15:00  Barrow AFC              v Doncaster Rovers         0-1 (0-0)
"""
        row = parse_football_txt(source, **META)["fixtures"][0]
        self.assertEqual(row["kickoff_local_date"], "2024-11-02")
        self.assertEqual(row["kickoff_date_raw"], "Sat Nov 2")

    def test_preserves_awarded_flag_without_polluting_team_names(self):
        source = """= EFL Cup 2020/21
▪ Round 2
  Tue Sep 22 2020
           Leyton Orient           v Tottenham Hotspur        [awarded]
"""
        row = parse_football_txt(source, **META)["fixtures"][0]
        self.assertEqual(row["home_team"], "Leyton Orient")
        self.assertEqual(row["away_team"], "Tottenham Hotspur")
        self.assertTrue(row["awarded_result"])
        self.assertEqual(row["result_status"], "awarded")
        self.assertIsNone(row["regulation_score"])

    def test_awarded_score_keeps_score_and_marker_separate(self):
        source = """= Copa del Rey 2023/24
▪ Round
  Wed Nov 1 2023
    Arosa SC                  3-0  Granada CF               [awarded]
"""
        row = parse_football_txt(source, **META)["fixtures"][0]
        self.assertEqual(row["home_team"], "Arosa SC")
        self.assertEqual(row["away_team"], "Granada CF")
        self.assertEqual(row["regulation_score"], [3, 0])
        self.assertTrue(row["awarded_result"])
        self.assertEqual(row["result_status"], "awarded")


if __name__ == "__main__":
    unittest.main()
