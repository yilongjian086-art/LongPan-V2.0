import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openfootball_bulk_ingest_v21 import _canonical_json_bytes, build_source_plan, run_bulk_ingest


class OpenFootballBulkIngestV21Tests(unittest.TestCase):
    def test_source_plan_has_expected_113_files(self):
        plan = build_source_plan()
        self.assertEqual(len(plan), 113)
        keys = [(x["competition_id"], x["season"]) for x in plan]
        self.assertEqual(len(keys), len(set(keys)))

    def test_five_leagues_have_twelve_season_files_each(self):
        plan = build_source_plan()
        for comp in ("ENG-PL", "ESP-LL", "GER-BUN", "ITA-SA", "FRA-L1"):
            rows = sorted((x for x in plan if x["competition_id"] == comp), key=lambda x: x["season"])
            self.assertEqual(len(rows), 12)
            self.assertEqual(rows[0]["season"], "2015-16")
            self.assertEqual(rows[-1]["season"], "2026-27")
            self.assertTrue(all(x["format"] == "json" for x in rows))

    def test_cup_and_uefa_coverage_matches_audited_inventory(self):
        plan = build_source_plan()
        counts = {}
        for row in plan:
            counts[row["competition_id"]] = counts.get(row["competition_id"], 0) + 1
        expected = {
            "ENG-FA": 7, "ENG-EFL": 7, "GER-DFB": 8, "ESP-CDR": 5,
            "ITA-CI": 5, "FRA-CDF": 1, "UEFA-UCL": 11,
            "UEFA-UEL": 5, "UEFA-UECL": 4,
        }
        for key, value in expected.items():
            self.assertEqual(counts[key], value)

    def test_all_source_commits_are_pinned(self):
        for row in build_source_plan():
            self.assertEqual(len(row["commit_sha"]), 40)
            self.assertTrue(all(ch in "0123456789abcdef" for ch in row["commit_sha"]))

    def test_raw_and_canonical_output_paths_are_unique(self):
        plan = build_source_plan()
        raw_paths = [
            f"raw/{row['competition_id']}/{row['season']}/{Path(row['path']).name}"
            for row in plan
        ]
        canonical_paths = [
            f"canonical/{row['competition_id']}/{row['season']}.json"
            for row in plan
        ]
        self.assertEqual(len(raw_paths), len(set(raw_paths)))
        self.assertEqual(len(canonical_paths), len(set(canonical_paths)))

    def test_canonical_json_output_is_strictly_parseable(self):
        payload = {"schema_version": "test", "fixtures": []}
        encoded = _canonical_json_bytes(payload)
        self.assertTrue(encoded.endswith(b"\\n"))
        self.assertFalse(encoded.endswith(b"\\\\n"))
        self.assertEqual(json.loads(encoded.decode("utf-8")), payload)

    def test_download_failure_writes_manifest_then_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "bulk-output"
            with patch(
                "openfootball_bulk_ingest_v21._download",
                side_effect=RuntimeError("simulated network failure"),
            ):
                with self.assertRaisesRegex(RuntimeError, "Bulk ingest incomplete"):
                    run_bulk_ingest(output)

            manifest_path = output / "ingestion_manifest.json"
            self.assertTrue(manifest_path.is_file())
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["source_plan_count"], 113)
            self.assertEqual(manifest["completed_count"], 0)
            self.assertEqual(len(manifest["errors"]), 113)
            self.assertTrue(all(row["status"] == "failed" for row in manifest["errors"]))
            self.assertEqual(manifest["entries"], [])
            self.assertIn("no observed_at_utc", manifest["strict_notice"])


if __name__ == "__main__":
    unittest.main()
