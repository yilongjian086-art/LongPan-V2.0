"""Audit a locally supplied 11footy VDF SQLite file without ingesting it.

This is a non-commercial research-only intake audit. It does not establish
independent source provenance and never promotes rows into LongPan training.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

REQUIRED_TABLES = {
    "format_version", "competitions", "seasons", "matches", "teams",
    "players", "match_players", "match_team_sheets", "match_team_statistics",
    "match_events", "shots", "player_absences",
}
POST_MATCH_ONLY_TABLES = {
    "match_players", "match_team_sheets", "match_team_statistics",
    "match_events", "shots", "player_match_event_counts",
    "player_match_statistics", "player_season_totals", "team_season_totals",
    "standings", "head_to_head", "applied_corrections",
}
POINT_IN_TIME_REVIEW_TABLES = {"player_absences", "squad_memberships", "suspensions_by_rule"}
NO_ROW_LEVEL_PROVENANCE_FIELDS = {
    "matches": {"source", "source_id", "source_url", "observed_at", "provider"},
    "match_events": {"source", "source_id", "source_url", "observed_at", "provider"},
    "shots": {"source", "source_id", "source_url", "observed_at", "provider"},
}


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def audit_vdf_sqlite(path: str | Path) -> dict:
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    uri = f"file:{path.resolve()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as db:
        tables = {
            row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        missing = sorted(REQUIRED_TABLES - tables)
        table_counts = {}
        columns = {}
        for table in sorted(tables):
            # Table names originate from sqlite_master and are quoted.
            quoted = '"' + table.replace('"', '""') + '"'
            table_counts[table] = db.execute(
                f"SELECT COUNT(*) FROM {quoted}"
            ).fetchone()[0]
            columns[table] = {
                row[1] for row in db.execute(f"PRAGMA table_info({quoted})")
            }
        format_rows = []
        if "format_version" in tables:
            format_rows = [
                dict(zip([c[1] for c in db.execute('PRAGMA table_info("format_version")')], row))
                for row in db.execute("SELECT * FROM format_version")
            ]
        matches_summary = {}
        if "matches" in tables:
            cols = columns["matches"]
            if {"competition_code", "status"} <= cols:
                rows = db.execute(
                    "SELECT competition_code, status, COUNT(*) "
                    "FROM matches GROUP BY competition_code, status"
                ).fetchall()
                matches_summary = {
                    f"{competition}:{status}": count
                    for competition, status, count in rows
                }
    missing_provenance = {}
    for table, wanted in NO_ROW_LEVEL_PROVENANCE_FIELDS.items():
        if table in columns:
            missing_provenance[table] = sorted(wanted - columns[table])
    return {
        "schema_version": "longpan.11footy_intake_audit.v21.0",
        "file_name": path.name,
        "file_size_bytes": path.stat().st_size,
        "sha256": sha256_file(path),
        "format_version_rows": format_rows,
        "tables_present": sorted(tables),
        "missing_required_tables": missing,
        "table_row_counts": table_counts,
        "matches_by_competition_and_status": matches_summary,
        "missing_row_level_provenance_fields": missing_provenance,
        "post_match_only_tables": sorted(POST_MATCH_ONLY_TABLES & tables),
        "point_in_time_review_tables": sorted(POINT_IN_TIME_REVIEW_TABLES & tables),
        "decision": {
            "research_only": True,
            "commercial_use_permitted": False,
            "approved_for_longpan_training": False,
            "approved_as_independent_second_score_source": False,
            "reason": [
                "CC BY-NC 4.0 is non-commercial only.",
                "The published VDF schema does not preserve row-level upstream provider provenance.",
                "Post-match tables must not be used as pre-match features.",
            ],
            "schema_complete": not missing,
        },
    }


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("sqlite_file")
    parser.add_argument("--output", default="11footy_intake_audit.json")
    args = parser.parse_args()
    report = audit_vdf_sqlite(args.sqlite_file)
    Path(args.output).write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "sha256": report["sha256"],
        "schema_complete": report["decision"]["schema_complete"],
        "training_approved": report["decision"]["approved_for_longpan_training"],
        "independent_second_source": report["decision"]["approved_as_independent_second_score_source"],
        "output": args.output,
    }, ensure_ascii=False))
    if not report["decision"]["schema_complete"]:
        raise SystemExit("VDF intake audit failed: required tables missing")


if __name__ == "__main__":
    main()
