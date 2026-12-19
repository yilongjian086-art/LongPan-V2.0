"""Run strict quality audits over canonical OpenFootball league JSON outputs.

Cup Football.TXT score semantics are intentionally excluded from this adapter.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from historical_match_quality_audit_v21 import audit_records, canonical_json_sha256


def to_audit_record(fixture: dict[str, Any]) -> dict[str, Any]:
    """Map one canonical league JSON fixture into the quality-audit vocabulary."""
    if fixture.get("source_format") not in (None, "openfootball_json"):
        raise ValueError("league quality adapter refuses non-JSON/cup score semantics")
    status_map = {
        "finished": "played", "scheduled": "scheduled", "postponed": "postponed",
        "abandoned": "abandoned", "cancelled": "cancelled", "unknown": "unknown",
    }
    provenance = fixture.get("source_provenance")
    observed_at = provenance.get("observed_at_utc") if isinstance(provenance, dict) else None
    return {
        "fixture_id": fixture.get("fixture_id"),
        "competition_id": fixture.get("competition_id"),
        "season": fixture.get("season"),
        "kickoff_local_date": fixture.get("kickoff_local_date"),
        "home_team": fixture.get("home_team"),
        "away_team": fixture.get("away_team"),
        "half_time_score": fixture.get("half_time_score"),
        # JSON league FT score is the completed match score. Never substitute it
        # for a cup regulation score; cup TXT is rejected above.
        "regulation_score": fixture.get("regulation_score"),
        "extra_time_score": fixture.get("extra_time_score"),
        "penalties_score": fixture.get("penalties_score"),
        "result_status": status_map.get(fixture.get("result_status"), fixture.get("result_status", "unknown")),
        # Retrieval time is provenance, never a point-in-time observation.
        "observed_at_utc": observed_at,
        "source_format": fixture.get("source_format"),
        "source_provenance": provenance,
    }


def audit_canonical_file(input_path: Path, output_path: Path, *, competition_id: str, season: str) -> dict[str, Any]:
    payload = json.loads(input_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("fixtures"), list):
        raise ValueError(f"{input_path}: canonical file must contain fixtures array")
    if payload.get("source_format") != "openfootball_json":
        raise ValueError(f"{input_path}: league adapter only accepts openfootball_json; cup TXT needs a separate audit adapter")
    if payload.get("competition_id") != competition_id or payload.get("season") != season:
        raise ValueError(f"{input_path}: competition/season metadata mismatch")
    records = [to_audit_record(row) for row in payload["fixtures"]]
    report = audit_records(records, competition_id=competition_id, season=season)
    report["input_file"] = input_path.name
    report["input_sha256"] = canonical_json_sha256(records)
    report["source_format"] = payload.get("source_format")
    report["source_snapshot_id"] = payload.get("source_snapshot_id")
    report["source_captured_at_utc"] = payload.get("captured_at_utc")
    report["pre_match_feature_eligible_rows"] = sum(
        1 for row in payload["fixtures"] if row.get("pre_match_feature_eligible") is True
    )
    report["point_in_time_notice"] = (
        "Historical result archives are not pre-match feature snapshots. "
        "A clean result row is outcome-label eligible only; it is not a pre-match feature row."
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
    return report


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="Audit one canonical OpenFootball league JSON file")
    parser.add_argument("--input-root", required=True, help="Bulk-ingest output directory")
    parser.add_argument("--output-root", required=True)
    parser.add_argument("--competition-id", required=True)
    parser.add_argument("--season", required=True)
    args = parser.parse_args(argv)
    input_path = Path(args.input_root) / "canonical" / args.competition_id / f"{args.season}.json"
    output_path = Path(args.output_root) / args.competition_id / f"{args.season}.audit.json"
    report = audit_canonical_file(input_path, output_path, competition_id=args.competition_id, season=args.season)
    print(json.dumps({
        "input": str(input_path), "output": str(output_path),
        "total_rows": report["total_rows"], "clean_rows": report["clean_rows"],
        "quarantined_rows": report["quarantined_rows"], "warning_rows": report["warning_rows"],
        "training_eligible_outcome_labels": len(report["training_eligible_fixture_ids"]),
        "pre_match_feature_eligible_rows": report["pre_match_feature_eligible_rows"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
