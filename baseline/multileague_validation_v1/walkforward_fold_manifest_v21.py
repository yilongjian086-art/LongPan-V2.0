"""Create a deterministic fold manifest for strict V2.1 walk-forward experiments.

This is a planning/audit utility, not a model runner. It intentionally does not
fit models, generate forecasts, or claim prospective source-timestamp validity.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from chronological_walkforward_split_v21 import chronological_split


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_fixture_rows(rows: Any) -> list[dict[str, Any]]:
    if not isinstance(rows, list):
        raise ValueError("fixtures_json_must_be_list")
    required = ("fixture_id", "date", "home_team", "away_team", "ft_score")
    ids: set[str] = set()
    validated = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"fixture_row_{index}_must_be_object")
        missing = [key for key in required if key not in row]
        if missing:
            raise ValueError(f"fixture_row_{index}_missing_fields:{','.join(missing)}")
        fid = row["fixture_id"]
        if not isinstance(fid, str) or not fid.strip():
            raise ValueError(f"fixture_row_{index}_fixture_id_required")
        if fid in ids:
            raise ValueError(f"duplicate_fixture_id:{fid}")
        ids.add(fid)
        for key in ("home_team", "away_team"):
            if not isinstance(row[key], str) or not row[key].strip():
                raise ValueError(f"fixture_row_{index}_{key}_required")
        if row["home_team"].strip() == row["away_team"].strip():
            raise ValueError(f"fixture_row_{index}_teams_must_differ")
        score = row["ft_score"]
        if (not isinstance(score, list) or len(score) != 2
                or any(not isinstance(x, int) or isinstance(x, bool) or x < 0 for x in score)):
            raise ValueError(f"fixture_row_{index}_valid_ft_score_required")
        validated.append(row)
    return validated


def build_manifest(fixtures: list[dict[str, Any]], folds: list[dict[str, str]],
                   source_sha256: str, code_version: str) -> dict[str, Any]:
    if not isinstance(folds, list) or not folds:
        raise ValueError("folds_must_be_nonempty_list")
    if not isinstance(source_sha256, str) or len(source_sha256) != 64:
        raise ValueError("source_sha256_must_be_64_hex_characters")
    try:
        int(source_sha256, 16)
    except ValueError as exc:
        raise ValueError("source_sha256_must_be_hex") from exc
    if not isinstance(code_version, str) or not code_version.strip():
        raise ValueError("code_version_required")
    output = []
    fold_ids = set()
    for index, spec in enumerate(folds):
        if not isinstance(spec, dict):
            raise ValueError(f"fold_{index}_must_be_object")
        fold_id = spec.get("fold_id", f"fold_{index + 1:02d}")
        if not isinstance(fold_id, str) or not fold_id.strip() or fold_id in fold_ids:
            raise ValueError("fold_id_must_be_unique_nonempty")
        fold_ids.add(fold_id)
        try:
            split = chronological_split(
                fixtures, spec["train_end"], spec["test_start"], spec["test_end"]
            )
        except KeyError as exc:
            raise ValueError(f"fold_{fold_id}_missing_boundary:{exc.args[0]}") from exc
        output.append({
            "fold_id": fold_id,
            "boundaries": {
                "train_end_exclusive": split["train_end_exclusive"],
                "test_start_exclusive": split["test_start_exclusive"],
                "test_end_inclusive": split["test_end_inclusive"],
            },
            "counts": {
                "train": len(split["train"]),
                "test": len(split["test"]),
                "purged_boundary": len(split["purged_boundary_rows"]),
                "excluded_future": len(split["excluded_future_rows"]),
            },
            "fixture_ids": {
                "train": [x["fixture_id"] for x in split["train"]],
                "test": [x["fixture_id"] for x in split["test"]],
                "purged_boundary": [x["fixture_id"] for x in split["purged_boundary_rows"]],
                "excluded_future": [x["fixture_id"] for x in split["excluded_future_rows"]],
            },
            "train_test_date_overlap": False,
            "random_split_used": False,
            "limitations": split["limitations"],
        })
    return {
        "schema": "longpan_v21_walkforward_fold_manifest_v1",
        "code_version": code_version,
        "source_sha256": source_sha256,
        "fixture_count": len(fixtures),
        "folds": output,
        "status": "manifest_only_not_a_backtest",
        "model_fit_performed": False,
        "predictions_generated": False,
        "source_capture_timestamp_verified": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", required=True, type=Path,
                        help="JSON list of canonical historical fixture rows")
    parser.add_argument("--folds", required=True, type=Path,
                        help="JSON list of fold boundary objects")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--code-version", required=True,
                        help="Git commit SHA or immutable code version string")
    args = parser.parse_args()
    rows = validate_fixture_rows(_load_json(args.fixtures))
    manifest = build_manifest(rows, _load_json(args.folds), _sha256(args.fixtures),
                              args.code_version)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\\n",
                           encoding="utf-8")
    print(f"Manifest written: {args.output} ({len(manifest['folds'])} folds)")


if __name__ == "__main__":
    main()
