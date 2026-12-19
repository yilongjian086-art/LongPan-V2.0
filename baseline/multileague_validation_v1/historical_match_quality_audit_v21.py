"""Strict row-level historical match quality audit; never repairs or imputes data.

CLI:
  python historical_match_quality_audit_v21.py --input matches.json \
      --competition-id ENG-PL --season 2024-25 --output audit.json

Input may be a JSON array or an object containing a "matches" array.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
import re

TEAM_RE = re.compile(r"^[\wÀ-ž][\wÀ-ž .&'’()/-]{0,79}$", re.UNICODE)
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SCORE_FIELDS = ("half_time_score", "regulation_score", "extra_time_score", "penalties_score")
STATUSES = {"played", "awarded", "scheduled", "postponed", "abandoned", "cancelled", "unknown"}


def valid_score(value, *, max_goals=30):
    """A score is a two-element pair of non-negative integer goals."""
    return (
        isinstance(value, (list, tuple))
        and len(value) == 2
        and all(isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= max_goals for x in value)
    )


def _valid_local_date(value):
    if not isinstance(value, str) or not DATE_RE.fullmatch(value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def _is_utc_timestamp(value):
    """Accept valid ISO-8601 timestamps only when their explicit offset is UTC."""
    if not isinstance(value, str) or not value:
        return False
    try:
        normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
        parsed = datetime.fromisoformat(normalized)
        return parsed.tzinfo is not None and parsed.utcoffset() == timezone.utc.utcoffset(parsed)
    except (TypeError, ValueError, OverflowError):
        return False


def _identity(record):
    """Order-independent team identity; no fuzzy team-name normalization."""
    home = record.get("home_team")
    away = record.get("away_team")
    teams = tuple(sorted((home.casefold(), away.casefold()))) if isinstance(home, str) and isinstance(away, str) else (home, away)
    return (
        record.get("competition_id"),
        record.get("season"),
        record.get("kickoff_local_date"),
        teams,
    )


def audit_records(records, *, competition_id, season, max_goals=30):
    if not isinstance(records, list) or any(not isinstance(record, dict) for record in records):
        raise ValueError("records must be a list of JSON objects")
    if not isinstance(max_goals, int) or isinstance(max_goals, bool) or max_goals < 1:
        raise ValueError("max_goals must be a positive integer")

    issues = defaultdict(list)
    warnings = defaultdict(list)
    ids = Counter(r.get("fixture_id") for r in records if isinstance(r.get("fixture_id"), str) and r.get("fixture_id").strip())
    identities = Counter(_identity(r) for r in records)
    teams = set()

    for index, record in enumerate(records):
        if record.get("competition_id") != competition_id:
            issues[index].append("competition_mismatch")
        if record.get("season") != season:
            issues[index].append("season_mismatch")

        fixture_id = record.get("fixture_id")
        if not isinstance(fixture_id, str) or not fixture_id.strip():
            issues[index].append("missing_fixture_id")
        elif ids[fixture_id] > 1:
            issues[index].append("duplicate_fixture_id")

        local_date = record.get("kickoff_local_date")
        if not _valid_local_date(local_date):
            issues[index].append("invalid_local_date")
        else:
            # Season boundaries vary by competition, especially cups. Report only;
            # do not quarantine based on a generic July-June assumption.
            try:
                start_year, end_suffix = season.split("-", 1)
                season_start = int(start_year)
                season_end = season_start + 1 if len(end_suffix) == 2 else int(end_suffix)
                match_date = date.fromisoformat(local_date)
                if not (date(season_start, 7, 1) <= match_date <= date(season_end, 6, 30)):
                    warnings[index].append("date_outside_generic_season_window")
            except (ValueError, TypeError):
                warnings[index].append("season_label_not_parseable_for_calendar_check")

        for side in ("home", "away"):
            team = record.get(side + "_team")
            if not isinstance(team, str) or not TEAM_RE.fullmatch(team.strip()):
                issues[index].append("invalid_" + side + "_team_name")
            else:
                teams.add(team.strip())

        home, away = record.get("home_team"), record.get("away_team")
        if isinstance(home, str) and isinstance(away, str) and home.strip().casefold() == away.strip().casefold():
            issues[index].append("same_home_away_team")

        status = record.get("result_status", "unknown")
        if status not in STATUSES:
            issues[index].append("invalid_result_status")

        any_valid_score = False
        for field in SCORE_FIELDS:
            value = record.get(field)
            if value is not None:
                if not valid_score(value, max_goals=max_goals):
                    issues[index].append("invalid_" + field)
                else:
                    any_valid_score = True

        if status == "played" and record.get("regulation_score") is None:
            issues[index].append("played_without_regulation_score")
        if status == "awarded" and record.get("awarded_result") is not True:
            issues[index].append("awarded_status_missing_source_flag")
        if status in {"scheduled", "postponed", "cancelled", "abandoned"} and any_valid_score:
            issues[index].append("score_on_non_final_status")
        if record.get("extra_time_score") is not None and record.get("regulation_score") is None:
            issues[index].append("extra_time_without_regulation_score")
        if record.get("penalties_score") is not None and record.get("extra_time_score") is None:
            issues[index].append("penalties_without_extra_time_score")

        observed_at = record.get("observed_at_utc")
        if observed_at is not None and not _is_utc_timestamp(observed_at):
            issues[index].append("observed_at_not_valid_utc_timestamp")

        if identities[_identity(record)] > 1:
            issues[index].append("duplicate_fixture_identity")

    clean = [i for i in range(len(records)) if not issues[i]]
    quarantined = [i for i in range(len(records)) if issues[i]]
    played_scored = sum(
        1 for record in records
        if record.get("result_status") == "played"
        and valid_score(record.get("regulation_score"), max_goals=max_goals)
    )
    duplicate_identity_groups = sum(1 for count in identities.values() if count > 1)

    row_results = []
    for index, record in enumerate(records):
        row_results.append({
            "index": index,
            "fixture_id": record.get("fixture_id"),
            "status": "clean" if index in clean else "quarantined",
            "issues": sorted(set(issues[index])),
            "warnings": sorted(set(warnings[index])),
        })

    eligible_ids = [
        records[index]["fixture_id"]
        for index in clean
        if records[index].get("result_status") == "played"
        and valid_score(records[index].get("regulation_score"), max_goals=max_goals)
    ]

    return {
        "schema_version": "longpan.historical_match_quality_audit.v21.1",
        "competition_id": competition_id,
        "season": season,
        "total_rows": len(records),
        "clean_rows": len(clean),
        "quarantined_rows": len(quarantined),
        "warning_rows": sum(bool(warnings[i]) for i in range(len(records))),
        "played_rows_with_regulation_score": played_scored,
        "score_coverage": round(played_scored / len(records), 6) if records else 0.0,
        "unique_team_names": len(teams),
        "duplicate_fixture_id_count": sum(count - 1 for count in ids.values() if count > 1),
        "duplicate_fixture_identity_count": duplicate_identity_groups,
        "rows": row_results,
        "training_eligible_fixture_ids": eligible_ids,
        "policy": {
            "no_score_imputation": True,
            "no_team_name_fuzzy_merge": True,
            "no_timezone_inference": True,
            "no_post_match_feature_backfill": True,
            "quarantined_rows_excluded_from_training": True,
            "season_calendar_outliers_are_warnings_only": True,
            "extra_time_score_semantics": "source-defined; never interpreted or merged by this audit",
            "penalties_score_semantics": "source-defined; never merged into regulation or extra-time score",
        },
    }


def canonical_json_sha256(records):
    payload = json.dumps(records, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Strict LongPan V2.1 historical match quality audit")
    parser.add_argument("--input", required=True, help="JSON array or object with a matches array")
    parser.add_argument("--competition-id", required=True)
    parser.add_argument("--season", required=True)
    parser.add_argument("--output", required=True, help="Output JSON report path")
    parser.add_argument("--max-goals", type=int, default=30)
    args = parser.parse_args(argv)

    source_path = Path(args.input)
    payload = json.loads(source_path.read_text(encoding="utf-8"))
    records = payload.get("matches") if isinstance(payload, dict) else payload
    if not isinstance(records, list):
        raise SystemExit("Input JSON must be an array or an object containing a matches array")

    report = audit_records(
        records,
        competition_id=args.competition_id,
        season=args.season,
        max_goals=args.max_goals,
    )
    report["input_file"] = source_path.name
    report["input_sha256"] = canonical_json_sha256(records)
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": str(output_path),
        "total_rows": report["total_rows"],
        "clean_rows": report["clean_rows"],
        "quarantined_rows": report["quarantined_rows"],
        "warning_rows": report["warning_rows"],
        "training_eligible_rows": len(report["training_eligible_fixture_ids"]),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
