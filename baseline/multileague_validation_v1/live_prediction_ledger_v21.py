"""V2.1 immutable live-prediction and post-match review ledger primitives.

This module is experimental and intentionally independent of the V1.6 production
pipeline. It validates records and appends JSONL events; it never predicts or tunes.
"""
from __future__ import annotations

import json
import math
import os
from datetime import datetime
from pathlib import Path
from typing import Any

RESULT_KEYS = ("home", "draw", "away")
TOLERANCE = 1e-8


def _aware_iso(value: Any, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be a valid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone offset")
    if parsed.utcoffset().total_seconds() != 0:
        raise ValueError(f"{field} must be expressed in UTC (+00:00)")


def _finite_probability(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be numeric")
    number = float(value)
    if not math.isfinite(number) or number < 0 or number > 1:
        raise ValueError(f"{field} must be finite and between 0 and 1")
    return number


def validate_prediction_record(record: dict[str, Any]) -> dict[str, Any]:
    """Validate a frozen pre-match prediction record; return the original mapping."""
    if not isinstance(record, dict):
        raise ValueError("prediction record must be an object")
    required = {
        "record_type", "prediction_id", "fixture_id", "competition", "season",
        "home_team", "away_team", "kickoff_utc", "cutoff_utc", "created_at_utc",
        "source_snapshot_ids", "feature_schema_version", "model_version",
        "parameter_set_hash", "data_quality", "wdl_probabilities",
        "score_matrix", "abstention_reasons",
    }
    missing = sorted(required - record.keys())
    if missing:
        raise ValueError(f"prediction record missing fields: {', '.join(missing)}")
    if record["record_type"] != "prediction":
        raise ValueError("record_type must be 'prediction'")
    for field in ("prediction_id", "fixture_id", "competition", "season",
                  "home_team", "away_team", "feature_schema_version",
                  "model_version", "parameter_set_hash", "data_quality"):
        if not isinstance(record[field], str) or not record[field].strip():
            raise ValueError(f"{field} must be a non-empty string")
    for field in ("kickoff_utc", "cutoff_utc", "created_at_utc"):
        _aware_iso(record[field], field)
    kickoff = datetime.fromisoformat(record["kickoff_utc"].replace("Z", "+00:00"))
    cutoff = datetime.fromisoformat(record["cutoff_utc"].replace("Z", "+00:00"))
    created = datetime.fromisoformat(record["created_at_utc"].replace("Z", "+00:00"))
    if cutoff > kickoff or created < cutoff:
        raise ValueError("cutoff must not be after kickoff and record creation must not precede cutoff")
    if not isinstance(record["source_snapshot_ids"], list) or not all(
        isinstance(item, str) and item.strip() for item in record["source_snapshot_ids"]
    ):
        raise ValueError("source_snapshot_ids must be a list of non-empty strings")
    if not isinstance(record["abstention_reasons"], list) or not all(
        isinstance(item, str) for item in record["abstention_reasons"]
    ):
        raise ValueError("abstention_reasons must be a list of strings")

    wdl = record["wdl_probabilities"]
    if not isinstance(wdl, dict) or set(wdl) != set(RESULT_KEYS):
        raise ValueError("wdl_probabilities must contain exactly home, draw, away")
    wdl_values = [_finite_probability(wdl[key], f"wdl_probabilities.{key}") for key in RESULT_KEYS]
    if abs(sum(wdl_values) - 1.0) > TOLERANCE:
        raise ValueError("W/D/L probabilities must sum to 1")

    matrix = record["score_matrix"]
    if not isinstance(matrix, list) or not matrix:
        raise ValueError("score_matrix must be a non-empty 2D list")
    width = None
    matrix_values: list[float] = []
    for row_index, row in enumerate(matrix):
        if not isinstance(row, list) or not row:
            raise ValueError("score_matrix rows must be non-empty lists")
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise ValueError("score_matrix must be rectangular")
        for column_index, cell in enumerate(row):
            matrix_values.append(_finite_probability(cell, f"score_matrix[{row_index}][{column_index}]"))
    if abs(sum(matrix_values) - 1.0) > TOLERANCE:
        raise ValueError("score_matrix probabilities must sum to 1")

    derived = {
        "home": sum(matrix[i][j] for i in range(len(matrix)) for j in range(len(matrix[i])) if i > j),
        "draw": sum(matrix[i][j] for i in range(len(matrix)) for j in range(len(matrix[i])) if i == j),
        "away": sum(matrix[i][j] for i in range(len(matrix)) for j in range(len(matrix[i])) if i < j),
    }
    for key in RESULT_KEYS:
        if abs(float(wdl[key]) - derived[key]) > TOLERANCE:
            raise ValueError(f"W/D/L probability {key} disagrees with score_matrix")
    return record


def validate_review_record(record: dict[str, Any]) -> dict[str, Any]:
    """Validate a post-match review event linked to an immutable prediction."""
    if not isinstance(record, dict):
        raise ValueError("review record must be an object")
    required = {"record_type", "review_id", "prediction_id", "reviewed_at_utc",
                "actual_home_goals", "actual_away_goals", "actual_result"}
    missing = sorted(required - record.keys())
    if missing:
        raise ValueError(f"review record missing fields: {', '.join(missing)}")
    if record["record_type"] != "review":
        raise ValueError("record_type must be 'review'")
    for field in ("review_id", "prediction_id", "actual_result"):
        if not isinstance(record[field], str) or not record[field].strip():
            raise ValueError(f"{field} must be a non-empty string")
    _aware_iso(record["reviewed_at_utc"], "reviewed_at_utc")
    for field in ("actual_home_goals", "actual_away_goals"):
        value = record[field]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{field} must be a non-negative integer")
    expected = ("home" if record["actual_home_goals"] > record["actual_away_goals"]
                else "away" if record["actual_home_goals"] < record["actual_away_goals"]
                else "draw")
    if record["actual_result"] != expected:
        raise ValueError("actual_result disagrees with actual score")
    return record


def read_jsonl_ledger(path: Path) -> list[dict[str, Any]]:
    """Read and strictly validate a JSONL ledger; malformed or blank lines fail closed."""
    if path.is_symlink():
        raise ValueError("ledger path must not be a symlink")
    if not path.exists():
        return []
    if not path.is_file():
        raise ValueError("ledger path must be a regular file")
    records: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    prediction_ids: set[str] = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            raise ValueError(f"blank ledger line at {line_number}")
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON at ledger line {line_number}") from exc
        if not isinstance(record, dict):
            raise ValueError(f"ledger line {line_number} must contain an object")
        if record.get("record_type") == "prediction":
            validate_prediction_record(record)
            key = ("prediction", record["prediction_id"])
        elif record.get("record_type") == "review":
            validate_review_record(record)
            if record["prediction_id"] not in prediction_ids:
                raise ValueError(f"review references unknown prediction_id at ledger line {line_number}")
            key = ("review", record["review_id"])
        else:
            raise ValueError(f"unknown record_type at ledger line {line_number}")
        if key in seen:
            raise ValueError(f"duplicate ledger record identity: {key[1]}")
        seen.add(key)
        if record["record_type"] == "prediction":
            prediction_ids.add(record["prediction_id"])
        records.append(record)
    return records


def append_ledger_record(path: Path, record: dict[str, Any]) -> None:
    """Append one validated event. Existing corruption and duplicate IDs fail closed."""
    if record.get("record_type") == "prediction":
        validate_prediction_record(record)
        identity = record["prediction_id"]
    elif record.get("record_type") == "review":
        validate_review_record(record)
        identity = record["review_id"]
    else:
        raise ValueError("record_type must be prediction or review")
    existing = read_jsonl_ledger(path)
    identity_field = "prediction_id" if record["record_type"] == "prediction" else "review_id"
    if any(item["record_type"] == record["record_type"] and item[identity_field] == identity
           for item in existing):
        raise ValueError(f"duplicate ledger record identity: {identity}")
    if record["record_type"] == "review" and not any(
        item["record_type"] == "prediction" and item["prediction_id"] == record["prediction_id"]
        for item in existing
    ):
        raise ValueError(f"review references unknown prediction_id: {record['prediction_id']}")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError("ledger path must not be a symlink")
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(path, flags, 0o600)
    try:
        payload = (json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
        offset = 0
        while offset < len(payload):
            offset += os.write(descriptor, payload[offset:])
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
