import json
import unittest

from openfootball_ingest_v21 import parse_football_json


BASE = {
    "name": "Premier League 2015/16",
    "matches": [
        {
            "round": "Matchday 1",
            "date": "2015-08-08",
            "time": "15:00",
            "team1": "Arsenal",
            "team2": "West Ham United",
            "score": {"ht": [0, 1], "ft": [0, 2]},
        },
        {
            "round": "Matchday 2",
            "date": "2015-08-15",
            "team1": "Crystal Palace",
            "team2": "Arsenal",
            "score": {},
        },
    ],
}


def parse(payload=BASE, captured="2026-12-19T07:00:00Z"):
    return parse_football_json(
        payload,
        competition_id="ENG-PL",
        season="2015-16",
        source_snapshot_id="of-epl-2015-test",
        source_repository="openfootball/football.json",
        source_commit_sha="a" * 40,
        source_path="2015-16/en.1.json",
        captured_at_utc=captured,
    )


class OpenFootballIngestV21Tests(unittest.TestCase):
    def test_parses_fixture_identity_and_scores(self):
        result = parse()
        self.assertEqual(result["fixture_count"], 2)
        first = result["fixtures"][0]
        self.assertEqual(first["home_team"], "Arsenal")
        self.assertEqual(first["away_team"], "West Ham United")
        self.assertEqual(first["half_time_score"], [0, 1])
        self.assertEqual(first["full_time_score"], [0, 2])
        self.assertEqual(first["result_status"], "finished")

    def test_scheduled_fixture_has_no_fabricated_score(self):
        second = parse()["fixtures"][1]
        self.assertIsNone(second["full_time_score"])
        self.assertEqual(second["result_status"], "unknown")

    def test_capture_time_is_not_observation_time_or_kickoff_utc(self):
        first = parse()["fixtures"][0]
        self.assertEqual(first["source_provenance"]["captured_at_utc"], "2026-12-19T07:00:00+00:00")
        self.assertIsNone(first["source_provenance"]["observed_at_utc"])
        self.assertIsNone(first["kickoff_utc"])
        self.assertFalse(first["pre_match_feature_eligible"])

    def test_rejects_naive_or_non_utc_capture_timestamp(self):
        with self.assertRaises(ValueError):
            parse(captured="2026-12-19T07:00:00")
        with self.assertRaises(ValueError):
            parse(captured="2026-12-19T09:00:00+02:00")


    def test_zero_array_placeholder_is_unknown_not_a_0_0_result(self):
        payload = {
            "name": "Premier League 2025/26",
            "matches": [{
                "round": "Matchday 2", "date": "2025-08-16",
                "team1": "Aston Villa FC", "team2": "Newcastle United FC",
                "score": [0, 0],
            }],
        }
        row = parse(payload)["fixtures"][0]
        self.assertIsNone(row["full_time_score"])
        self.assertIsNone(row["half_time_score"])
        self.assertEqual(row["result_status"], "unknown")

    def test_nonzero_legacy_score_array_is_quarantined(self):
        payload = {
            "name": "Premier League",
            "matches": [{
                "date": "2025-08-16", "team1": "A FC",
                "team2": "B FC", "score": [2, 1],
            }],
        }
        with self.assertRaisesRegex(ValueError, "unsupported legacy array"):
            parse(payload)

    def test_rejects_malformed_score(self):
        bad = json.loads(json.dumps(BASE))
        bad["matches"][0]["score"]["ft"] = [1, -1]
        with self.assertRaises(ValueError):
            parse(bad)

    def test_rejects_duplicate_fixture_identity(self):
        bad = json.loads(json.dumps(BASE))
        bad["matches"].append(dict(bad["matches"][0]))
        with self.assertRaises(ValueError):
            parse(bad)

    def test_rejects_missing_team_identity(self):
        bad = json.loads(json.dumps(BASE))
        bad["matches"][0]["team1"] = ""
        with self.assertRaises(ValueError):
            parse(bad)


if __name__ == "__main__":
    unittest.main()
