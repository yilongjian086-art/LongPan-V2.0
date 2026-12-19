"""Immutable local source-snapshot archiver for LongPan V1.8.

This module deliberately does not download data or create predictions. It archives
an already-retrieved source file with provenance and a SHA-256 digest so a later,
separately reviewed adapter can supply provider data safely.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

SNAPSHOT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,79}$")
MANIFEST_NAME = "snapshot_manifest.jsonl"


def fsync_directory(path: Path) -> None:
    """Persist directory-entry changes on filesystems that support directory fsync."""
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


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
    # Require canonical ISO dates and timezone-aware retrieval timestamps.
    parsed_cutoff = datetime.strptime(cutoff, "%Y-%m-%d")
    if parsed_cutoff.strftime("%Y-%m-%d") != cutoff:
        raise ValueError("cutoff must use canonical YYYY-MM-DD format.")
    timestamp = retrieved_at_utc or datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        parsed_timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("retrieved_at_utc must be a valid ISO-8601 timestamp.") from exc
    if parsed_timestamp.tzinfo is None or parsed_timestamp.utcoffset() is None:
        raise ValueError("retrieved_at_utc must include a timezone offset.")
    if parsed_timestamp.utcoffset().total_seconds() != 0:
        raise ValueError("retrieved_at_utc must be expressed in UTC (+00:00).")
    timestamp = parsed_timestamp.astimezone(timezone.utc).isoformat(timespec="seconds")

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
    try:
        shutil.copyfile(source, destination)
        if sha256_file(destination) != digest:
            raise IOError("Archived snapshot hash does not match source hash.")
        with destination.open("rb") as archived_handle:
            os.fsync(archived_handle.fileno())
        fsync_directory(destination.parent)
    except Exception:
        destination.unlink(missing_ok=True)
        try:
            destination.parent.rmdir()
        except OSError:
            pass
        raise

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
    # One O_APPEND write avoids interleaving records from concurrent ingesters.
    # fsync makes a successful return durable; a short write fails closed and is
    # detected as a malformed append-only ledger on the next read.
    encoded_record = (json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
    descriptor = os.open(manifest_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    try:
        written = os.write(descriptor, encoded_record)
        if written != len(encoded_record):
            raise IOError("Manifest append was incomplete; archive integrity requires review.")
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    fsync_directory(archive_root)
    return record


def verify_archive(archive_root: Path) -> dict:
    """Verify every manifest entry resolves inside the archive and matches its hash/size."""
    archive_root = Path(archive_root)
    manifest_path = archive_root / MANIFEST_NAME
    # An absent, empty, or symlinked manifest is not a valid archive. Returning
    # PASS for zero records would silently turn missing evidence into success.
    if manifest_path.is_symlink():
        raise ValueError("Archive manifest must not be a symlink.")
    if not manifest_path.exists():
        raise FileNotFoundError(f"Archive manifest is missing: {manifest_path}")
    if not manifest_path.is_file():
        raise ValueError("Archive manifest must be a regular file.")
    rows = read_manifest(manifest_path)
    if not rows:
        raise ValueError("Archive manifest is empty; no snapshots can be verified.")
    snapshots_root = archive_root / "snapshots"
    if snapshots_root.is_symlink():
        raise ValueError("Snapshots directory must not be a symlink.")
    if not snapshots_root.is_dir():
        raise FileNotFoundError(f"Snapshots directory is missing: {snapshots_root}")
    root = archive_root.resolve()
    verified = []
    expected_paths: set[str] = set()
    expected_directories: set[str] = set()
    for index, row in enumerate(rows, start=1):
        snapshot_id = str(row["snapshot_id"])
        if not SNAPSHOT_ID_RE.fullmatch(snapshot_id):
            raise ValueError(f"Manifest row {index}: invalid snapshot_id.")
        relative = Path(str(row["relative_path"]))
        relative_key = relative.as_posix()
        if (relative.is_absolute() or ".." in relative.parts or
                len(relative.parts) != 3 or relative.parts[0] != "snapshots"):
            raise ValueError(f"Manifest row {index}: unsafe relative_path.")
        if relative.parts[1] != snapshot_id or relative.parts[2] in {"", ".", ".."}:
            raise ValueError(f"Manifest row {index}: relative_path does not match snapshot_id.")
        if relative_key in expected_paths:
            raise ValueError(f"Manifest row {index}: duplicate relative_path.")
        expected_paths.add(relative_key)
        expected_directories.add(relative.parent.as_posix())
        target = (archive_root / relative).resolve()
        if not target.is_relative_to(root):
            raise ValueError(f"Manifest row {index}: snapshot path escapes archive root.")
        if not target.is_file():
            raise FileNotFoundError(f"Manifest row {index}: archived snapshot is missing: {relative}")
        expected_hash = str(row["source_sha256"])
        if not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
            raise ValueError(f"Manifest row {index}: invalid SHA-256 format.")
        actual_hash = sha256_file(target)
        if actual_hash != expected_hash:
            raise IOError(f"Manifest row {index}: snapshot SHA-256 mismatch.")
        actual_bytes = target.stat().st_size
        if "bytes" in row and row["bytes"] != actual_bytes:
            raise IOError(f"Manifest row {index}: snapshot byte-size mismatch.")
        verified.append(row["snapshot_id"])

    if snapshots_root.exists():
        for candidate in snapshots_root.rglob("*"):
            if candidate.is_symlink():
                raise ValueError(f"Untracked symlink in snapshot archive: {candidate.relative_to(archive_root)}")
            relative_key = candidate.relative_to(archive_root).as_posix()
            if candidate.is_dir() and relative_key not in expected_directories:
                raise ValueError(f"Unmanifested snapshot directory: {relative_key}")
            if candidate.is_file() and relative_key not in expected_paths:
                raise ValueError(f"Unmanifested snapshot file: {relative_key}")
    return {"status": "PASS", "snapshots_checked": len(verified), "snapshot_ids": verified}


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
