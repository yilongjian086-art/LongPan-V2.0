"""Chronological Elo reconstruction from historical final scores.

Strict date-only archive mode excludes all same-day fixtures because kickoff order
and timezone are not verified. Ratings are updated only after a fixture's result.
This is a retrospective reconstruction, not a timestamp-verified live snapshot.
"""
from __future__ import annotations

from datetime import date
from typing import Any


def _date(value: Any) -> date:
    if not isinstance(value, str):
        raise ValueError("date_must_be_iso")
    try:
        d = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("date_must_be_iso") from exc
    if d.isoformat() != value:
        raise ValueError("date_must_be_iso")
    return d


def _fixture(row: dict[str, Any]) -> tuple[date, str, str, int, int]:
    if not isinstance(row, dict):
        raise ValueError("fixture_must_be_object")
    d = _date(row.get("date"))
    h, a = row.get("home_team"), row.get("away_team")
    if not isinstance(h, str) or not h.strip() or not isinstance(a, str) or not a.strip():
        raise ValueError("team_names_required")
    h, a = h.strip(), a.strip()
    if h == a:
        raise ValueError("teams_must_differ")
    s = row.get("ft_score")
    if not isinstance(s, list) or len(s) != 2 or any(
        not isinstance(v, int) or isinstance(v, bool) or v < 0 for v in s
    ):
        raise ValueError("valid_ft_score_required")
    return d, h, a, s[0], s[1]


def reconstruct_elo(matches: list[dict[str, Any]], target: dict[str, Any],
                    initial_rating: float = 1500.0, k_factor: float = 20.0,
                    home_advantage: float = 60.0, scale: float = 400.0) -> dict[str, Any]:
    """Return target-date pre-match Elo from prior-date completed matches.

    No score-margin multiplier or fitted parameters are applied. Defaults are
    transparent starting values and should be trained only on historical folds.
    """
    if not isinstance(matches, list):
        raise ValueError("matches_must_be_list")
    if any(not isinstance(x, (int, float)) or isinstance(x, bool) for x in
           (initial_rating, k_factor, home_advantage, scale)):
        raise ValueError("parameters_must_be_numeric")
    if initial_rating <= 0 or k_factor <= 0 or scale <= 0:
        raise ValueError("rating_k_scale_must_be_positive")
    target_date, target_home, target_away, _, _ = _fixture(target)
    target_id = target.get("fixture_id")
    parsed = []
    ids = set()
    for row in matches:
        d, h, a, hg, ag = _fixture(row)
        fid = row.get("fixture_id")
        if not isinstance(fid, str) or not fid.strip():
            raise ValueError("fixture_id_required")
        if fid in ids:
            raise ValueError("duplicate_fixture_id")
        ids.add(fid)
        if fid == target_id or d >= target_date:
            continue
        parsed.append((d, fid, h, a, hg, ag))
    parsed.sort(key=lambda x: (x[0], x[1]))

    ratings: dict[str, float] = {}
    processed = 0
    for _, _, h, a, hg, ag in parsed:
        rh = ratings.get(h, initial_rating)
        ra = ratings.get(a, initial_rating)
        expected_h = 1.0 / (1.0 + 10.0 ** ((ra - (rh + home_advantage)) / scale))
        actual_h = 1.0 if hg > ag else 0.5 if hg == ag else 0.0
        change = k_factor * (actual_h - expected_h)
        ratings[h] = rh + change
        ratings[a] = ra - change
        processed += 1
    rh = ratings.get(target_home, initial_rating)
    ra = ratings.get(target_away, initial_rating)
    expected_home = 1.0 / (1.0 + 10.0 ** ((ra - (rh + home_advantage)) / scale))
    return {
        "schema": "longpan_v21_date_safe_elo_v1",
        "target_date": target_date.isoformat(),
        "home_team": target_home,
        "away_team": target_away,
        "home_elo_pre_match": rh,
        "away_elo_pre_match": ra,
        "elo_difference_home_perspective": rh + home_advantage - ra,
        "expected_home_score": expected_home,
        "expected_away_score": 1.0 - expected_home,
        "prior_fixture_count": processed,
        "same_day_and_future_excluded": True,
        "source_capture_timestamp_verified": False,
        "parameters": {"initial_rating": initial_rating, "k_factor": k_factor,
                       "home_advantage": home_advantage, "scale": scale},
        "limitations": ["date-only archive excludes same-day matches",
                        "ratings reset to initial value for unseen teams",
                        "parameters are defaults, not fitted or promoted",
                        "not a timestamp-verified live pre-match feature"],
    }
