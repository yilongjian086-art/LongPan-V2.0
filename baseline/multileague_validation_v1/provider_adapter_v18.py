"""Pinned-source provider adapters for the LongPan V1.8 ingestion boundary.

Network access is explicit and limited to immutable GitHub raw commit URLs.
Adapters return bytes only; schema mapping and football-specific validation remain
separate, reviewable steps. No predictions are generated here.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from source_snapshot_ingest_v18 import archive_snapshot

_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_SAFE_PART_RE = re.compile(r"^[A-Za-z0-9._-]+$")


@dataclass(frozen=True)
class ProviderPayload:
    content: bytes
    source_name: str
    source_url: str
    media_type: str
    retrieved_at_utc: str
    sha256: str


class ProviderAdapter(Protocol):
    def fetch(self) -> ProviderPayload:
        """Retrieve one immutable raw payload and return provenance metadata."""


class LocalFileAdapter:
    """Deterministic adapter for already-downloaded files and CI fixtures."""

    def __init__(self, path: Path, *, source_name: str):
        self.path = Path(path)
        self.source_name = source_name

    def fetch(self) -> ProviderPayload:
        if not self.path.is_file():
            raise FileNotFoundError(self.path)
        content = self.path.read_bytes()
        return ProviderPayload(
            content=content,
            source_name=self.source_name,
            source_url=self.path.resolve().as_uri(),
            media_type=_guess_media_type(self.path.name),
            retrieved_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            sha256=hashlib.sha256(content).hexdigest(),
        )


class GitHubRawCommitAdapter:
    """Fetch a file from raw.githubusercontent.com at a full immutable commit SHA."""

    def __init__(self, owner: str, repository: str, commit_sha: str, path: str,
                 *, timeout_seconds: int = 20):
        if not _SAFE_PART_RE.fullmatch(owner) or not _SAFE_PART_RE.fullmatch(repository):
            raise ValueError("Unsafe GitHub owner/repository identifier.")
        if not _SHA_RE.fullmatch(commit_sha):
            raise ValueError("GitHub source must be pinned to a full 40-character commit SHA.")
        parts = Path(path).parts
        if not path or path.startswith("/") or any(part in {"", ".", ".."} for part in parts):
            raise ValueError("Unsafe provider path.")
        if any(not _SAFE_PART_RE.fullmatch(part) for part in parts):
            raise ValueError("Provider path contains unsupported characters.")
        if not 1 <= timeout_seconds <= 60:
            raise ValueError("timeout_seconds must be between 1 and 60.")
        self.owner, self.repository, self.commit_sha = owner, repository, commit_sha
        self.path, self.timeout_seconds = "/".join(parts), timeout_seconds

    @property
    def url(self) -> str:
        return (f"https://raw.githubusercontent.com/{self.owner}/{self.repository}/"
                f"{self.commit_sha}/{self.path}")

    def fetch(self) -> ProviderPayload:
        request = urllib.request.Request(
            self.url, headers={"User-Agent": "LongPan-V1.8-source-ingestion/1.0"}
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                content = response.read()
                media_type = response.headers.get_content_type()
        except (urllib.error.URLError, TimeoutError) as exc:
            raise RuntimeError(f"Provider retrieval failed: {exc}") from exc
        if not content:
            raise ValueError("Provider returned an empty payload.")
        return ProviderPayload(
            content=content,
            source_name=f"github:{self.owner}/{self.repository}@{self.commit_sha}:{self.path}",
            source_url=self.url,
            media_type=media_type,
            retrieved_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            sha256=hashlib.sha256(content).hexdigest(),
        )


def _guess_media_type(filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    return {".csv": "text/csv", ".json": "application/json"}.get(suffix, "application/octet-stream")


def validate_payload(payload: ProviderPayload, *, format: str,
                     required_columns: tuple[str, ...] = ()) -> None:
    """Fail closed on empty, malformed, or structurally incomplete provider payloads."""
    if not payload.content:
        raise ValueError("Provider payload is empty.")
    if hashlib.sha256(payload.content).hexdigest() != payload.sha256:
        raise ValueError("Provider payload SHA-256 mismatch.")
    if format == "csv":
        try:
            text = payload.content.decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(text))
            headers = reader.fieldnames or []
        except (UnicodeDecodeError, csv.Error) as exc:
            raise ValueError(f"Invalid UTF-8 CSV payload: {exc}") from exc
        if not headers or len(headers) != len(set(headers)):
            raise ValueError("CSV headers are missing or duplicated.")
        missing = sorted(set(required_columns) - set(headers))
        if missing:
            raise ValueError(f"CSV schema missing required columns: {', '.join(missing)}")
        if not any(row for row in reader):
            raise ValueError("CSV payload contains no data rows.")
    elif format == "json":
        try:
            parsed = json.loads(payload.content.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Invalid JSON payload: {exc}") from exc
        if not isinstance(parsed, (dict, list)) or not parsed:
            raise ValueError("JSON root must be a non-empty object or array.")
    else:
        raise ValueError("format must be 'csv' or 'json'.")


def archive_payload(payload: ProviderPayload, archive_root: Path, *,
                    snapshot_id: str, league: str, season: str, cutoff: str,
                    format: str, required_columns: tuple[str, ...] = ()) -> dict:
    """Validate and archive an already-fetched payload without fetching twice."""
    validate_payload(payload, format=format, required_columns=required_columns)
    archive_root = Path(archive_root)
    archive_root.mkdir(parents=True, exist_ok=True)
    suffix = ".csv" if format == "csv" else ".json"
    with tempfile.NamedTemporaryFile(
        mode="wb", suffix=suffix, prefix=".provider-staging-", dir=archive_root, delete=False
    ) as handle:
        handle.write(payload.content)
        staging_path = Path(handle.name)
    try:
        record = archive_snapshot(
            staging_path, archive_root, snapshot_id=snapshot_id, league=league,
            season=season, cutoff=cutoff,
            source_name=f"{payload.source_name} | {payload.source_url}",
            retrieved_at_utc=payload.retrieved_at_utc,
        )
    finally:
        staging_path.unlink(missing_ok=True)
    if record["source_sha256"] != payload.sha256:
        raise IOError("Archived provider snapshot hash differs from fetched payload.")
    return record


def fetch_validate_archive(adapter: ProviderAdapter, archive_root: Path, *,
                           snapshot_id: str, league: str, season: str, cutoff: str,
                           format: str, required_columns: tuple[str, ...] = ()) -> dict:
    """Fetch, validate, then archive raw bytes; invalid data never enters the ledger."""
    return archive_payload(
        adapter.fetch(), archive_root, snapshot_id=snapshot_id, league=league,
        season=season, cutoff=cutoff, format=format, required_columns=required_columns,
    )
