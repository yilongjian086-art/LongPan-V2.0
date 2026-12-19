import json
import tempfile
import unittest
from pathlib import Path

from historical_match_quality_audit_v21 import (
    audit_records, canonical_json_sha256, _is_utc_timestamp, main,
)


def row(**overrides):
    record = {
        "fixture_id": "fx-1",
        "competition_id": "ENG-PL",
        "season": "2024-25",
        "kickoff_local_date": "2024-08-16",
        "home_team": "Manchester United",
        "away_team": "Fulham",
        "result_status": "played",
        "half_time_score": [0, 0],
        "regulation_score": [1, 0],
        "extra_time_score": None,
        "penalties_score": None,
        "observed_at_utc": None,
    }
    record.update(overrides)
    return record


class QualityAuditTests(unittest.TestCase):
    def audit(self, rows):
        return audit_records(rows, competition_id="ENG-PL", season="2024-25")

    def test_clean(self):
        result = self.audit([row()])
        self.assertEqual(result["clean_rows"], 1)
        self.assertEqual(result["training_eligible_fixture_ids"], ["fx-1"])

    def test_missing_score_quarantined(self):
        result = self.audit([row(regulation_score=None)])
        self.assertIn("played_without_regulation_score", result["rows"][0]["issues"])
        self.assertEqual(result["training_eligible_fixture_ids"], [])

    def test_duplicate_id(self):
        result = self.audit([row(), row(kickoff_local_date="2024-08-17")])
        self.assertEqual(result["quarantined_rows"], 2)

    def test_duplicate_identity_is_home_away_order_independent(self):
        result = self.audit([
            row(),
            row(fixture_id="fx-2", home_team="Fulham", away_team="Manchester United"),
        ])
        self.assertEqual(result["duplicate_fixture_identity_count"], 1)
        self.assertEqual(result["quarantined_rows"], 2)

    def test_bad_calendar_date_and_team(self):
        result = self.audit([row(kickoff_local_date="2024-99-99", home_team="")])
        self.assertIn("invalid_local_date", result["rows"][0]["issues"])
        self.assertIn("invalid_home_team_name", result["rows"][0]["issues"])

    def test_season_window_is_warning_not_quarantine(self):
        result = self.audit([row(kickoff_local_date="2025-07-02")])
        self.assertEqual(result["clean_rows"], 1)
        self.assertIn("date_outside_generic_season_window", result["rows"][0]["warnings"])

    def test_competition_and_season_mismatch(self):
        result = self.audit([row(competition_id="GER-BUN", season="2023-24")])
        self.assertIn("competition_mismatch", result["rows"][0]["issues"])
        self.assertIn("season_mismatch", result["rows"][0]["issues"])

    def test_penalty_score_not_merged(self):
        result = self.audit([row(penalties_score=[4, 3])])
        self.assertIn("penalties_without_extra_time_score", result["rows"][0]["issues"])

    def test_invalid_score_and_scheduled_score(self):
        result = self.audit([
            row(regulation_score=[1, -1]),
            row(fixture_id="fx-2", result_status="scheduled", regulation_score=[0, 0]),
        ])
        self.assertIn("invalid_regulation_score", result["rows"][0]["issues"])
        self.assertIn("score_on_non_final_status", result["rows"][1]["issues"])

    def test_timestamp_requires_valid_explicit_utc(self):
        self.assertTrue(_is_utc_timestamp("2024-08-16T12:00:00Z"))
        self.assertTrue(_is_utc_timestamp("2024-08-16T12:00:00+00:00"))
        self.assertFalse(_is_utc_timestamp("2024-08-16T12:00:00+01:00"))
        self.assertFalse(_is_utc_timestamp("2024-99-99T12:00:00Z"))
        result = self.audit([row(observed_at_utc="2024-08-16T12:00:00+01:00")])
        self.assertIn("observed_at_not_valid_utc_timestamp", result["rows"][0]["issues"])

    def test_boolean_is_not_a_score(self):
        result = self.audit([row(regulation_score=[True, 0])])
        self.assertIn("invalid_regulation_score", result["rows"][0]["issues"])

    def test_stable_hash(self):
        self.assertEqual(canonical_json_sha256([row()]), canonical_json_sha256([row()]))

    def test_cli_writes_machine_readable_report(self):
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "input.json"
            output_path = Path(directory) / "audit.json"
            input_path.write_text(json.dumps([row()]), encoding="utf-8")
            main([
                "--input", str(input_path),
                "--competition-id", "ENG-PL",
                "--season", "2024-25",
                "--output", str(output_path),
            ])
            report = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(report["clean_rows"], 1)
            self.assertEqual(report["training_eligible_fixture_ids"], ["fx-1"])


if __name__ == "__main__":
    unittest.main()
