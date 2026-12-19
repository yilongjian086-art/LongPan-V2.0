import json
import tempfile
import unittest
from pathlib import Path

from historical_feature_builder_v21 import audit_archive


class HistoricalArchiveAuditTests(unittest.TestCase):
    def test_missing_capture_metadata_never_becomes_prematch_feature(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for prefix, expected in (("epl", 380), ("bundesliga", 306)):
                for year in range(2015, 2025):
                    season = f"{year}-{str(year + 1)[-2:]}"
                    matches = [{"round": "Matchday 1", "date": f"{year}-08-01",
                                "time": "15:00", "team1": "Home", "team2": "Away",
                                "score": {"ft": [1, 0]}} for _ in range(expected)]
                    (root / f"{prefix}_{season}.json").write_text(
                        json.dumps({"matches": matches}), encoding="utf-8")
            report = audit_archive(root)
            self.assertEqual(report["season_files_audited"], 20)
            self.assertEqual(report["totals"]["matches"], 6860)
            self.assertFalse(report["strict_gate"]["historical_similarity_backtest_allowed"])
            self.assertEqual(report["totals"]["eligible_timestamped_prematch_feature_rows"], 0)
            for season in report["seasons"]:
                self.assertFalse(season["point_in_time_capture_timestamp"])
                self.assertFalse(season["timezone_for_kickoff"])
                self.assertEqual(season["eligible_timestamped_prematch_feature_rows"], 0)

    def test_symlinked_source_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "target.json"
            target.write_text(json.dumps({"matches": []}), encoding="utf-8")
            (root / "epl_2015-16.json").symlink_to(target)
            report = audit_archive(root)
            self.assertIn("missing_or_unsafe_file:epl_2015-16.json", report["errors"])
            self.assertEqual(report["season_files_audited"], 0)

    def test_scores_are_labels_not_features(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for prefix, expected in (("epl", 380), ("bundesliga", 306)):
                for year in range(2015, 2025):
                    season = f"{year}-{str(year + 1)[-2:]}"
                    (root / f"{prefix}_{season}.json").write_text(
                        json.dumps({"matches": [{"date": f"{year}-08-01",
                            "team1": "A", "team2": "B", "score": {"ft": [2, 1]}}] * expected}),
                        encoding="utf-8")
            report = audit_archive(root)
            self.assertEqual(report["feature_availability"]["historical_outcome"],
                             "available_as_post_match_label_only")
            self.assertFalse(report["strict_gate"]["historical_similarity_backtest_allowed"])


if __name__ == "__main__":
    unittest.main()
