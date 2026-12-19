"""Strict row-level historical match quality audit; no repair or imputation."""
from collections import Counter, defaultdict
from datetime import date
import hashlib, json, re

TEAM_RE = re.compile(r"^[\\wÀ-ž][\\wÀ-ž .&'’()/-]{0,79}$", re.UNICODE)
SCORE_FIELDS = ("half_time_score", "regulation_score", "extra_time_score", "penalties_score")
STATUSES = {"played", "scheduled", "postponed", "abandoned", "cancelled", "unknown"}

def valid_score(v):
    return isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= 30 for x in v)

def audit_records(records, *, competition_id, season):
    issues = defaultdict(list)
    ids = Counter(r.get("fixture_id") for r in records if r.get("fixture_id") is not None)
    identities = Counter((r.get("competition_id"), r.get("season"), r.get("kickoff_local_date"), r.get("home_team"), r.get("away_team")) for r in records)
    teams = set()
    for i, r in enumerate(records):
        if r.get("competition_id") != competition_id: issues[i].append("competition_mismatch")
        if r.get("season") != season: issues[i].append("season_mismatch")
        fid = r.get("fixture_id")
        if not isinstance(fid, str) or not fid.strip(): issues[i].append("missing_fixture_id")
        elif ids[fid] > 1: issues[i].append("duplicate_fixture_id")
        try:
            if not isinstance(r.get("kickoff_local_date"), str): raise ValueError()
            date.fromisoformat(r["kickoff_local_date"])
        except ValueError: issues[i].append("invalid_local_date")
        for side in ("home", "away"):
            team = r.get(side + "_team")
            if not isinstance(team, str) or not TEAM_RE.fullmatch(team.strip()): issues[i].append("invalid_" + side + "_team_name")
            else: teams.add(team.strip())
        h, a = r.get("home_team"), r.get("away_team")
        if isinstance(h, str) and isinstance(a, str) and h.strip().casefold() == a.strip().casefold(): issues[i].append("same_home_away_team")
        status = r.get("result_status", "unknown")
        if status not in STATUSES: issues[i].append("invalid_result_status")
        score_present = False
        for field in SCORE_FIELDS:
            value = r.get(field)
            if value is not None:
                if not valid_score(value): issues[i].append("invalid_" + field)
                else: score_present = True
        if status == "played" and r.get("regulation_score") is None: issues[i].append("played_without_regulation_score")
        if status in {"scheduled", "postponed", "cancelled", "abandoned"} and score_present: issues[i].append("score_on_non_final_status")
        if r.get("extra_time_score") is not None and r.get("regulation_score") is None: issues[i].append("extra_time_without_regulation_score")
        if r.get("penalties_score") is not None and r.get("extra_time_score") is None: issues[i].append("penalties_without_extra_time_score")
        ts = r.get("observed_at_utc")
        if ts is not None and (not isinstance(ts, str) or not ts.endswith("Z")): issues[i].append("observed_at_not_utc_z")
        identity = (r.get("competition_id"), r.get("season"), r.get("kickoff_local_date"), r.get("home_team"), r.get("away_team"))
        if identities[identity] > 1: issues[i].append("duplicate_fixture_identity")
    clean = [i for i in range(len(records)) if not issues[i]]
    quarantined = [i for i in range(len(records)) if issues[i]]
    played_scored = sum(1 for r in records if r.get("result_status") == "played" and valid_score(r.get("regulation_score")))
    duplicate_identity_count = sum(1 for n in identities.values() if n > 1)
    return {
        "schema_version": "longpan.historical_match_quality_audit.v21.0",
        "competition_id": competition_id, "season": season, "total_rows": len(records),
        "clean_rows": len(clean), "quarantined_rows": len(quarantined),
        "played_rows_with_regulation_score": played_scored,
        "score_coverage": round(played_scored / len(records), 6) if records else 0.0,
        "unique_team_names": len(teams),
        "duplicate_fixture_id_count": sum(n-1 for n in ids.values() if n > 1),
        "duplicate_fixture_identity_count": duplicate_identity_count,
        "rows": [{"index": i, "fixture_id": records[i].get("fixture_id"), "status": "clean" if i in clean else "quarantined", "issues": sorted(set(issues[i]))} for i in range(len(records))],
        "training_eligible_fixture_ids": [records[i]["fixture_id"] for i in clean if records[i].get("result_status") == "played" and valid_score(records[i].get("regulation_score"))],
        "policy": {"no_score_imputation": True, "no_team_name_fuzzy_merge": True, "no_timezone_inference": True, "no_post_match_feature_backfill": True, "quarantined_rows_excluded_from_training": True}
    }

def canonical_json_sha256(records):
    payload = json.dumps(records, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
