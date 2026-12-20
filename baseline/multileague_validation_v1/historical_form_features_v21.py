"""Leakage-safe historical form features from dated final results.

Conservative rule: only matches on strictly earlier calendar dates are eligible.
Same-day matches are excluded because archived kickoff time/timezone and capture
timestamps are not verified. This is a retrospective feature reconstruction
primitive, not proof of point-in-time source availability.
"""
from __future__ import annotations

from datetime import date
from typing import Any


def _parse_date(value: Any) -> date:
    if not isinstance(value, str):
        raise ValueError("match_date_must_be_iso_date")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("match_date_must_be_iso_date") from exc
    if parsed.isoformat() != value:
        raise ValueError("match_date_must_be_iso_date")
    return parsed


def _validate_match(row: dict[str, Any]) -> tuple[date, str, str, int, int]:
    if not isinstance(row, dict):
        raise ValueError("match_must_be_object")
    match_date = _parse_date(row.get("date"))
    home, away = row.get("home_team"), row.get("away_team")
    if not isinstance(home, str) or not home.strip() or not isinstance(away, str) or not away.strip():
        raise ValueError("teams_required")
    if home.strip() == away.strip():
        raise ValueError("teams_must_differ")
    score = row.get("ft_score")
    if (not isinstance(score, list) or len(score) != 2
            or any(not isinstance(x, int) or isinstance(x, bool) or x < 0 for x in score)):
        raise ValueError("valid_ft_score_required")
    return match_date, home.strip(), away.strip(), score[0], score[1]


def build_form_features(matches: list[dict[str, Any]], target: dict[str, Any],
                        windows: tuple[int, ...] = (5, 10)) -> dict[str, Any]:
    """Compute home/away teams' recent results strictly before target date.

    Only completed historical rows with valid date/team/FT score are used.
    Duplicate rows are rejected by fixture_id; target fixture itself is excluded.
    """
    if not isinstance(matches, list):
        raise ValueError("matches_must_be_list")
    target_date, home, away, _, _ = _validate_match(target)
    target_id = target.get("fixture_id")
    seen: set[str] = set()
    history: dict[str, list[dict[str, Any]]] = {home: [], away: []}

    for row in matches:
        parsed_date, h, a, hg, ag = _validate_match(row)
        fixture_id = row.get("fixture_id")
        if not isinstance(fixture_id, str) or not fixture_id.strip():
            raise ValueError("fixture_id_required")
        if fixture_id in seen:
            raise ValueError("duplicate_fixture_id")
        seen.add(fixture_id)
        if fixture_id == target_id or parsed_date >= target_date:
            continue
        for team in (home, away):
            if team == h:
                gf, ga = hg, ag
            elif team == a:
                gf, ga = ag, hg
            else:
                continue
            history[team].append({"date": parsed_date, "gf": gf, "ga": ga,
                                  "points": 3 if gf > ga else 1 if gf == ga else 0})
    result: dict[str, Any] = {
        "feature_schema": "longpan_v21_historical_form_calendar_safe_v1",
        "target_date": target_date.isoformat(),
        "same_day_excluded": True,
        "source_capture_timestamp_verified": False,
        "features": {},
        "limitations": ["date-only archive; no verified kickoff timezone or source observation time",
                        "form features are reconstructed from prior calendar dates only",
                        "not suitable as verified live pre-match snapshots without source provenance"],
    }
    for team in (home, away):
        history[team].sort(key=lambda x: x["date"])
        team_features = {}
        for n in windows:
            if not isinstance(n, int) or isinstance(n, bool) or n <= 0:
                raise ValueError("windows_must_be_positive_integers")
            recent = history[team][-n:]
            count = len(recent)
            team_features[f"last_{n}"] = {
                "matches": count,
                "points_per_match": sum(x["points"] for x in recent) / count if count else None,
                "goals_for_per_match": sum(x["gf"] for x in recent) / count if count else None,
                "goals_against_per_match": sum(x["ga"] for x in recent) / count if count else None,
                "coverage": count / n,
                "history_fixture_ids": [x.get("fixture_id") for x in []],
            }
        result["features"][team] = team_features
    return result
