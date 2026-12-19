#!/usr/bin/env python3
"""Strict, reproducible audit for a V2.1 OpenFootball bulk-ingest ZIP artifact."""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import sys
import zipfile
from pathlib import PurePosixPath


def _is_score(value):
    return (
        isinstance(value, list)
        and len(value) == 2
        and all(isinstance(x, int) and not isinstance(x, bool) and x >= 0 for x in value)
    )


def audit_artifact(zip_path: str) -> dict:
    errors = []
    with zipfile.ZipFile(zip_path) as archive:
        names = set(archive.namelist())
        if "ingestion_manifest.json" not in names:
            raise ValueError("ingestion_manifest.json is missing")
        manifest = json.loads(archive.read("ingestion_manifest.json"))
        entries = manifest.get("entries")
        if not isinstance(entries, list):
            raise ValueError("manifest entries must be a list")
        if manifest.get("source_plan_count") != len(entries):
            errors.append("source_plan_count does not match manifest entries")
        if manifest.get("completed_count") != len(entries):
            errors.append("completed_count does not match manifest entries")
        if manifest.get("errors"):
            errors.append(f"manifest contains {len(manifest['errors'])} ingestion errors")

        entry_by_key = {}
        for entry in entries:
            key = (entry.get("competition_id"), entry.get("season"))
            if key in entry_by_key:
                errors.append(f"duplicate manifest entry: {key}")
            entry_by_key[key] = entry

        totals = collections.Counter()
        unresolved = collections.Counter()
        statuses = collections.Counter()
        ids = set()
        duplicate_ids = []
        canonical_files = 0
        raw_files = 0
        raw_hash_mismatches = []
        fixture_count_mismatches = []
        eligible_rows = 0
        score_shape_errors = []
        unknown_rows = []

        for name in sorted(names):
            if name.startswith("raw/") and not name.endswith("/"):
                raw_files += 1
            if not (name.startswith("canonical/") and name.endswith(".json")):
                continue
            canonical_files += 1
            data = json.loads(archive.read(name))
            parts = PurePosixPath(name).parts
            if len(parts) != 3:
                errors.append(f"unexpected canonical path: {name}")
                continue
            competition_id, filename = parts[1], parts[2]
            season = filename[:-5]
            key = (competition_id, season)
            entry = entry_by_key.get(key)
            if entry is None:
                errors.append(f"canonical file has no manifest entry: {name}")
            fixtures = data.get("fixtures")
            if not isinstance(fixtures, list):
                errors.append(f"fixtures is not a list: {name}")
                continue
            if data.get("competition_id") != competition_id:
                errors.append(f"competition_id mismatch: {name}")
            if data.get("fixture_count") != len(fixtures):
                fixture_count_mismatches.append(name)
            if entry and entry.get("fixture_rows") != len(fixtures):
                fixture_count_mismatches.append(name + " (manifest)")
            totals[competition_id] += len(fixtures)

            if entry:
                raw_path = entry.get("raw_output_path")
                expected_hash = entry.get("raw_source_sha256")
                if raw_path not in names:
                    errors.append(f"raw source missing: {raw_path}")
                elif hashlib.sha256(archive.read(raw_path)).hexdigest() != expected_hash:
                    raw_hash_mismatches.append(raw_path)

            for fixture in fixtures:
                fixture_id = fixture.get("fixture_id")
                if not fixture_id:
                    errors.append(f"missing fixture_id in {name}")
                else:
                    id_key = (competition_id, fixture_id)
                    if id_key in ids:
                        duplicate_ids.append(id_key)
                    ids.add(id_key)
                if fixture.get("competition_id") != competition_id:
                    errors.append(f"fixture competition mismatch: {fixture_id}")
                status = fixture.get("result_status")
                statuses[status] += 1
                if status != "finished":
                    unresolved[competition_id] += 1
                    unknown_rows.append({
                        "competition_id": competition_id,
                        "fixture_id": fixture_id,
                        "raw_score": fixture.get("raw_score"),
                        "result_status": status,
                    })
                if fixture.get("pre_match_feature_eligible") is True:
                    eligible_rows += 1

                score_keys = (
                    "full_time_score", "regulation_score",
                    "extra_time_score", "penalties_score", "half_time_score",
                )
                has_result_score = False
                for field in score_keys:
                    value = fixture.get(field)
                    if value is None:
                        continue
                    if not _is_score(value):
                        score_shape_errors.append((fixture_id, field, value))
                    elif field != "half_time_score":
                        has_result_score = True
                if status == "finished" and not has_result_score:
                    errors.append(f"finished fixture has no result score: {fixture_id}")
                if status != "finished" and has_result_score:
                    errors.append(f"unresolved fixture contains result score: {fixture_id}")

        manifest_rows = sum(int(e.get("fixture_rows", 0)) for e in entries)
        manifest_unresolved = sum(int(e.get("unresolved_outcome_rows", 0)) for e in entries)
        actual_rows = sum(totals.values())
        actual_unresolved = sum(unresolved.values())
        if canonical_files != len(entries):
            errors.append(f"canonical file count {canonical_files} != manifest entries {len(entries)}")
        if actual_rows != manifest_rows:
            errors.append(f"fixture rows {actual_rows} != manifest rows {manifest_rows}")
        if actual_unresolved != manifest_unresolved:
            errors.append(f"unresolved rows {actual_unresolved} != manifest unresolved {manifest_unresolved}")
        if duplicate_ids:
            errors.append(f"duplicate fixture IDs: {len(duplicate_ids)}")
        if raw_hash_mismatches:
            errors.append(f"raw SHA-256 mismatches: {len(raw_hash_mismatches)}")
        if fixture_count_mismatches:
            errors.append(f"fixture_count mismatches: {len(fixture_count_mismatches)}")
        if score_shape_errors:
            errors.append(f"invalid score tuple shapes: {len(score_shape_errors)}")

        return {
            "status": "pass" if not errors else "fail",
            "source_files": len(entries),
            "raw_files": raw_files,
            "canonical_files": canonical_files,
            "fixture_rows": actual_rows,
            "unresolved_outcome_rows": actual_unresolved,
            "finished_rows": statuses.get("finished", 0),
            "result_status_counts": dict(statuses),
            "per_competition_fixture_rows": dict(totals),
            "per_competition_unresolved_rows": dict(unresolved),
            "duplicate_fixture_ids": len(duplicate_ids),
            "raw_sha256_mismatches": len(raw_hash_mismatches),
            "fixture_count_mismatches": len(fixture_count_mismatches),
            "score_shape_errors": len(score_shape_errors),
            "pre_match_feature_eligible_rows": eligible_rows,
            "unknown_rows": unknown_rows,
            "errors": errors,
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact_zip", help="Path to the downloaded GitHub Actions artifact ZIP")
    parser.add_argument("--output", help="Optional JSON report path")
    args = parser.parse_args()
    report = audit_artifact(args.artifact_zip)
    rendered = json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            handle.write(rendered + "\\n")
    print(rendered)
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
