"""Point-in-time historical similarity retrieval for LongPan V2.1.

Experimental only. No external data is fetched and no model probabilities are changed.
All candidate features must have been observable by that candidate's own cutoff.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

SCHEMA_VERSION = "v2.1.0"
DEFAULT_GROUP_WEIGHTS = {
    "strength": 0.20,
    "market": 0.20,
    "recent_form": 0.15,
    "squad": 0.15,
    "tactics": 0.10,
    "venue": 0.10,
    "schedule": 0.05,
    "competition": 0.05,
}
# Numeric feature scales are fixed domain scales, not fitted on the query/holdout.
NUMERIC_SCALES = {
    "elo_difference": 400.0,
    "attack_rating_difference": 2.0,
    "defence_rating_difference": 2.0,
    "form_points_last5_difference": 15.0,
    "goal_difference_last5_difference": 10.0,
    "form_points_last10_difference": 30.0,
    "days_rest_difference": 14.0,
    "injury_count_difference": 8.0,
    "starter_absence_count_difference": 6.0,
    "possession_difference": 100.0,
    "pressing_intensity_difference": 100.0,
    "directness_difference": 100.0,
    "home_advantage_rating": 1.0,
    "opening_home_odds_difference": 5.0,
    "opening_draw_odds_difference": 5.0,
    "opening_away_odds_difference": 5.0,
    "market_home_probability_difference": 1.0,
    "market_draw_probability_difference": 1.0,
    "market_away_probability_difference": 1.0,
}
CATEGORICAL_FEATURES = {
    "competition_type", "formation_matchup", "venue_type",
    "team_style_matchup", "market_handicap_band",
}
FORBIDDEN_FEATURE_NAMES = {
    "actual_result", "actual_home_goals", "actual_away_goals",
    "final_score", "post_match_xg", "closing_odds_after_cutoff",
}


def _parse_utc(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be valid ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone")
    if parsed.utcoffset().total_seconds() != 0:
        raise ValueError(f"{field} must use UTC (+00:00)")
    return parsed


def validate_fixture_features(record: dict[str, Any], require_outcome: bool = False) -> None:
    required = {"fixture_id", "competition", "competition_class", "kickoff_utc",
                "cutoff_utc", "feature_schema_version", "features"}
    missing = sorted(required - record.keys())
    if missing:
        raise ValueError(f"fixture feature record missing fields: {', '.join(missing)}")
    for key in ("fixture_id", "competition", "competition_class", "feature_schema_version"):
        if not isinstance(record[key], str) or not record[key].strip():
            raise ValueError(f"{key} must be a non-empty string")
    if record["feature_schema_version"] != SCHEMA_VERSION:
        raise ValueError("incompatible feature_schema_version")
    kickoff = _parse_utc(record["kickoff_utc"], "kickoff_utc")
    cutoff = _parse_utc(record["cutoff_utc"], "cutoff_utc")
    if cutoff > kickoff:
        raise ValueError("cutoff_utc must not be after kickoff_utc")
    if not isinstance(record["features"], dict):
        raise ValueError("features must be an object")

    for group, values in record["features"].items():
        if group not in DEFAULT_GROUP_WEIGHTS:
            raise ValueError(f"unknown feature group: {group}")
        if not isinstance(values, dict):
            raise ValueError(f"feature group {group} must be an object")
        for name, item in values.items():
            if name in FORBIDDEN_FEATURE_NAMES or not isinstance(item, dict):
                raise ValueError(f"invalid or outcome-leaking feature: {name}")
            for key in ("value", "observed_at", "source_snapshot_id", "source_quality"):
                if key not in item:
                    raise ValueError(f"feature {name} missing provenance field {key}")
            observed = _parse_utc(item["observed_at"], f"{name}.observed_at")
            if observed > cutoff:
                raise ValueError(f"feature {name} was observed after its cutoff")
            if not isinstance(item["source_snapshot_id"], str) or not item["source_snapshot_id"].strip():
                raise ValueError(f"feature {name} requires source_snapshot_id")
            if not isinstance(item["source_quality"], str) or not item["source_quality"].strip():
                raise ValueError(f"feature {name} requires source_quality")
            if item["value"] is None and not item.get("missing_reason"):
                raise ValueError(f"missing feature {name} requires missing_reason")
            if item["value"] is not None:
                if name in NUMERIC_SCALES:
                    if isinstance(item["value"], bool) or not isinstance(item["value"], (int, float)):
                        raise ValueError(f"numeric feature {name} must be numeric")
                elif name in CATEGORICAL_FEATURES:
                    if not isinstance(item["value"], str) or not item["value"]:
                        raise ValueError(f"categorical feature {name} must be a non-empty string")
                else:
                    raise ValueError(f"feature {name} is not defined in schema v{SCHEMA_VERSION}")


def _group_distance(left: dict[str, Any], right: dict[str, Any]) -> float | None:
    common = sorted(set(left) & set(right))
    distances: list[float] = []
    for name in common:
        a, b = left[name]["value"], right[name]["value"]
        if a is None or b is None:
            continue
        if name in NUMERIC_SCALES:
            distances.append(min(abs(float(a) - float(b)) / NUMERIC_SCALES[name], 1.0))
        elif name in CATEGORICAL_FEATURES:
            distances.append(0.0 if a == b else 1.0)
    return sum(distances) / len(distances) if distances else None


def retrieve_similar_matches(
    target: dict[str, Any],
    history: list[dict[str, Any]],
    *,
    top_k: int = 50,
    minimum_group_coverage: float = 0.50,
    minimum_neighbours: int = 20,
) -> dict[str, Any]:
    """Return deterministic nearest historical fixtures and evidence sufficiency."""
    validate_fixture_features(target)
    if not isinstance(history, list):
        raise ValueError("history must be a list")
    if top_k < 1 or top_k > 50:
        raise ValueError("top_k must be between 1 and 50")
    if not 0 <= minimum_group_coverage <= 1:
        raise ValueError("minimum_group_coverage must be between 0 and 1")

    target_kickoff = _parse_utc(target["kickoff_utc"], "kickoff_utc")
    eligible: list[dict[str, Any]] = []
    excluded = {"invalid": 0, "future_or_same_fixture": 0, "competition_mismatch": 0,
                "insufficient_feature_coverage": 0, "missing_outcome": 0}
    for candidate in history:
        try:
            validate_fixture_features(candidate, require_outcome=True)
        except (ValueError, TypeError):
            excluded["invalid"] += 1
            continue
        candidate_kickoff = _parse_utc(candidate["kickoff_utc"], "kickoff_utc")
        if candidate_kickoff >= target_kickoff:
            excluded["future_or_same_fixture"] += 1
            continue
        if candidate["competition_class"] != target["competition_class"]:
            excluded["competition_mismatch"] += 1
            continue
        outcome = candidate.get("outcome")
        if not isinstance(outcome, dict) or outcome.get("result") not in {"home", "draw", "away"}:
            excluded["missing_outcome"] += 1
            continue

        group_distances: dict[str, float] = {}
        for group in DEFAULT_GROUP_WEIGHTS:
            distance = _group_distance(target["features"].get(group, {}),
                                       candidate["features"].get(group, {}))
            if distance is not None:
                group_distances[group] = distance
        coverage = sum(DEFAULT_GROUP_WEIGHTS[group] for group in group_distances)
        if coverage < minimum_group_coverage:
            excluded["insufficient_feature_coverage"] += 1
            continue
        weighted_distance = sum(DEFAULT_GROUP_WEIGHTS[group] * distance
                                 for group, distance in group_distances.items()) / coverage
        eligible.append({
            "fixture_id": candidate["fixture_id"],
            "kickoff_utc": candidate["kickoff_utc"],
            "distance": round(weighted_distance, 10),
            "similarity": round(1.0 - weighted_distance, 10),
            "group_coverage": round(coverage, 6),
            "group_distances": {key: round(value, 8) for key, value in sorted(group_distances.items())},
            "outcome": outcome,
        })

    eligible.sort(key=lambda row: (row["distance"], row["kickoff_utc"], row["fixture_id"]))
    neighbours = eligible[:top_k]
    return {
        "target_fixture_id": target["fixture_id"],
        "feature_schema_version": SCHEMA_VERSION,
        "method": "weighted_mixed_distance_v1",
        "requested_top_k": top_k,
        "eligible_neighbour_count": len(eligible),
        "returned_neighbour_count": len(neighbours),
        "minimum_neighbours": minimum_neighbours,
        "evidence_sufficient": len(neighbours) >= minimum_neighbours,
        "status": "ok" if len(neighbours) >= minimum_neighbours else "insufficient_historical_evidence",
        "neighbours": neighbours,
        "excluded_counts": excluded,
    }
