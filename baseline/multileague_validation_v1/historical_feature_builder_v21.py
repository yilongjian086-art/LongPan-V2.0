"""Strict historical archive audit for LongPan V2.1 M2b.

The archived OpenFootball season JSON contains fixture metadata and final scores,
but no capture timestamp, timezone, or point-in-time pre-match snapshots. This
module audits what exists and deliberately does not fabricate pre-match features.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

LEAGUES = {
    "epl": ("premier_league", 380),
    "bundesliga": ("bundesliga", 306),
}
SEASONS = [f"{year}-{str(year + 1)[-2:]}" for year in range(2015, 2025)]
MATCH_FIELDS = ("round", "date", "time", "team1", "team2")
RESULT_FIELDS = ("score.ft",)


def _get_path(row: dict[str, Any], dotted: str) -> Any:
    value: Any = row
    for part in dotted.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(part)
    return value


def audit_archive(data_dir: str | Path) -> dict[str, Any]:
    root = Path(data_dir)
    seasons: list[dict[str, Any]] = []
    totals = Counter()
    errors: list[str] = []

    for prefix, (competition, expected_matches) in LEAGUES.items():
        for season in SEASONS:
            path = root / f"{prefix}_{season}.json"
            if not path.is_file() or path.is_symlink():
                errors.append(f"missing_or_unsafe_file:{path.name}")
                continue
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError):
                errors.append(f"unreadable_json:{path.name}")
                continue
            matches = payload.get("matches") if isinstance(payload, dict) else None
            if not isinstance(matches, list):
                errors.append(f"invalid_matches_array:{path.name}")
                continue

            field_counts = Counter()
            complete_scores = 0
            valid_fixture_rows = 0
            for row in matches:
                if not isinstance(row, dict):
                    continue
                for field in MATCH_FIELDS:
                    value = _get_path(row, field)
                    if value is not None and str(value).strip():
                        field_counts[field] += 1
                score = _get_path(row, "score.ft")
                if (isinstance(score, list) and len(score) == 2
                        and all(isinstance(x, int) and not isinstance(x, bool) and x >= 0 for x in score)):
                    complete_scores += 1
                if all(_get_path(row, f) is not None and str(_get_path(row, f)).strip()
                       for f in ("date", "team1", "team2")):
                    valid_fixture_rows += 1

            entry = {
                "file": path.name,
                "competition": competition,
                "season": season,
                "match_count": len(matches),
                "expected_match_count": expected_matches,
                "match_count_check": "PASS" if len(matches) == expected_matches else "REVIEW",
                "field_counts": {field: field_counts[field] for field in MATCH_FIELDS},
                "complete_ft_scores": complete_scores,
                "valid_fixture_identity_rows": valid_fixture_rows,
                "point_in_time_capture_timestamp": False,
                "timezone_for_kickoff": False,
                "prematch_odds_snapshot": False,
                "prematch_lineup_snapshot": False,
                "prematch_injury_snapshot": False,
                "prematch_tactical_snapshot": False,
                "eligible_timestamped_prematch_feature_rows": 0,
                "restriction": "Do not infer observed_at or UTC from archive presence/date/time.",
            }
            seasons.append(entry)
            totals["files"] += 1
            totals["matches"] += len(matches)
            totals["complete_ft_scores"] += complete_scores
            totals["valid_fixture_identity_rows"] += valid_fixture_rows
            totals["eligible_timestamped_prematch_feature_rows"] += 0
            if len(matches) != expected_matches:
                totals["season_count_review"] += 1

    return {
        "report_schema": "longpan_v21_m2b_archive_audit_v1",
        "scope": "EPL and Bundesliga 2015-16 through 2024-25 OpenFootball JSON archive",
        "strict_mode": True,
        "season_files_audited": len(seasons),
        "totals": dict(totals),
        "feature_availability": {
            "fixture_date_and_teams": "present_in_archive; not independently timestamped",
            "kickoff_timezone": "unavailable",
            "pre_match_odds": "unavailable",
            "pre_match_lineups": "unavailable",
            "pre_match_injuries": "unavailable",
            "pre_match_tactics": "unavailable",
            "elo_and_form_at_historical_cutoff": "must_be_reconstructed_from_prior_results; not yet built",
            "historical_outcome": "available_as_post_match_label_only",
        },
        "strict_gate": {
            "historical_similarity_backtest_allowed": False,
            "reason": "No trustworthy point-in-time pre-match feature snapshots or timezone-aware kickoff timestamps.",
            "production_model_changes_allowed": False,
        },
        "errors": errors,
        "seasons": seasons,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    report = audit_archive(args.data_dir)
    Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"files": report["season_files_audited"], "totals": report["totals"],
                      "errors": len(report["errors"]), "strict_gate": report["strict_gate"]},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
