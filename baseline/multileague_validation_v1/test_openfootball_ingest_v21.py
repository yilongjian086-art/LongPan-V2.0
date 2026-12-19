import json
import unittest

from openfootball_ingest_v21 import (
    IngestionError,
    parse_football_txt,
    parse_openfootball_json,
)


class OpenFootballJsonContractTests(unittest.TestCase):
    def test_parses_finished_match_and_preserves_competition_metadata(self):
        payload = {
            "name": "English Premier League",
            "season": "2025-26",
            "matches": [{
                "date": "2025-08-15",
                "team1": "Liverpool",
                "team2": "Bournemouth",
                "score": {"ft": [4, 2], "ht": [1, 0]},
            }],
        }
        result = parse_openfootball_json(payload, "fallback")
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["competition"], "English Premier League")
        self.assertEqual(result[0]["season"], "2025-26")
        self.assertEqual((result[0]["home_goals"], result[0]["away_goals"]), (4, 2))
        self.assertEqual(result[0]["status"], "finished")

    def test_scheduled_fixture_keeps_null_score(self):
        payload = [{"date": "2025-08-16", "home": "A", "away": "B"}]
        row = parse_openfootball_json(payload, "Cup", "2025")
        self.assertIsNone(row[0]["home_goals"])
        self.assertEqual(row[0]["status"], "scheduled")

    def test_rejects_finished_match_without_score(self):
        payload = [{"date": "2025-08-16", "home": "A", "away": "B", "status": "finished"}]
        with self.assertRaises(IngestionError):
            parse_openfootball_json(payload, "Cup")

    def test_rejects_invalid_score_and_duplicate_teams(self):
        for match in (
            {"date": "2025-08-16", "home": "A", "away": "B", "score": {"ft": [1, -1]}},
            {"date": "2025-08-16", "home": "A", "away": "a", "score": {"ft": [1, 0]}},
        ):
            with self.subTest(match=match), self.assertRaises(IngestionError):
                parse_openfootball_json([match], "Cup")

    def test_rejects_invalid_json(self):
        with self.assertRaises(IngestionError):
            parse_openfootball_json("{not-json}", "Cup")


class FootballTxtContractTests(unittest.TestCase):
    def test_parses_finished_and_scheduled_rows(self):
        source = (
            "date,home_team,away_team,home_goals,away_goals,status\n"
            "2025-08-15,Liverpool,Bournemouth,4,2,finished\n"
            "2025-08-16,Arsenal,Leeds,,,scheduled\n"
        )
        rows = parse_football_txt(source, "Premier League", "2025-26")
        self.assertEqual(len(rows), 2)
        self.assertEqual((rows[0]["home_goals"], rows[0]["away_goals"]), (4, 2))
        self.assertEqual(rows[1]["status"], "scheduled")
        self.assertIsNone(rows[1]["home_goals"])

    def test_rejects_missing_columns_and_partial_score(self):
        with self.assertRaises(IngestionError):
            parse_football_txt("date,home_team,away_team\n2025-01-01,A,B", "Cup")
        source = "date,home_team,away_team,home_goals,away_goals\n2025-01-01,A,B,1,"
        with self.assertRaises(IngestionError):
            parse_football_txt(source, "Cup")

    def test_rejects_invalid_dates(self):
        source = "date,home_team,away_team,home_goals,away_goals\nnot-a-date,A,B,1,0"
        with self.assertRaises(IngestionError):
            parse_football_txt(source, "Cup")


if __name__ == "__main__":
    unittest.main()
