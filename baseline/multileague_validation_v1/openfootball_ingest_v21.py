"""Strict, dependency-free ingestion contracts for OpenFootball JSON and tabular TXT.

The parser deliberately preserves source identity and refuses ambiguous score data.
It does not infer missing teams, dates, or final scores.
"""
from __future__ import annotations

import csv
import json
import re
from datetime import date
from pathlib import Path
from typing import Any, Iterable


class IngestionError(ValueError):
    """Raised when source data cannot be normalized without guessing."""


def _nonempty(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise IngestionError(f"{field} must be a non-empty string")
    return value.strip()


def _date(value: Any) -> str:
    raw = _nonempty(value, "date")
    try:
        return date.fromisoformat(raw[:10]).isoformat()
    except ValueError as exc:
        raise IngestionError(f"invalid match date: {raw}") from exc


def _score_pair(value: Any) -> tuple[int, int]:
    if isinstance(value, dict):
        home, away = value.get("home"), value.get("away")
    elif isinstance(value, (list, tuple)) and len(value) == 2:
        home, away = value
    else:
        raise IngestionError("full-time score must be a two-item list or home/away object")
    if any(isinstance(x, bool) or not isinstance(x, int) or x < 0 for x in (home, away)):
        raise IngestionError("full-time goals must be non-negative integers")
    return home, away


def _canonical(match: dict[str, Any], competition: str, season: str | None,
               source: str, row_number: int) -> dict[str, Any]:
    home = match.get("team1", match.get("home_team", match.get("home")))
    away = match.get("team2", match.get("away_team", match.get("away")))
    home = _nonempty(home, f"row {row_number} home team")
    away = _nonempty(away, f"row {row_number} away team")
    if home.casefold() == away.casefold():
        raise IngestionError(f"row {row_number}: home and away teams are identical")
    played_date = _date(match.get("date"))
    status = str(match.get("status", "played" if match.get("score") else "scheduled")).strip().lower()
    score = match.get("score")
    ft = None
    if isinstance(score, dict):
        ft = score.get("ft", score.get("full_time"))
    elif score is not None:
        ft = score
    if ft is None:
        home_goals = away_goals = None
        if status in {"played", "finished", "ft", "full_time"}:
            raise IngestionError(f"row {row_number}: finished match has no full-time score")
        normalized_status = "scheduled" if status in {"scheduled", "notstarted", "not_started"} else status
    else:
        home_goals, away_goals = _score_pair(ft)
        normalized_status = "finished"
    return {
        "date": played_date,
        "competition": competition,
        "season": season,
        "home_team": home,
        "away_team": away,
        "home_goals": home_goals,
        "away_goals": away_goals,
        "status": normalized_status,
        "source_format": source,
        "source_row": row_number,
    }


def parse_openfootball_json(payload: str | bytes | dict[str, Any] | list[Any],
                            competition: str, season: str | None = None) -> list[dict[str, Any]]:
    """Parse common OpenFootball JSON objects containing a matches array."""
    competition = _nonempty(competition, "competition")
    if isinstance(payload, (str, bytes)):
        try:
            payload = json.loads(payload)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise IngestionError("invalid JSON document") from exc
    if isinstance(payload, dict):
        matches = payload.get("matches")
        competition = str(payload.get("name") or competition).strip()
        season = payload.get("season") or season
    elif isinstance(payload, list):
        matches = payload
    else:
        raise IngestionError("JSON root must be an object or array")
    if not isinstance(matches, list):
        raise IngestionError("JSON document must contain a matches array")
    output = []
    for index, match in enumerate(matches, start=1):
        if not isinstance(match, dict):
            raise IngestionError(f"row {index}: match must be an object")
        output.append(_canonical(match, competition, season, "openfootball_json", index))
    return output


_REQUIRED_COLUMNS = {"date", "home_team", "away_team", "home_goals", "away_goals"}


def parse_football_txt(text: str, competition: str, season: str | None = None) -> list[dict[str, Any]]:
    """Parse UTF-8 CSV-style TXT with a header and explicit full-time goal columns.

    Required columns: date,home_team,away_team,home_goals,away_goals.
    Optional column: status. Blank goals are accepted only for non-finished fixtures.
    """
    competition = _nonempty(competition, "competition")
    if not isinstance(text, str) or not text.strip():
        raise IngestionError("TXT input is empty")
    reader = csv.DictReader(text.splitlines())
    if not reader.fieldnames:
        raise IngestionError("TXT input must have a CSV header")
    reader.fieldnames = [name.strip().lower() for name in reader.fieldnames]
    missing = _REQUIRED_COLUMNS - set(reader.fieldnames)
    if missing:
        raise IngestionError("TXT header missing columns: " + ", ".join(sorted(missing)))
    output = []
    for index, row in enumerate(reader, start=2):
        if None in row:
            raise IngestionError(f"line {index}: too many columns")
        status = (row.get("status") or "finished").strip().lower()
        raw_home, raw_away = (row.get("home_goals") or "").strip(), (row.get("away_goals") or "").strip()
        match: dict[str, Any] = {
            "date": row.get("date"),
            "home_team": row.get("home_team"),
            "away_team": row.get("away_team"),
            "status": status,
        }
        if raw_home or raw_away:
            if not raw_home or not raw_away or not re.fullmatch(r"\d+", raw_home) or not re.fullmatch(r"\d+", raw_away):
                raise IngestionError(f"line {index}: both goal fields must be non-negative integers")
            match["score"] = {"ft": [int(raw_home), int(raw_away)]}
        output.append(_canonical(match, competition, season, "football_txt_csv", index))
    return output


def parse_file(path: str | Path, competition: str, season: str | None = None) -> list[dict[str, Any]]:
    path = Path(path)
    raw = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        return parse_openfootball_json(raw, competition, season)
    if path.suffix.lower() in {".txt", ".csv"}:
        return parse_football_txt(raw, competition, season)
    raise IngestionError(f"unsupported source extension: {path.suffix}")
