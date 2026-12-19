"""Run strict quality audits over canonical OpenFootball bulk-ingest outputs.

This adapter maps source-specific canonical fields to the audit contract.
It does not infer dates, kickoff timezones, observation timestamps, or scores.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from historical_match_quality_audit_v21 import audit_records, canonical_json_sha256


def to_audit_record(fixture: dict[str, Any]) -> dict[str, Any]:
    """Map one canonical fixture into the quality-audit vocabulary."""
    status_map = {
        "finished": "played",
        "scheduled": "scheduled",
        "postponed": "postponed",
        "abandoned": "abandoned",
        "cancelled": "cancelled",
        "unknown": "unknown",
    }
    full_time = fixture.get("full_time_score")
    regulation = fixture.get("regulation_score")
    if regulation is None and full_time is not None:
        regulation = full_time
    return {
        "fixture_id": fixture.get("fixture_id"),
        "competition_id": fixture.get("competition_id"),
        "season": fixture.get("season"),
        "kickoff_local_date": fixture.get("kickoff_local_date"),
        "home_team": fixture.get("home_team"),
        "away_team": fixture.get("away_team"),
        "half_time_score": fixture.get("half_time_score"),
        "regulation_score": regulation,
        "extra_time_score": fixture.get("extra_time_score"),
        "penalties_score": fixture.get("penalties_score"),
        "result_status": status_map.get(fixture.get("result_status"), fixture.get("result_status", "unknown")),
        # Deliberately do not map captured_at_utc into observed_at_utc.
        "observed_at_utc": fixture.get("source_provenance", {}).get("observed_at_utc"),
        "source_format": fixture.get("source_format"),
        "source_provenance": fixture.get("source_provenance"),
    }


def audit_canonical_file(input_path: Path, output_path: Path, *, competition_id: str, season: str) -> dict[str, Any]:
    payload = json.loads(input_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("fixtures"), list):
        raise ValueError(f"{input_path}: canonical file must contain fixtures array")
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
    parser = argparse.ArgumentParser(description="Audit one canonical OpenFootball competition-season file")
    parser.add_argument("--input-root", required=True, help="Bulk-ingest output directory")
    parser.add_argument("--output-root", required=True)
    parser.add_argument("--competition-id", required=True)
    parser.add_argument("--season", required=True)
    args = parser.parse_args(argv)
    input_path = Path(args.input_root) / "canonical" / args.competition_id / f"{args.season}.json"
    output_path = Path(args.output_root) / args.competition_id / f"{args.season}.audit.json"
    report = audit_canonical_file(
        input_path, output_path, competition_id=args.competition_id, season=args.season
    )
    print(json.dumps({
        "input": str(input_path),
        "output": str(output_path),
        "total_rows": report["total_rows"],
        "clean_rows": report["clean_rows"],
        "quarantined_rows": report["quarantined_rows"],
        "warning_rows": report["warning_rows"],
        "training_eligible_outcome_labels": len(report["training_eligible_fixture_ids"]),
        "pre_match_feature_eligible_rows": report["pre_match_feature_eligible_rows"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
