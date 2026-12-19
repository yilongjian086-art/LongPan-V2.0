import os
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from provider_adapter_v18 import LocalFileAdapter
from ingest_open_matchday_v18 import ingest_open_matchday


class IngestOpenMatchdayV18Tests(unittest.TestCase):
    def test_rejects_season_label_not_supported_by_pinned_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.csv"
            source.write_text(
                "gw,date,home,away,ft_home,ft_away,ft_result,source\n"
                "1,2026-08-21,Arsenal,Coventry,3,0,H,fixturedl\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "supports season 2026-27 only"):
                ingest_open_matchday(
                    LocalFileAdapter(source, source_name="local-fixture"),
                    league="epl", season="2025-26", cutoff="2026-12-18",
                    snapshot_id="epl-wrong-season", archive_root=root / "archive",
                    canonical_output=root / "canonical.csv",
                )

    def test_end_to_end_fixture_ingestion_archives_and_writes_canonical_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.csv"
            source.write_text(
                "gw,date,home,away,ft_home,ft_away,ft_result,source\n"
                "1,2026-08-21,Arsenal,Coventry,3,0,H,fixturedl\n"
                "2,2026-12-20,Spurs,Newcastle,1,1,D,fixturedl\n",
                encoding="utf-8",
            )
            output = root / "canonical" / "epl_2026-27.csv"
            result = ingest_open_matchday(
                LocalFileAdapter(source, source_name="local-fixture"),
                league="epl", season="2026-27", cutoff="2026-12-18",
                snapshot_id="epl-stage4-001", archive_root=root / "archive",
                canonical_output=output,
            )
            self.assertEqual(result["canonical_rows"], 1)
            self.assertEqual(result["excluded_after_cutoff"], 1)
            self.assertEqual(result["archive_integrity"]["status"], "PASS")
            self.assertEqual(result["archive_integrity"]["snapshots_checked"], 1)
            self.assertTrue(output.is_file())
            self.assertTrue(output.with_suffix(".csv.audit.json").is_file())
            manifest = root / "archive" / "snapshot_manifest.jsonl"
            self.assertEqual(len(manifest.read_text().splitlines()), 1)

    def test_existing_canonical_output_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.csv"
            source.write_text(
                "gw,date,home,away,ft_home,ft_away,ft_result,source\n"
                "1,2026-08-21,Arsenal,Coventry,3,0,H,fixturedl\n",
                encoding="utf-8",
            )
            output = root / "canonical.csv"
            output.write_text("preserve-me", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                ingest_open_matchday(
                    LocalFileAdapter(source, source_name="local-fixture"),
                    league="epl", season="2026-27", cutoff="2026-12-18",
                    snapshot_id="epl-stage4-002", archive_root=root / "archive",
                    canonical_output=output,
                )
            self.assertEqual(output.read_text(encoding="utf-8"), "preserve-me")


    def test_audit_publish_failure_rolls_back_canonical_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.csv"
            source.write_text(
                "gw,date,home,away,ft_home,ft_away,ft_result,source\n"
                "1,2026-08-21,Arsenal,Coventry,3,0,H,fixturedl\n",
                encoding="utf-8",
            )
            output = root / "canonical.csv"
            audit = output.with_suffix(".csv.audit.json")
            real_link = os.link
            with patch(
                "ingest_open_matchday_v18.os.link",
                side_effect=[real_link, OSError("simulated audit publish failure")],
            ):
                with self.assertRaisesRegex(OSError, "simulated audit publish failure"):
                    ingest_open_matchday(
                        LocalFileAdapter(source, source_name="local-fixture"),
                        league="epl", season="2026-27", cutoff="2026-12-18",
                        snapshot_id="epl-rollback-001", archive_root=root / "archive",
                        canonical_output=output,
                    )
            self.assertFalse(output.exists())
            self.assertFalse(audit.exists())
            self.assertFalse(list(root.glob(".canonical-staging-*")))
            self.assertFalse(list(root.glob(".audit-staging-*")))


    def test_existing_audit_output_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.csv"
            source.write_text(
                "gw,date,home,away,ft_home,ft_away,ft_result,source\n"
                "1,2026-08-21,Arsenal,Coventry,3,0,H,fixturedl\n",
                encoding="utf-8",
            )
            output = root / "canonical.csv"
            audit = output.with_suffix(".csv.audit.json")
            audit.write_text("preserve-audit", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                ingest_open_matchday(
                    LocalFileAdapter(source, source_name="local-fixture"),
                    league="epl", season="2026-27", cutoff="2026-12-18",
                    snapshot_id="epl-existing-audit-001", archive_root=root / "archive",
                    canonical_output=output,
                )
            self.assertFalse(output.exists())
            self.assertEqual(audit.read_text(encoding="utf-8"), "preserve-audit")


    def test_concurrent_canonical_creation_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.csv"
            source.write_text(
                "gw,date,home,away,ft_home,ft_away,ft_result,source\\n"
                "1,2026-08-21,Arsenal,Coventry,3,0,H,fixturedl\\n",
                encoding="utf-8",
            )
            output = root / "canonical.csv"
            audit = output.with_suffix(".csv.audit.json")
            real_link = os.link

            def simulate_concurrent_writer(staged, destination):
                if destination == output:
                    output.write_text("concurrent-writer-data", encoding="utf-8")
                return real_link(staged, destination)

            with patch("ingest_open_matchday_v18.os.link", side_effect=simulate_concurrent_writer):
                with self.assertRaises(FileExistsError):
                    ingest_open_matchday(
                        LocalFileAdapter(source, source_name="local-fixture"),
                        league="epl", season="2026-27", cutoff="2026-12-18",
                        snapshot_id="epl-concurrent-output-001", archive_root=root / "archive",
                        canonical_output=output,
                    )
            self.assertEqual(output.read_text(encoding="utf-8"), "concurrent-writer-data")
            self.assertFalse(audit.exists())
            self.assertFalse(list(root.glob(".canonical-staging-*")))
            self.assertFalse(list(root.glob(".audit-staging-*")))


if __name__ == "__main__":
    unittest.main()
