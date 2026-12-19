"""Conservative parser for OpenFootball Football.TXT cup result archives.

Cup score notation is preserved verbatim. Regulation, extra-time and penalty
scores are only normalized where the source notation is unambiguous.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timezone
from typing import Any

MATCH_RE = re.compile(
    r"^\s*(?:(?P<time>\d{1,2}:\d{2})\s+)?"
    r"(?P<home>.+?)\s{2,}v\s+(?P<away>.+?)\s{2,}(?P<score>.+?)\s*$"
)
RESULT_RE = re.compile(
    r"^\s*(?:(?P<time>\d{1,2}:\d{2})\s+)?"
    r"(?P<home>.+?)\s{2,}"
    r"(?P<score>(?:\d{1,2}-\d{1,2}|-)"
    r"(?:\s+pen\.\s+\d{1,2}-\d{1,2})?"
    r"(?:\s+a\.e\.t\.)?(?:\s+\([^)]*\))?)"
    r"\s{2,}(?P<away>.+?)\s*$"
)
SCORE_RE = re.compile(r"(?P<score>\d{1,2}-\d{1,2})")
DATE_RE = re.compile(r"^(?P<weekday>[A-Za-z]{3})\s+(?P<month>[A-Za-z]{3})\s+(?P<day>\d{1,2})(?:\s+(?P<year>\d{4}))?$")


def _captured(value: str) -> str:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError) as exc:
        raise ValueError("captured_at_utc must be ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None or parsed.utcoffset().total_seconds() != 0:
        raise ValueError("captured_at_utc must include UTC timezone")
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")


def _pairs(text: str) -> list[list[int]]:
    return [[int(a), int(b)] for a, b in re.findall(r"(?<!\d)(\d{1,2})-(\d{1,2})(?!\d)", text)]


def _parse_score(raw: str) -> dict[str, Any]:
    if raw.strip() == "-":
        return {
            "regulation_score": None, "half_time_score": None,
            "extra_time_score": None, "penalties_score": None,
            "score_status": "unknown", "raw_score": raw,
        }
    pairs = _pairs(raw)
    if not pairs:
        return {
            "regulation_score": None, "half_time_score": None,
            "extra_time_score": None, "penalties_score": None,
            "score_status": "unparsed", "raw_score": raw,
        }

    has_pen = "pen." in raw.lower()
    has_et = "a.e.t." in raw.lower()
    regulation = half_time = extra_time = penalties = None

    if has_pen:
        pen_match = re.search(r"(\d{1,2}-\d{1,2})\s+pen\.", raw, re.I)
        et_match = re.search(r"(\d{1,2}-\d{1,2})\s+a\.e\.t\.", raw, re.I)
        if pen_match:
            penalties = _pairs(pen_match.group(1))[0]
        if et_match:
            extra_time = _pairs(et_match.group(1))[0]
        bracket = re.search(r"\(([^)]*)\)", raw)
        bracket_pairs = _pairs(bracket.group(1)) if bracket else []
        if len(bracket_pairs) >= 2:
            regulation, half_time = bracket_pairs[0], bracket_pairs[1]
        elif len(bracket_pairs) == 1 and not has_et:
            regulation = bracket_pairs[0]
        status = "penalties"
    elif has_et:
        et_match = re.search(r"(\d{1,2}-\d{1,2})\s+a\.e\.t\.", raw, re.I)
        if et_match:
            extra_time = _pairs(et_match.group(1))[0]
        bracket = re.search(r"\(([^)]*)\)", raw)
        bracket_pairs = _pairs(bracket.group(1)) if bracket else []
        if len(bracket_pairs) >= 2:
            regulation, half_time = bracket_pairs[0], bracket_pairs[1]
        status = "extra_time"
    else:
        regulation = pairs[0]
        bracket = re.search(r"\(([^)]*)\)", raw)
        bracket_pairs = _pairs(bracket.group(1)) if bracket else []
        if bracket_pairs:
            half_time = bracket_pairs[0]
        status = "regulation"

    return {
        "regulation_score": regulation,
        "half_time_score": half_time,
        "extra_time_score": extra_time,
        "penalties_score": penalties,
        "score_status": status,
        "raw_score": raw,
    }


def parse_football_txt(
    text: str,
    *,
    competition_id: str,
    season: str,
    source_snapshot_id: str,
    source_repository: str,
    source_commit_sha: str,
    source_path: str,
    captured_at_utc: str,
) -> dict[str, Any]:
    for name, value in (
        ("competition_id", competition_id), ("season", season),
        ("source_snapshot_id", source_snapshot_id),
        ("source_repository", source_repository), ("source_commit_sha", source_commit_sha),
        ("source_path", source_path),
    ):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} is required")
    captured = _captured(captured_at_utc)
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Football.TXT source text is empty")

    title = None
    current_round = None
    date_context = None
    resolved_date = None
    fixtures = []
    seen = set()
    for line_number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("= ") and title is None:
            title = stripped[2:].strip()
            continue
        if stripped.startswith("▪"):
            current_round = stripped.lstrip("▪").strip()
            continue
        date_match = DATE_RE.match(stripped)
        if date_match:
            date_context = stripped
            month = datetime.strptime(date_match.group("month"), "%b").month
            season_start, season_end = (int(x) for x in season.split("-", 1))
            end_year = season_end if season_end > 99 else 2000 + season_end
            year = int(date_match.group("year")) if date_match.group("year") else (
                season_start if month >= 7 else end_year
            )
            candidate = date(year, month, int(date_match.group("day")))
            weekday = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}[date_match.group("weekday").title()]
            resolved_date = candidate.isoformat() if candidate.weekday() == weekday else None
            continue
        awarded = "[awarded]" in line.lower()
        parse_line = re.sub(r"\s*\[awarded\]\s*$", "", line, flags=re.I)
        match = RESULT_RE.match(parse_line) or MATCH_RE.match(parse_line)
        if not match:
            no_score = re.match(
                r"^\s*(?:(?P<time>\d{1,2}:\d{2})\s+)?(?P<home>.+?)\s{2,}v\s+(?P<away>.+?)\s*$",
                parse_line,
            )
            if not no_score:
                continue
            match = no_score
            raw_score = "-"
        else:
            raw_score = match.group("score").strip()
        home = match.group("home").strip()
        away = match.group("away").strip()
        if not home or not away:
            raise ValueError(f"invalid team identity at line {line_number}")
        score = _parse_score(raw_score)
        identity = {
            "competition_id": competition_id, "season": season,
            "date_context": date_context, "time": match.group("time"),
            "round": current_round, "home": home, "away": away,
            "raw_score": raw_score,
        }
        digest = hashlib.sha256(
            json.dumps(identity, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        fixture_id = f"oftxt:{digest[:24]}"
        if fixture_id in seen:
            raise ValueError(f"duplicate fixture identity: {fixture_id}")
        seen.add(fixture_id)
        fixtures.append({
            "fixture_id": fixture_id,
            "competition_id": competition_id,
            "season": season,
            "round_name": current_round,
            "kickoff_date_raw": date_context,
            "kickoff_local_date": resolved_date,
            "kickoff_local_time": match.groupdict().get("time"),
            "kickoff_timezone": None,
            "kickoff_utc": None,
            "home_team": home,
            "away_team": away,
            **score,
            "awarded_result": awarded,
            "result_status": "awarded" if awarded else ("finished" if score["score_status"] not in ("unparsed", "unknown") else "unknown"),
            "source_provenance": {
                "source_snapshot_id": source_snapshot_id,
                "source_repository": source_repository,
                "source_commit_sha": source_commit_sha,
                "source_path": source_path,
                "captured_at_utc": captured,
                "published_at_utc": None,
                "observed_at_utc": None,
                "raw_source_line_number": line_number,
            },
            "pre_match_feature_eligible": False,
            "pre_match_ineligibility_reason": "Historical result archive has no point-in-time observation timestamp or verified kickoff timezone.",
        })

    if not fixtures:
        raise ValueError("no parseable fixture rows found in Football.TXT source")
    return {
        "schema_version": "longpan.fixture.v21.0",
        "source_format": "openfootball_football_txt",
        "source_name": title,
        "competition_id": competition_id,
        "season": season,
        "source_snapshot_id": source_snapshot_id,
        "captured_at_utc": captured,
        "fixture_count": len(fixtures),
        "fixtures": fixtures,
    }
