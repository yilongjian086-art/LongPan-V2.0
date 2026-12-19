"""End-to-end pinned open-matchday results ingestion for LongPan V1.8."""
from __future__ import annotations

import argparse
import csv
import json
import os
import tempfile
from pathlib import Path

from match_schema_v18 import CANONICAL_COLUMNS, OPEN_MATCHDAY_REQUIRED, normalize_open_matchday_results
from provider_adapter_v18 import GitHubRawCommitAdapter, archive_payload
from source_snapshot_ingest_v18 import verify_archive

SOURCE_OWNER = "oladeeayo"
SOURCE_REPOSITORY = "open-matchday"
SOURCE_COMMIT = "9e3b6654e343f8d41039a02fdbe2032e256a904d"
SUPPORTED_SEASON = "2026-27"
SOURCE_PATHS = {
    "epl": "data/ENG_1_premier-league/results_2627.csv",
    "bundesliga": "data/GER_1_bundesliga/results_2627.csv",
}


def ingest_open_matchday(
    adapter,
    *,
    league: str,
    season: str,
    cutoff: str,
    snapshot_id: str,
    archive_root: Path,
    canonical_output: Path,
) -> dict:
    league = league.strip().lower()
    if league not in SOURCE_PATHS:
        raise ValueError(f"Unsupported league: {league}")
    if season != SUPPORTED_SEASON:
        raise ValueError(
            f"Pinned source {SOURCE_COMMIT} supports season {SUPPORTED_SEASON} only; "
            f"received {season!r}."
        )

    canonical_output = Path(canonical_output)
    audit_output = canonical_output.with_suffix(canonical_output.suffix + ".audit.json")
    if canonical_output.exists() or audit_output.exists():
        raise FileExistsError("Canonical output or audit already exists; snapshots are immutable.")

    payload = adapter.fetch()
    rows, audit = normalize_open_matchday_results(
        payload.content, league=league, season=season, cutoff=cutoff,
        snapshot_id=snapshot_id, source_url=payload.source_url,
        source_sha256=payload.sha256, provider_id="open-matchday",
    )
    archive_record = archive_payload(
        payload, archive_root, snapshot_id=snapshot_id, league=league,
        season=season, cutoff=cutoff, format="csv",
        required_columns=tuple(sorted(OPEN_MATCHDAY_REQUIRED)),
    )
    archive_integrity = verify_archive(Path(archive_root))

    canonical_output.parent.mkdir(parents=True, exist_ok=True)
    audit_output.parent.mkdir(parents=True, exist_ok=True)
    audit_payload = {
        **audit.__dict__,
        "archive_record": archive_record,
        "archive_integrity": archive_integrity,
        "canonical_rows": len(rows),
        "canonical_output": canonical_output.name,
    }

    # Stage both outputs before publishing either one. If the second rename
    # fails, roll back the first so consumers never see a canonical-only run.
    staged_csv = None
    staged_audit = None
    published_canonical = False
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=canonical_output.parent,
            prefix=".canonical-staging-", delete=False,
        ) as handle:
            staged_csv = Path(handle.name)
            writer = csv.DictWriter(handle, fieldnames=CANONICAL_COLUMNS, extrasaction="raise")
            writer.writeheader()
            writer.writerows(rows)

        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=audit_output.parent,
            prefix=".audit-staging-", delete=False,
        ) as handle:
            staged_audit = Path(handle.name)
            json.dump(audit_payload, handle, ensure_ascii=False, sort_keys=True, indent=2)
            handle.write("\\n")

        if canonical_output.exists() or audit_output.exists():
            raise FileExistsError("Canonical output or audit appeared during staging; refusing publish.")
        os.replace(staged_csv, canonical_output)
        published_canonical = True
        os.replace(staged_audit, audit_output)
    except Exception:
        if published_canonical:
            canonical_output.unlink(missing_ok=True)
        raise
    finally:
        if staged_csv is not None:
            staged_csv.unlink(missing_ok=True)
        if staged_audit is not None:
            staged_audit.unlink(missing_ok=True)
    return audit_payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--league", choices=sorted(SOURCE_PATHS), required=True)
    parser.add_argument("--season", required=True, help="Only 2026-27 is supported by the pinned source")
    parser.add_argument("--cutoff", required=True, help="Inclusive YYYY-MM-DD cutoff")
    parser.add_argument("--snapshot-id", required=True)
    parser.add_argument("--archive-root", required=True, type=Path)
    parser.add_argument("--canonical-output", required=True, type=Path)
    args = parser.parse_args()

    adapter = GitHubRawCommitAdapter(
        SOURCE_OWNER, SOURCE_REPOSITORY, SOURCE_COMMIT, SOURCE_PATHS[args.league]
    )
    result = ingest_open_matchday(
        adapter, league=args.league, season=args.season, cutoff=args.cutoff,
        snapshot_id=args.snapshot_id, archive_root=args.archive_root,
        canonical_output=args.canonical_output,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
