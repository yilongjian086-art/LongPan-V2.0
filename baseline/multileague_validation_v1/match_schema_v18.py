"""Strict provider-to-canonical match schema for LongPan V1.8.

The adapter intentionally supports only the reviewed open-matchday results CSV
shape. It preserves provider provenance, excludes rows after the frozen cutoff,
and fails closed on malformed or contradictory match records.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass
from datetime import date
from typing import Iterable

OPEN_MATCHDAY_REQUIRED = {
    "gw", "date", "home", "away", "ft_home", "ft_away", "ft_result", "source"
}
CANONICAL_COLUMNS = (
    "match_id", "league", "season", "matchday", "date", "home_team", "away_team",
    "home_goals", "away_goals", "result", "provider_id", "upstream_source",
    "snapshot_id", "source_url", "source_sha256", "cutoff",
)


@dataclass(frozen=True)
class NormalizationAudit:
    provider_id: str
    league: str
    season: str
    cutoff: str
    raw_rows: int
    accepted_rows: int
    excluded_after_cutoff: int
    first_match_date: str | None
    last_match_date: str | None
    source_sha256: str


def _required_text(value: str, field: str, row_number: int) -> str:
    value = (value or "").strip()
    if not value:
        raise ValueError(f"Row {row_number}: {field} is required.")
    return value


def _nonnegative_int(value: str, field: str, row_number: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"Row {row_number}: {field} must be an integer.") from None
    if parsed < 0:
        raise ValueError(f"Row {row_number}: {field} cannot be negative.")
    return parsed


def _result_code(home_goals: int, away_goals: int) -> str:
    return "H" if home_goals > away_goals else "D" if home_goals == away_goals else "A"


def normalize_open_matchday_results(
    content: bytes,
    *,
    league: str,
    season: str,
    cutoff: str,
    snapshot_id: str,
    source_url: str,
    source_sha256: str,
    provider_id: str = "open-matchday",
) -> tuple[list[dict], NormalizationAudit]:
    """Normalize a pinned open-matchday CSV snapshot to canonical match rows."""
    if not content:
        raise ValueError("Provider CSV is empty.")
    if hashlib.sha256(content).hexdigest() != source_sha256:
        raise ValueError("Provider CSV SHA-256 mismatch.")
    if not league.strip() or not season.strip() or not snapshot_id.strip() or not source_url.strip():
        raise ValueError("League, season, snapshot_id, and source_url are required.")
    if not re.fullmatch(r"\\d{4}-\\d{2}-\\d{2}", cutoff):
        raise ValueError("cutoff must use canonical ISO YYYY-MM-DD format.")
    try:
        cutoff_date = date.fromisoformat(cutoff)
    except ValueError:
        raise ValueError("cutoff must be a valid ISO YYYY-MM-DD date.") from None
    try:
        text = content.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        headers = reader.fieldnames or []
    except (UnicodeDecodeError, csv.Error) as exc:
        raise ValueError(f"Invalid provider CSV: {exc}") from exc
    missing = sorted(OPEN_MATCHDAY_REQUIRED - set(headers))
    if missing:
        raise ValueError(f"Provider schema missing columns: {', '.join(missing)}")
    if len(headers) != len(set(headers)):
        raise ValueError("Provider CSV contains duplicate column names.")

    accepted: list[dict] = []
    seen: set[tuple[str, str, str, str]] = set()
    excluded = 0
    all_dates: list[str] = []
    raw_rows = 0
    for row_number, row in enumerate(reader, start=2):
        raw_rows += 1
        if None in row:
            raise ValueError(f"Row {row_number}: CSV contains unexpected extra fields.")
        date_text = _required_text(row.get("date", ""), "date", row_number)
        if not re.fullmatch(r"\\d{4}-\\d{2}-\\d{2}", date_text):
            raise ValueError(f"Row {row_number}: date must use canonical ISO YYYY-MM-DD format.")
        try:
            match_date = date.fromisoformat(date_text)
        except ValueError:
            raise ValueError(f"Row {row_number}: date must be a valid ISO YYYY-MM-DD date.") from None
        if match_date > cutoff_date:
            excluded += 1
            continue

        matchday_text = _required_text(row.get("gw", ""), "gw", row_number)
        matchday = _nonnegative_int(matchday_text, "gw", row_number)
        if matchday < 1:
            raise ValueError(f"Row {row_number}: gw must be >= 1.")
        home = _required_text(row.get("home", ""), "home", row_number)
        away = _required_text(row.get("away", ""), "away", row_number)
        if home.casefold() == away.casefold():
            raise ValueError(f"Row {row_number}: home and away teams must differ.")
        home_goals = _nonnegative_int(row.get("ft_home", ""), "ft_home", row_number)
        away_goals = _nonnegative_int(row.get("ft_away", ""), "ft_away", row_number)
        result = _required_text(row.get("ft_result", ""), "ft_result", row_number).upper()
        expected_result = _result_code(home_goals, away_goals)
        if result not in {"H", "D", "A"} or result != expected_result:
            raise ValueError(f"Row {row_number}: ft_result disagrees with the full-time score.")
        upstream_source = _required_text(row.get("source", ""), "source", row_number)
        key = (league.lower(), match_date.isoformat(), home.casefold(), away.casefold())
        if key in seen:
            raise ValueError(f"Row {row_number}: duplicate fixture identity {key}.")
        seen.add(key)
        match_id = f"{league.lower()}:{season}:{matchday}:{match_date.isoformat()}:{home}:{away}"
        accepted.append({
            "match_id": match_id,
            "league": league.strip().lower(),
            "season": season.strip(),
            "matchday": matchday,
            "date": match_date.isoformat(),
            "home_team": home,
            "away_team": away,
            "home_goals": home_goals,
            "away_goals": away_goals,
            "result": result,
            "provider_id": provider_id,
            "upstream_source": upstream_source,
            "snapshot_id": snapshot_id,
            "source_url": source_url,
            "source_sha256": source_sha256,
            "cutoff": cutoff,
        })
        all_dates.append(match_date.isoformat())

    if not accepted:
        raise ValueError("No completed fixtures at or before the requested cutoff.")
    audit = NormalizationAudit(
        provider_id=provider_id,
        league=league.strip().lower(),
        season=season.strip(),
        cutoff=cutoff,
        raw_rows=raw_rows,
        accepted_rows=len(accepted),
        excluded_after_cutoff=excluded,
        first_match_date=min(all_dates),
        last_match_date=max(all_dates),
        source_sha256=source_sha256,
    )
    return accepted, audit


def reconcile_overlapping_sources(primary: Iterable[dict], secondary: Iterable[dict]) -> dict:
    """Compare overlapping fixture identities; score conflicts are a hard failure."""
    def index(rows: Iterable[dict]) -> dict[tuple, dict]:
        result = {}
        for row in rows:
            key = (
                str(row["league"]).lower(), str(row["date"]),
                str(row["home_team"]).casefold(), str(row["away_team"]).casefold(),
            )
            if key in result:
                raise ValueError(f"Duplicate fixture in source during reconciliation: {key}.")
            result[key] = row
        return result

    left, right = index(primary), index(secondary)
    overlap = sorted(set(left) & set(right))
    conflicts = []
    for key in overlap:
        score_left = (int(left[key]["home_goals"]), int(left[key]["away_goals"]))
        score_right = (int(right[key]["home_goals"]), int(right[key]["away_goals"]))
        if score_left != score_right:
            conflicts.append({"fixture": key, "primary_score": score_left, "secondary_score": score_right})
    if conflicts:
        raise ValueError(f"Cross-source score conflict(s): {conflicts}")
    return {
        "primary_fixtures": len(left),
        "secondary_fixtures": len(right),
        "corroborated_fixtures": len(overlap),
        "primary_only_fixtures": len(set(left) - set(right)),
        "secondary_only_fixtures": len(set(right) - set(left)),
        "conflicts": 0,
        "status": "PASS",
    }
