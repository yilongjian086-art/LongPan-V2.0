"""Strict parser for OpenFootball football.json season archives.

The source is a fixtures/results archive, not a point-in-time pre-match feed.
Captured time is provenance for our retrieval only; it is never copied into
observed_at_utc or kickoff_utc.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any


def _utc_timestamp(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("captured_at_utc is required")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("captured_at_utc must be ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("captured_at_utc must include a timezone")
    if parsed.utcoffset().total_seconds() != 0:
        raise ValueError("captured_at_utc must be UTC")
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")


def _score(value: Any, field: str) -> list[int] | None:
    if value is None:
        return None
    if (not isinstance(value, list) or len(value) != 2
            or any(isinstance(x, bool) or not isinstance(x, int) or x < 0 for x in value)):
        raise ValueError(f"{field} must be a two-item non-negative integer score")
    return [value[0], value[1]]


def parse_football_json(
    payload: str | bytes | dict[str, Any],
    *,
    competition_id: str,
    season: str,
    source_snapshot_id: str,
    source_repository: str,
    source_commit_sha: str,
    source_path: str,
    captured_at_utc: str,
) -> dict[str, Any]:
    """Convert one OpenFootball JSON file into canonical, provenance-rich fixtures."""
    for name, value in (
        ("competition_id", competition_id),
        ("season", season),
        ("source_snapshot_id", source_snapshot_id),
        ("source_repository", source_repository),
        ("source_commit_sha", source_commit_sha),
        ("source_path", source_path),
    ):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} is required")
    captured = _utc_timestamp(captured_at_utc)
    if isinstance(payload, bytes):
        payload = payload.decode("utf-8")
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise ValueError("source payload is not valid JSON") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("matches"), list):
        raise ValueError("source payload must contain a matches array")

    fixtures = []
    seen = set()
    for index, row in enumerate(payload["matches"]):
        if not isinstance(row, dict):
            raise ValueError(f"matches[{index}] must be an object")
        required = ("date", "team1", "team2")
        if any(not isinstance(row.get(k), str) or not row[k].strip() for k in required):
            raise ValueError(f"matches[{index}] missing date/team1/team2")
        if "time" in row and row["time"] is not None and not isinstance(row["time"], str):
            raise ValueError(f"matches[{index}].time must be a string when present")
        if "round" in row and row["round"] is not None and not isinstance(row["round"], str):
            raise ValueError(f"matches[{index}].round must be a string when present")
        score = row.get("score")
        # Current-season OpenFootball feeds use [0, 0] as an unplayed fixture
        # placeholder. Never convert that placeholder into a real 0-0 result.
        if score is None:
            score = {}
        elif isinstance(score, list):
            if score == [0, 0]:
                score = {}
            else:
                raise ValueError(
                    f"matches[{index}].score uses an unsupported legacy array; "
                    "quarantined rather than guessed"
                )
        if not isinstance(score, dict):
            raise ValueError(f"matches[{index}].score must be an object")
        ht = _score(score.get("ht"), f"matches[{index}].score.ht")
        ft = _score(score.get("ft"), f"matches[{index}].score.ft")
        identity = {
            "competition_id": competition_id,
            "season": season,
            "date": row["date"],
            "time": row.get("time"),
            "round": row.get("round"),
            "home_team": row["team1"].strip(),
            "away_team": row["team2"].strip(),
        }
        fixture_hash = hashlib.sha256(
            json.dumps(identity, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        fixture_id = f"of:{fixture_hash[:24]}"
        if fixture_id in seen:
            raise ValueError(f"duplicate fixture identity in source payload: {fixture_id}")
        seen.add(fixture_id)
        fixtures.append({
            "fixture_id": fixture_id,
            "competition_id": competition_id,
            "season": season,
            "round_name": row.get("round"),
            "kickoff_local_date": row["date"],
            "kickoff_local_time": row.get("time"),
            "kickoff_timezone": None,
            "kickoff_utc": None,
            "home_team": row["team1"].strip(),
            "away_team": row["team2"].strip(),
            "half_time_score": ht,
            "full_time_score": ft,
            "extra_time_score": None,
            "penalties_score": None,
            "result_status": "finished" if ft is not None else "unknown",
            "source_provenance": {
                "source_snapshot_id": source_snapshot_id,
                "source_repository": source_repository,
                "source_commit_sha": source_commit_sha,
                "source_path": source_path,
                "captured_at_utc": captured,
                "published_at_utc": None,
                "observed_at_utc": None,
                "raw_source_row_index": index,
            },
            "pre_match_feature_eligible": False,
            "pre_match_ineligibility_reason": "No trustworthy point-in-time observation timestamp or verified kickoff timezone.",
        })

    return {
        "schema_version": "longpan.fixture.v21.0",
        "source_format": "openfootball_json",
        "source_name": payload.get("name"),
        "competition_id": competition_id,
        "season": season,
        "source_snapshot_id": source_snapshot_id,
        "captured_at_utc": captured,
        "fixture_count": len(fixtures),
        "fixtures": fixtures,
    }
