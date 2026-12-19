"""Deterministic team identity resolution and strict canonical-match auditing."""
from __future__ import annotations
import re
import unicodedata
from datetime import date
from collections import defaultdict
from typing import Any, Iterable

class RegistryError(ValueError):
    pass

def normalize_team_name(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RegistryError("team name must be a non-empty string")
    value = unicodedata.normalize("NFKC", value).casefold().strip()
    value = re.sub(r"[’'\x60]", "", value)
    value = re.sub(r"[^\w]+", " ", value, flags=re.UNICODE)
    return " ".join(value.split())

def build_team_index(registry: dict[str, Any]) -> dict[str, dict[str, str]]:
    teams = registry.get("teams") if isinstance(registry, dict) else None
    if not isinstance(teams, list):
        raise RegistryError("registry must contain a teams array")
    index = {}
    seen_ids = set()
    for row_no, team in enumerate(teams, start=1):
        if not isinstance(team, dict):
            raise RegistryError(f"team row {row_no} must be an object")
        team_id, canonical, aliases = team.get("team_id"), team.get("canonical_name"), team.get("aliases", [])
        if not isinstance(team_id, str) or not team_id.strip():
            raise RegistryError(f"team row {row_no} has invalid team_id")
        if team_id in seen_ids:
            raise RegistryError(f"duplicate team_id: {team_id}")
        seen_ids.add(team_id)
        if not isinstance(canonical, str) or not canonical.strip():
            raise RegistryError(f"team row {row_no} has invalid canonical_name")
        if not isinstance(aliases, list) or any(not isinstance(x, str) or not x.strip() for x in aliases):
            raise RegistryError(f"team row {row_no} aliases must be non-empty strings")
        for name in [canonical, *aliases]:
            key = normalize_team_name(name)
            existing = index.get(key)
            if existing and existing["team_id"] != team_id:
                raise RegistryError(f"ambiguous team alias {name!r}: {existing['team_id']} vs {team_id}")
            index[key] = {"team_id": team_id, "canonical_name": canonical}
    return index

def resolve_team(name: str, index: dict[str, dict[str, str]]) -> dict[str, str] | None:
    return index.get(normalize_team_name(name))

def audit_matches(matches: Iterable[dict[str, Any]], registry: dict[str, Any]) -> dict[str, Any]:
    index = build_team_index(registry)
    accepted, rejected = [], []
    duplicate_groups = defaultdict(list)
    for row_no, raw in enumerate(matches, start=1):
        errors = []
        if not isinstance(raw, dict):
            rejected.append({"row": row_no, "errors": ["match row must be an object"]})
            continue
        fields = {key: raw.get(key) for key in ("date", "competition", "home_team", "away_team", "status")}
        for field, value in fields.items():
            if not isinstance(value, str) or not value.strip():
                errors.append(f"{field} missing or invalid")
        if isinstance(fields["date"], str) and fields["date"].strip():
            try:
                date.fromisoformat(fields["date"][:10])
            except ValueError:
                errors.append("date must use ISO YYYY-MM-DD format")
        home = resolve_team(fields["home_team"], index) if isinstance(fields["home_team"], str) and fields["home_team"].strip() else None
        away = resolve_team(fields["away_team"], index) if isinstance(fields["away_team"], str) and fields["away_team"].strip() else None
        if fields["home_team"] and home is None:
            errors.append(f"unresolved home team: {fields['home_team']}")
        if fields["away_team"] and away is None:
            errors.append(f"unresolved away team: {fields['away_team']}")
        if home and away and home["team_id"] == away["team_id"]:
            errors.append("home and away resolve to the same team_id")
        hg, ag = raw.get("home_goals"), raw.get("away_goals")
        if (hg is None) != (ag is None):
            errors.append("partial score: both goal fields must be present or null")
        for field, value in (("home_goals", hg), ("away_goals", ag)):
            if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
                errors.append(f"{field} must be a non-negative integer or null")
        if isinstance(fields["status"], str) and fields["status"].strip().lower() in {"finished", "played", "ft", "full_time"} and hg is None and ag is None:
            errors.append("finished match has no full-time score")
        if errors:
            rejected.append({"row": row_no, "errors": errors})
            continue
        canonical = dict(raw)
        canonical["home_team_id"], canonical["away_team_id"] = home["team_id"], away["team_id"]
        canonical["home_team"], canonical["away_team"] = home["canonical_name"], away["canonical_name"]
        key = (fields["date"], fields["competition"], home["team_id"], away["team_id"])
        duplicate_groups[key].append(row_no)
        accepted.append(canonical)
    duplicates = [
        {"date": key[0], "competition": key[1], "home_team_id": key[2], "away_team_id": key[3], "rows": rows}
        for key, rows in duplicate_groups.items() if len(rows) > 1
    ]
    duplicate_rows = sorted({row for group in duplicates for row in group["rows"]})
    return {
        "accepted": accepted, "rejected": rejected, "duplicate_groups": duplicates,
        "duplicate_row_numbers": duplicate_rows,
        "summary": {"input_rows": len(accepted) + len(rejected), "accepted_rows": len(accepted),
                    "rejected_rows": len(rejected), "duplicate_groups": len(duplicates),
                    "duplicate_rows": len(duplicate_rows)}
    }
