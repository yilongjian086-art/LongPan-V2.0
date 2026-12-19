import sqlite3
import tempfile
import unittest
from pathlib import Path

from elevenfooty_dataset_audit_v21 import audit_vdf_sqlite


class ElevenfootyAuditTests(unittest.TestCase):
    def make_db(self, root: Path, include_matches=True):
        path = root / "sample.db"
        with sqlite3.connect(path) as db:
            db.execute("CREATE TABLE format_version (version TEXT, dataset TEXT, part TEXT, scope TEXT, built_at TEXT, licence TEXT)")
            db.execute("INSERT INTO format_version VALUES ('VDF 1','11footy','all','PL','2026-12-01T00:00:00Z','CC BY-NC 4.0')")
            for table in ("competitions", "seasons", "teams", "players", "match_players",
                          "match_team_sheets", "match_team_statistics", "match_events",
                          "shots", "player_absences"):
                db.execute(f'CREATE TABLE "{table}" (id INTEGER)')
            if include_matches:
                db.execute("CREATE TABLE matches (id INTEGER, competition_code TEXT, status TEXT)")
                db.execute("INSERT INTO matches VALUES (1, 'PL', 'played')")
        return path

    def test_schema_and_hash_audited_but_not_promoted(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = audit_vdf_sqlite(self.make_db(Path(tmp)))
        self.assertEqual(report["sha256"].__len__(), 64)
        self.assertEqual(report["missing_required_tables"], [])
        self.assertEqual(report["matches_by_competition_and_status"]["PL:played"], 1)
        self.assertFalse(report["decision"]["approved_for_longpan_training"])
        self.assertFalse(report["decision"]["approved_as_independent_second_score_source"])

    def test_missing_required_table_fails_schema_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.make_db(Path(tmp), include_matches=False)
            with sqlite3.connect(path) as db:
                db.execute("DROP TABLE matches")
            report = audit_vdf_sqlite(path)
        self.assertIn("matches", report["missing_required_tables"])
        self.assertFalse(report["decision"]["schema_complete"])

    def test_post_match_tables_explicitly_marked(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = audit_vdf_sqlite(self.make_db(Path(tmp)))
        self.assertIn("shots", report["post_match_only_tables"])
        self.assertIn("match_players", report["post_match_only_tables"])

    def test_read_only_audit_does_not_change_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.make_db(Path(tmp))
            before = path.read_bytes()
            audit_vdf_sqlite(path)
            self.assertEqual(before, path.read_bytes())


if __name__ == "__main__":
    unittest.main()
