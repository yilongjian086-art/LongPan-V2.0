import json
import tempfile
import unittest
from pathlib import Path

from openfootball_quality_batch_v21 import audit_canonical_file, to_audit_record


def fixture(**overrides):
    item = {
        "fixture_id": "of:abc123",
        "competition_id": "ENG-PL",
        "season": "2024-25",
        "kickoff_local_date": "2024-08-16",
        "home_team": "Manchester United",
        "away_team": "Fulham",
        "half_time_score": [0, 0],
        "full_time_score": [1, 0],
        "extra_time_score": None,
        "penalties_score": None,
        "result_status": "finished",
        "source_provenance": {
            "captured_at_utc": "2026-12-19T09:00:00+00:00",
            "observed_at_utc": None,
        },
        "pre_match_feature_eligible": False,
    }
    item.update(overrides)
    return item


class OpenFootballQualityBatchTests(unittest.TestCase):
    def test_finished_maps_to_played_and_full_time_maps_to_regulation(self):
        row = to_audit_record(fixture())
        self.assertEqual(row["result_status"], "played")
        self.assertEqual(row["regulation_score"], [1, 0])

    def test_capture_timestamp_never_becomes_observed_at(self):
        row = to_audit_record(fixture())
        self.assertIsNone(row["observed_at_utc"])

    def test_unplayed_placeholder_is_not_promoted_to_score(self):
        row = to_audit_record(fixture(full_time_score=None, result_status="unknown"))
        self.assertIsNone(row["regulation_score"])
        self.assertEqual(row["result_status"], "unknown")

    def test_file_audit_report_distinguishes_outcome_labels_from_features(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.json"
            output = root / "out" / "audit.json"
            source.write_text(json.dumps({
                "competition_id": "ENG-PL",
                "season": "2024-25",
                "source_format": "openfootball_json",
                "source_snapshot_id": "snapshot-1",
                "captured_at_utc": "2026-12-19T09:00:00Z",
                "fixtures": [fixture()],
            }), encoding="utf-8")
            report = audit_canonical_file(
                source, output, competition_id="ENG-PL", season="2024-25"
            )
            self.assertEqual(report["clean_rows"], 1)
            self.assertEqual(report["pre_match_feature_eligible_rows"], 0)
            self.assertIn("outcome-label eligible only", report["point_in_time_notice"])
            self.assertTrue(output.is_file())

    def test_competition_season_mismatch_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.json"
            source.write_text(json.dumps({
                "competition_id": "GER-BUN", "season": "2024-25", "fixtures": []
            }), encoding="utf-8")
            with self.assertRaises(ValueError):
                audit_canonical_file(
                    source, root / "out.json", competition_id="ENG-PL", season="2024-25"
                )


if __name__ == "__main__":
    unittest.main()
