from __future__ import annotations

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from source_snapshot_ingest_v18 import archive_snapshot, read_manifest, sha256_file


class SourceSnapshotIngestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "provider.csv"
        self.source.write_text("date,home,away\n2026-12-20,A,B\n", encoding="utf-8")
        self.archive = self.root / "archive"

    def tearDown(self):
        self.temp.cleanup()

    def archive_one(self, snapshot_id="epl-2026-12-20-a1"):
        return archive_snapshot(
            self.source, self.archive, snapshot_id=snapshot_id,
            league="EPL", season="2026-27", cutoff="2026-12-20",
            source_name="provider.example/results.csv",
            retrieved_at_utc="2026-12-20T12:00:00+00:00",
        )

    def test_archives_bytes_and_provenance_hash(self):
        record = self.archive_one()
        archived = self.archive / record["relative_path"]
        self.assertEqual(archived.read_bytes(), self.source.read_bytes())
        self.assertEqual(record["source_sha256"], sha256_file(self.source))
        self.assertEqual(record["source_sha256"], sha256_file(archived))
        self.assertEqual(read_manifest(self.archive / "snapshot_manifest.jsonl"), [record])

    def test_existing_snapshot_id_is_never_overwritten(self):
        first = self.archive_one()
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.archive_one()
        self.assertEqual(read_manifest(self.archive / "snapshot_manifest.jsonl"), [first])

    def test_concurrent_distinct_snapshots_keep_manifest_records_intact(self):
        def write_snapshot(index):
            return archive_snapshot(
                self.source, self.archive, snapshot_id=f"epl-2026-12-20-{index:02d}",
                league="EPL", season="2026-27", cutoff="2026-12-20",
                source_name="provider.example/results.csv",
                retrieved_at_utc="2026-12-20T12:00:00+00:00",
            )

        with ThreadPoolExecutor(max_workers=8) as pool:
            records = list(pool.map(write_snapshot, range(8)))

        manifest_rows = read_manifest(self.archive / "snapshot_manifest.jsonl")
        self.assertEqual(len(records), 8)
        self.assertEqual({row["snapshot_id"] for row in manifest_rows},
                         {row["snapshot_id"] for row in records})
        self.assertEqual(len({row["snapshot_id"] for row in manifest_rows}), 8)

    def test_invalid_cutoff_is_rejected_before_archive(self):
        with self.assertRaises(ValueError):
            archive_snapshot(
                self.source, self.archive, snapshot_id="epl-invalid-cutoff",
                league="epl", season="2026-27", cutoff="20/12/2026",
                source_name="provider",
            )
        self.assertFalse(self.archive.exists())

    def test_retrieval_timestamp_must_include_timezone(self):
        with self.assertRaisesRegex(ValueError, "timezone offset"):
            archive_snapshot(
                self.source, self.archive, snapshot_id="epl-naive-time",
                league="epl", season="2026-27", cutoff="2026-12-20",
                source_name="provider", retrieved_at_utc="2026-12-20T12:00:00",
            )
        self.assertFalse(self.archive.exists())

    def test_retrieval_timestamp_must_be_utc_not_just_offset_aware(self):
        with self.assertRaisesRegex(ValueError, "UTC"):
            archive_snapshot(
                self.source, self.archive, snapshot_id="epl-non-utc-time",
                league="epl", season="2026-27", cutoff="2026-12-20",
                source_name="provider",
                retrieved_at_utc="2026-12-20T13:00:00+01:00",
            )
        self.assertFalse(self.archive.exists())

    def test_cutoff_must_use_canonical_iso_date(self):
        with self.assertRaisesRegex(ValueError, "canonical YYYY-MM-DD"):
            archive_snapshot(
                self.source, self.archive, snapshot_id="epl-noncanonical-date",
                league="epl", season="2026-27", cutoff="2026-1-2",
                source_name="provider",
            )
        self.assertFalse(self.archive.exists())

    def test_manifest_duplicate_ids_are_rejected(self):
        self.archive_one()
        manifest = self.archive / "snapshot_manifest.jsonl"
        row = json.loads(manifest.read_text(encoding="utf-8"))
        with manifest.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")
        with self.assertRaisesRegex(ValueError, "Duplicate snapshot_id"):
            read_manifest(manifest)


if __name__ == "__main__":
    unittest.main()
