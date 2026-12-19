"""Strict second-source fixture and result reconciliation for LongPan V2.1.

This module does not fetch data and never guesses fixture identity. Provider
records must already be normalized into the documented provider-neutral schema.
Ambiguous identities, unresolved outcomes, and score disagreements fail closed.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any


SCORE_FIELDS = (
    "full_time_score",
    "regulation_score",
    "extra_time_score",
    "penalties_score",
)


def normalize_team_name(value: str, aliases: dict[str, str] | None = None) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("team name must be a non-empty string")
    text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    text = text.casefold().replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", " ", text).strip()
    alias_map = {
        normalize_key(k): normalize_key(v)
        for k, v in (aliases or {}).items()
    }
    return alias_map.get(normalize_key(text), normalize_key(text))


def normalize_key(value: str) -> str:
    text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()


def _score(value: Any, field: str) -> tuple[int, int] | None:
    if value is None:
        return None
    if (not isinstance(value, (list, tuple)) or len(value) != 2
            or any(isinstance(x, bool) or not isinstance(x, int) or x < 0 for x in value)):
        raise ValueError(f"{field} must be a two-item non-negative integer score or null")
    return (value[0], value[1])


def _result_signature(record: dict[str, Any]) -> tuple[tuple[str, tuple[int, int]], ...] | None:
    values = []
    for field in SCORE_FIELDS:
        score = _score(record.get(field), field)
        if score is not None:
            values.append((field, score))
    return tuple(values) if values else None


def _identity(record: dict[str, Any], aliases: dict[str, str] | None) -> tuple[str, str, str, str, str]:
    required = ("competition_id", "season", "kickoff_local_date", "home_team", "away_team")
    for field in required:
        if not isinstance(record.get(field), str) or not record[field].strip():
            raise ValueError(f"{field} is required for strict fixture matching")
    home = normalize_team_name(record["home_team"], aliases)
    away = normalize_team_name(record["away_team"], aliases)
    return (
        record["competition_id"].strip(),
        record["season"].strip(),
        record["kickoff_local_date"].strip(),
        home,
        away,
    )


def reconcile_fixtures(
    primary_records: list[dict[str, Any]],
    secondary_records: list[dict[str, Any]],
    *,
    primary_source: str,
    secondary_source: str,
    secondary_team_aliases: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Compare two normalized fixture sets without fuzzy or score-led matching.

    Required identity fields are competition_id, season, kickoff_local_date,
    home_team and away_team. Scores are compared only after unique identity match.
    A missing date or unknown timezone must be handled upstream; this matcher
    deliberately requires an exact local-date match and never infers UTC.
    """
    if not primary_source or not secondary_source or primary_source == secondary_source:
        raise ValueError("two distinct, non-empty source identifiers are required")
    if not isinstance(primary_records, list) or not isinstance(secondary_records, list):
        raise ValueError("both source record collections must be lists")

    secondary_index: dict[tuple[str, str, str, str, str], list[dict[str, Any]]] = {}
    for row in secondary_records:
        key = _identity(row, secondary_team_aliases)
        secondary_index.setdefault(key, []).append(row)

    results = []
    used_secondary_ids = set()
    counts = {
        "matched_agree": 0,
        "score_conflict": 0,
        "primary_unresolved": 0,
        "secondary_unresolved": 0,
        "no_secondary_match": 0,
        "ambiguous_secondary_match": 0,
        "duplicate_primary_identity": 0,
    }
    seen_primary = set()

    for primary in primary_records:
        key = _identity(primary, None)
        primary_id = primary.get("fixture_id")
        if key in seen_primary:
            status = "duplicate_primary_identity"
            counts[status] += 1
            results.append({
                "status": status, "primary_fixture_id": primary_id,
                "secondary_fixture_ids": [], "identity": list(key),
                "decision": "quarantine",
            })
            continue
        seen_primary.add(key)

        candidates = secondary_index.get(key, [])
        if not candidates:
            status = "no_secondary_match"
            counts[status] += 1
            results.append({
                "status": status, "primary_fixture_id": primary_id,
                "secondary_fixture_ids": [], "identity": list(key),
                "decision": "quarantine",
            })
            continue
        if len(candidates) != 1:
            status = "ambiguous_secondary_match"
            counts[status] += 1
            results.append({
                "status": status, "primary_fixture_id": primary_id,
                "secondary_fixture_ids": [x.get("fixture_id") for x in candidates],
                "identity": list(key), "decision": "quarantine",
            })
            continue

        secondary = candidates[0]
        secondary_id = secondary.get("fixture_id")
        if secondary_id is not None:
            used_secondary_ids.add(secondary_id)
        p_result = _result_signature(primary)
        s_result = _result_signature(secondary)
        if p_result is None:
            status = "primary_unresolved"
        elif s_result is None:
            status = "secondary_unresolved"
        elif p_result != s_result:
            status = "score_conflict"
        else:
            status = "matched_agree"
        counts[status] += 1
        results.append({
            "status": status,
            "primary_fixture_id": primary_id,
            "secondary_fixture_id": secondary_id,
            "identity": list(key),
            "primary_result": dict(p_result) if p_result else None,
            "secondary_result": dict(s_result) if s_result else None,
            "decision": "eligible_for_result_label_review" if status == "matched_agree" else "quarantine",
        })

    unmatched_secondary = [
        row.get("fixture_id") for row in secondary_records
        if row.get("fixture_id") not in used_secondary_ids
    ]
    return {
        "schema_version": "longpan.fixture_reconciliation.v21.0",
        "primary_source": primary_source,
        "secondary_source": secondary_source,
        "matching_policy": "exact_competition_season_local_date_home_away_after_explicit_aliases",
        "fuzzy_matching": False,
        "utc_inference": False,
        "counts": counts,
        "primary_record_count": len(primary_records),
        "secondary_record_count": len(secondary_records),
        "unmatched_secondary_fixture_ids": unmatched_secondary,
        "records": results,
        "strict_notice": (
            "Agreement is a cross-source result check, not proof of point-in-time "
            "pre-match feature availability. No result conflict is auto-resolved."
        ),
    }
