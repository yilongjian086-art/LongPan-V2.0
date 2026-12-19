from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from source_snapshot_ingest_v18 import archive_snapshot, verify_archive


class SnapshotArchiveVerificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "source.csv"
        self.source.write_text("date,home,away\n2026-12-20,A,B\n", encoding="utf-8")
        self.archive = self.root / "archive"
        archive_snapshot(
            self.source, self.archive, snapshot_id="epl-verify-001",
            league="EPL", season="2026-27", cutoff="2026-12-20",
            source_name="fixture-provider",
        )
        self.manifest = self.archive / "snapshot_manifest.jsonl"

    def tearDown(self):
        self.temp.cleanup()

    def test_valid_archive_passes(self):
        result = verify_archive(self.archive)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["snapshots_checked"], 1)

    def test_missing_manifest_fails_closed(self):
        self.manifest.unlink()
        with self.assertRaisesRegex(FileNotFoundError, "Archive manifest is missing"):
            verify_archive(self.archive)

    def test_empty_manifest_fails_closed(self):
        self.manifest.write_text("", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "manifest is empty"):
            verify_archive(self.archive)

    def test_symlink_manifest_fails_closed(self):
        external_manifest = self.root / "external-manifest.jsonl"
        external_manifest.write_text(self.manifest.read_text(encoding="utf-8"), encoding="utf-8")
        self.manifest.unlink()
        self.manifest.symlink_to(external_manifest)
        with self.assertRaisesRegex(ValueError, "must not be a symlink"):
            verify_archive(self.archive)

    def test_symlink_snapshots_directory_fails_closed(self):
        external_snapshots = self.root / "external-snapshots"
        (self.archive / "snapshots").rename(external_snapshots)
        (self.archive / "snapshots").symlink_to(external_snapshots, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "Snapshots directory must not be a symlink"):
            verify_archive(self.archive)

    def test_tampered_snapshot_fails_hash_check(self):
        row = json.loads(self.manifest.read_text(encoding="utf-8"))
        target = self.archive / row["relative_path"]
        target.write_text("tampered", encoding="utf-8")
        with self.assertRaisesRegex(IOError, "SHA-256 mismatch"):
            verify_archive(self.archive)

    def test_missing_snapshot_fails_closed(self):
        row = json.loads(self.manifest.read_text(encoding="utf-8"))
        (self.archive / row["relative_path"]).unlink()
        with self.assertRaises(FileNotFoundError):
            verify_archive(self.archive)

    def test_unmanifested_snapshot_file_is_rejected(self):
        # Keep the directory itself valid so this test isolates the stray-file check.
        registered_snapshot_dir = self.archive / "snapshots" / "epl-verify-001"
        (registered_snapshot_dir / "unexpected.csv").write_text("untracked", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Unmanifested snapshot file"):
            verify_archive(self.archive)

    def test_empty_orphan_snapshot_directory_is_rejected(self):
        (self.archive / "snapshots" / "orphan-empty").mkdir()
        with self.assertRaisesRegex(ValueError, "Unmanifested snapshot directory"):
            verify_archive(self.archive)

    def test_untracked_symlink_is_rejected(self):
        registered_snapshot_dir = self.archive / "snapshots" / "epl-verify-001"
        link = registered_snapshot_dir / "external-link.csv"
        link.symlink_to(self.source)
        with self.assertRaisesRegex(ValueError, "Untracked symlink"):
            verify_archive(self.archive)

    def test_manifest_path_must_match_snapshot_id(self):
        row = json.loads(self.manifest.read_text(encoding="utf-8"))
        row["relative_path"] = "snapshots/other-id/source.csv"
        self.manifest.write_text(json.dumps(row) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "does not match snapshot_id"):
            verify_archive(self.archive)

    def test_path_traversal_in_manifest_is_rejected(self):
        row = json.loads(self.manifest.read_text(encoding="utf-8"))
        row["relative_path"] = "../outside.csv"
        self.manifest.write_text(json.dumps(row) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unsafe relative_path"):
            verify_archive(self.archive)


if __name__ == "__main__":
    unittest.main()
