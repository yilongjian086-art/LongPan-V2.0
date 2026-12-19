import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from provider_adapter_v18 import (
    GitHubRawCommitAdapter, LocalFileAdapter, fetch_validate_archive, validate_payload
)


class ProviderAdapterV18Tests(unittest.TestCase):
    def test_github_source_requires_immutable_commit(self):
        with self.assertRaisesRegex(ValueError, "full 40-character commit SHA"):
            GitHubRawCommitAdapter("owner", "repo", "main", "data/results.csv")
        adapter = GitHubRawCommitAdapter("owner", "repo", "a" * 40, "data/results.csv")
        self.assertIn("/" + "a" * 40 + "/data/results.csv", adapter.url)

    def test_github_source_rejects_path_traversal(self):
        with self.assertRaisesRegex(ValueError, "Unsafe provider path"):
            GitHubRawCommitAdapter("owner", "repo", "a" * 40, "../secrets.csv")

    def test_csv_schema_is_checked_before_archiving(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "fixture.csv"
            source.write_text("date,home_team\n2026-12-01,Arsenal\n", encoding="utf-8")
            adapter = LocalFileAdapter(source, source_name="fixture-provider")
            with self.assertRaisesRegex(ValueError, "away_team"):
                fetch_validate_archive(
                    adapter, root / "archive", snapshot_id="epl-test-001",
                    league="epl", season="2026-27", cutoff="2026-12-01",
                    format="csv", required_columns=("date", "home_team", "away_team")
                )
            self.assertFalse((root / "archive" / "snapshot_manifest.jsonl").exists())

    def test_valid_payload_archives_with_matching_hash_and_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "fixture.csv"
            content = b"date,home_team,away_team\n2026-12-01,Arsenal,Chelsea\n"
            source.write_bytes(content)
            adapter = LocalFileAdapter(source, source_name="fixture-provider")
            record = fetch_validate_archive(
                adapter, root / "archive", snapshot_id="epl-test-002",
                league="epl", season="2026-27", cutoff="2026-12-01",
                format="csv", required_columns=("date", "home_team", "away_team")
            )
            self.assertEqual(record["source_sha256"], hashlib.sha256(content).hexdigest())
            self.assertIn("fixture-provider", record["source_name"])
            archived = root / "archive" / record["relative_path"]
            self.assertEqual(archived.read_bytes(), content)
            manifest = (root / "archive" / "snapshot_manifest.jsonl").read_text()
            self.assertEqual(len(manifest.splitlines()), 1)

    def test_invalid_json_fails_closed(self):
        from provider_adapter_v18 import ProviderPayload
        raw = b"{not-json"
        payload = ProviderPayload(raw, "test", "file:///test", "application/json",
                                  "2026-12-19T00:00:00+00:00", hashlib.sha256(raw).hexdigest())
        with self.assertRaisesRegex(ValueError, "Invalid JSON"):
            validate_payload(payload, format="json")


if __name__ == "__main__":
    unittest.main()
