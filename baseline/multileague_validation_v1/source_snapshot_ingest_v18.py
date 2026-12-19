"""Immutable local source-snapshot archiver for LongPan V1.8.

This module deliberately does not download data or create predictions. It archives
an already-retrieved source file with provenance and a SHA-256 digest so a later,
separately reviewed adapter can supply provider data safely.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

SNAPSHOT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,79}$")
MANIFEST_NAME = "snapshot_manifest.jsonl"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_manifest(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            raise ValueError(f"Blank manifest line at {line_number}; append-only ledger is malformed.")
        row = json.loads(line)
        required = {"snapshot_id", "league", "season", "cutoff", "source_name",
                    "source_sha256", "retrieved_at_utc", "relative_path"}
        if not required.issubset(row):
            raise ValueError(f"Manifest row {line_number} is missing required fields.")
        rows.append(row)
    ids = [row["snapshot_id"] for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate snapshot_id in manifest.")
    return rows


def archive_snapshot(
    source: Path,
    archive_root: Path,
    *,
    snapshot_id: str,
    league: str,
    season: str,
    cutoff: str,
    source_name: str,
    retrieved_at_utc: str | None = None,
) -> dict:
    if not SNAPSHOT_ID_RE.fullmatch(snapshot_id):
        raise ValueError("snapshot_id must be 3-80 safe filename characters.")
    if not source.is_file():
        raise FileNotFoundError(source)
    if not league.strip() or not season.strip() or not source_name.strip():
        raise ValueError("league, season, and source_name are required.")
    # ISO date validation prevents ambiguous cutoff strings.
    datetime.strptime(cutoff, "%Y-%m-%d")

    archive_root.mkdir(parents=True, exist_ok=True)
    manifest_path = archive_root / MANIFEST_NAME
    rows = read_manifest(manifest_path)
    if any(row["snapshot_id"] == snapshot_id for row in rows):
        raise ValueError(f"snapshot_id already exists: {snapshot_id}")

    digest = sha256_file(source)
    suffix = source.suffix.lower() or ".bin"
    relative_path = Path("snapshots") / snapshot_id / f"source{suffix}"
    destination = archive_root / relative_path
    destination.parent.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(source, destination)
    if sha256_file(destination) != digest:
        destination.unlink(missing_ok=True)
        destination.parent.rmdir()
        raise IOError("Archived snapshot hash does not match source hash.")

    timestamp = retrieved_at_utc or datetime.now(timezone.utc).isoformat(timespec="seconds")
    record = {
        "snapshot_id": snapshot_id,
        "league": league.strip().lower(),
        "season": season.strip(),
        "cutoff": cutoff,
        "source_name": source_name.strip(),
        "source_sha256": digest,
        "retrieved_at_utc": timestamp,
        "relative_path": relative_path.as_posix(),
        "bytes": destination.stat().st_size,
    }
    # O_APPEND + one encoded line: never rewrite existing manifest records.
    with manifest_path.open("a", encoding="utf-8", newline="") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--archive-root", required=True, type=Path)
    parser.add_argument("--snapshot-id", required=True)
    parser.add_argument("--league", required=True)
    parser.add_argument("--season", required=True)
    parser.add_argument("--cutoff", required=True, help="Inclusive YYYY-MM-DD data cutoff")
    parser.add_argument("--source-name", required=True, help="Provider and endpoint/file identity")
    args = parser.parse_args()
    print(json.dumps(archive_snapshot(
        args.source, args.archive_root, snapshot_id=args.snapshot_id,
        league=args.league, season=args.season, cutoff=args.cutoff,
        source_name=args.source_name,
    ), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
