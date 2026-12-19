from __future__ import annotations

import argparse
import hashlib
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs"
BASELINE_CUTOFF = "2026-12-18"
BASELINE_ID = "2026-12-18-baseline"
MODELS = {"policy_a_carry_forward", "policy_b_season_regression_10", "v16_independent_poisson"}
REQUIRED = [
    "model", "league", "season", "match_id", "date", "home_team", "away_team",
    "actual_score", "actual_class", "score_matrix_json", "p_home_win", "p_draw", "p_away_win",
    "wdl_log_loss", "wdl_brier", "score_log_loss", "score_brier",
    "top_scoreline_correct", "matrix_sum", "wdl_sum",
]
MANIFEST_COLUMNS = [
    "snapshot_id", "cutoff", "source_sha256", "predictions_sha256",
    "matches_added", "cumulative_matches", "recorded_on",
]
SOURCE_FILES = [
    "team_name_aliases.csv",
    "data/epl_2026-27_results.csv",
    "data/epl_2026-27_upcoming_fixtures.csv",
    "data/bundesliga_2026-27_results.csv",
    "data/bundesliga_2026-27_upcoming_fixtures.csv",
    "data/bundesliga_2026-12-18_supplement.csv",
]


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_sha256() -> str:
    digest = hashlib.sha256()
    for relative in sorted(SOURCE_FILES):
        path = ROOT / relative
        if not path.is_file():
            raise FileNotFoundError(f"Missing source snapshot: {relative}")
        digest.update(relative.encode("utf-8") + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def validate_predictions(frame: pd.DataFrame, cutoff: str, allow_empty: bool = False) -> None:
    if frame.empty:
        if allow_empty:
            return
        raise ValueError("Prediction frame must not be empty.")
    missing = sorted(set(REQUIRED) - set(frame.columns))
    if missing:
        raise ValueError(f"Missing prediction columns: {missing}")
    data = frame.copy()
    data["model"] = data.model.astype(str)
    data["match_id"] = data.match_id.astype(str)
    dates = pd.to_datetime(data.date, errors="coerce")
    if dates.isna().any() or (dates.dt.strftime("%Y-%m-%d") > cutoff).any():
        raise ValueError(f"Invalid or post-cutoff match date (cutoff={cutoff}).")
    if not set(data.model).issubset(MODELS):
        raise ValueError("Unknown model name in monitoring predictions.")
    if data.duplicated(["model", "match_id"]).any():
        raise ValueError("Duplicate (model, match_id) rows.")
    identity_columns = ["league", "season", "date", "home_team", "away_team", "actual_score", "actual_class"]
    for match_id, group in data.groupby("match_id", sort=False):
        if len(group) != 3 or set(group.model) != MODELS:
            raise ValueError(f"{match_id}: exactly one A, B, and V1.6 row is required.")
        for col in identity_columns:
            if group[col].astype(str).nunique(dropna=False) != 1:
                raise ValueError(f"{match_id}: cross-model {col} mismatch.")
        score_parts = str(group.actual_score.iloc[0]).split("-")
        if len(score_parts) != 2:
            raise ValueError(f"{match_id}: actual_score must use HOME-AWAY format.")
        try:
            home_goals, away_goals = (int(part) for part in score_parts)
            actual_class = int(group.actual_class.iloc[0])
        except (TypeError, ValueError):
            raise ValueError(f"{match_id}: invalid actual score/class.") from None
        if home_goals < 0 or away_goals < 0:
            raise ValueError(f"{match_id}: actual score cannot be negative.")
        expected_class = 0 if home_goals > away_goals else 1 if home_goals == away_goals else 2
        if actual_class != expected_class:
            raise ValueError(f"{match_id}: actual_class does not match actual_score.")
    p = data[["p_home_win", "p_draw", "p_away_win"]].apply(pd.to_numeric, errors="coerce").to_numpy(float)
    if not np.isfinite(p).all() or (p < 0).any() or not np.allclose(p.sum(axis=1), 1, atol=1e-8, rtol=0):
        raise ValueError("W/D/L probabilities must be finite, non-negative, and sum to one.")
    for col in ["matrix_sum", "wdl_sum"]:
        values = pd.to_numeric(data[col], errors="coerce").to_numpy(float)
        if not np.isfinite(values).all() or not np.allclose(values, 1, atol=1e-8, rtol=0):
            raise ValueError(f"{col} probability integrity check failed.")
    for index, raw_matrix in enumerate(data.score_matrix_json.astype(str)):
        try:
            matrix = np.asarray(__import__("json").loads(raw_matrix), dtype=float)
        except (TypeError, ValueError):
            raise ValueError(f"Invalid score_matrix_json at row {index}.") from None
        if matrix.ndim != 2 or matrix.shape[0] == 0 or matrix.shape[1] == 0:
            raise ValueError(f"Score matrix must be non-empty and square (row {index}).")
        if not np.isfinite(matrix).all() or (matrix < 0).any():
            raise ValueError(f"Score matrix contains invalid probabilities (row {index}).")
        if not np.isclose(matrix.sum(), 1.0, atol=1e-8, rtol=0):
            raise ValueError(f"Score matrix does not sum to one (row {index}).")
        home_size, away_size = matrix.shape
        derived = np.array([
            sum(matrix[h, a] for h in range(home_size) for a in range(away_size) if h > a),
            sum(matrix[h, a] for h in range(home_size) for a in range(away_size) if h == a),
            sum(matrix[h, a] for h in range(home_size) for a in range(away_size) if h < a),
        ])
        if not np.allclose(derived, p[index], atol=1e-8, rtol=0):
            raise ValueError(f"Score matrix W/D/L totals disagree with reported probabilities (row {index}).")
    for col in ["wdl_log_loss", "wdl_brier", "score_log_loss", "score_brier"]:
        if not np.isfinite(pd.to_numeric(data[col], errors="coerce").to_numpy(float)).all():
            raise ValueError(f"{col} contains non-finite values.")


def _same_value(a, b) -> bool:
    if pd.isna(a) and pd.isna(b):
        return True
    if isinstance(a, (float, np.floating)) or isinstance(b, (float, np.floating)):
        try:
            return bool(np.isclose(float(a), float(b), atol=1e-12, rtol=0))
        except (TypeError, ValueError):
            return False
    return str(a) == str(b)


def append_only_predictions(
    baseline: pd.DataFrame,
    incremental: pd.DataFrame,
    incoming: pd.DataFrame,
    *,
    previous_cutoff: str,
    new_cutoff: str,
) -> tuple[pd.DataFrame, int]:
    validate_predictions(baseline, previous_cutoff)
    validate_predictions(incremental, new_cutoff, allow_empty=True)
    validate_predictions(incoming, new_cutoff)
    known = pd.concat([baseline, incremental], ignore_index=True)
    if known.duplicated(["model", "match_id"]).any():
        raise ValueError("Baseline and incremental ledger overlap.")
    known_rows = {
        (str(r.model), str(r.match_id)): r
        for r in known.itertuples(index=False)
    }
    columns = list(incoming.columns)
    additions = []
    for _, row in incoming.iterrows():
        key = (str(row.model), str(row.match_id))
        prior = known_rows.get(key)
        if prior is not None:
            prior_values = pd.Series(prior._asdict())
            if not all(_same_value(row[c], prior_values[c]) for c in columns):
                raise ValueError(f"Immutable prediction conflict for {key}; refusing overwrite.")
            continue
        match_date = pd.Timestamp(row.date).strftime("%Y-%m-%d")
        if match_date <= previous_cutoff:
            raise ValueError(f"New fixture {key[1]} is not later than prior cutoff {previous_cutoff}.")
        if match_date > new_cutoff:
            raise ValueError(f"New fixture {key[1]} is after proposed cutoff {new_cutoff}.")
        additions.append(row.to_dict())
    added = pd.DataFrame(additions, columns=columns)
    updated = pd.concat([incremental, added], ignore_index=True)
    if updated.duplicated(["model", "match_id"]).any():
        raise ValueError("Append would create duplicate incremental rows.")
    validate_predictions(pd.concat([baseline, updated], ignore_index=True), new_cutoff)
    return updated, int(added.match_id.nunique()) if not added.empty else 0


def append_snapshot_record(manifest: pd.DataFrame, record: dict) -> pd.DataFrame:
    if set(MANIFEST_COLUMNS) - set(record):
        raise ValueError("Snapshot manifest record is incomplete.")
    if not manifest.empty:
        if manifest.snapshot_id.astype(str).duplicated().any():
            raise ValueError("Duplicate snapshot IDs in existing manifest.")
        same = manifest[manifest.snapshot_id.astype(str) == str(record["snapshot_id"])]
        if not same.empty:
            old = same.iloc[0]
            if all(_same_value(old[c], record[c]) for c in MANIFEST_COLUMNS):
                return manifest.copy()
            raise ValueError("Snapshot ID already exists with different metadata.")
        if str(record["cutoff"]) <= max(manifest.cutoff.astype(str)):
            raise ValueError("New snapshot cutoff must be later than the previous cutoff.")
        if int(record["matches_added"]) <= 0:
            raise ValueError("A new snapshot must add at least one fixture.")
    return pd.concat([manifest, pd.DataFrame([record], columns=MANIFEST_COLUMNS)], ignore_index=True)


def cumulative_summary(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (model, league), block in frame.groupby(["model", "league"], sort=True):
        rows.append({
            "model": str(model),
            "league": str(league),
            "matches": int(block.match_id.nunique()),
            "wdl_log_loss": float(block.wdl_log_loss.mean()),
            "wdl_brier": float(block.wdl_brier.mean()),
            "score_log_loss": float(block.score_log_loss.mean()),
            "score_brier": float(block.score_brier.mean()),
            "top_scoreline_accuracy": float(block.top_scoreline_correct.astype(float).mean()),
        })
    for model, block in frame.groupby("model", sort=True):
        rows.append({
            "model": str(model),
            "league": "OVERALL",
            "matches": int(block.match_id.nunique()),
            "wdl_log_loss": float(block.wdl_log_loss.mean()),
            "wdl_brier": float(block.wdl_brier.mean()),
            "score_log_loss": float(block.score_log_loss.mean()),
            "score_brier": float(block.score_brier.mean()),
            "top_scoreline_accuracy": float(block.top_scoreline_correct.astype(float).mean()),
        })
    return pd.DataFrame(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize or append the immutable V1.7.7 prospective monitoring ledger.")
    parser.add_argument("--incoming", help="CSV of new, complete A/B/V1.6 prediction triplets.")
    parser.add_argument("--snapshot-id", help="Unique ID for an incoming immutable snapshot.")
    parser.add_argument("--cutoff", help="New completed-match cutoff YYYY-MM-DD.")
    parser.add_argument("--recorded-on", help="Retrieval date YYYY-MM-DD.")
    args = parser.parse_args()

    OUT.mkdir(exist_ok=True)
    baseline_path = OUT / "multileague_v175_prospective_predictions.csv"
    incremental_path = OUT / "multileague_v177_incremental_predictions.csv"
    manifest_path = OUT / "multileague_v177_snapshot_manifest.csv"
    summary_path = OUT / "multileague_v177_cumulative_summary.csv"

    baseline = pd.read_csv(baseline_path)
    validate_predictions(baseline, BASELINE_CUTOFF)
    if len(baseline) != 804 or baseline.match_id.nunique() != 268:
        raise AssertionError("V1.7.5 seed must contain 268 fixtures and 804 predictions.")

    incremental = pd.read_csv(incremental_path) if incremental_path.exists() else pd.DataFrame(columns=baseline.columns)
    manifest = pd.read_csv(manifest_path) if manifest_path.exists() else pd.DataFrame(columns=MANIFEST_COLUMNS)
    baseline_hash = file_sha256(baseline_path)

    if manifest.empty:
        manifest = append_snapshot_record(manifest, {
            "snapshot_id": BASELINE_ID,
            "cutoff": BASELINE_CUTOFF,
            "source_sha256": source_sha256(),
            "predictions_sha256": baseline_hash,
            "matches_added": 268,
            "cumulative_matches": 268,
            "recorded_on": "2026-12-19",
        })
    else:
        seed = manifest[manifest.snapshot_id.astype(str) == BASELINE_ID]
        if len(seed) != 1 or str(seed.iloc[0].predictions_sha256) != baseline_hash:
            raise AssertionError("Immutable V1.7.5 seed prediction file has changed.")

    if args.incoming:
        if not args.snapshot_id or not args.cutoff:
            raise ValueError("--incoming requires --snapshot-id and --cutoff.")
        incoming_path = Path(args.incoming)
        incoming = pd.read_csv(incoming_path)
        previous_cutoff = max(manifest.cutoff.astype(str))
        incremental, matches_added = append_only_predictions(
            baseline, incremental, incoming,
            previous_cutoff=previous_cutoff, new_cutoff=args.cutoff,
        )
        if matches_added == 0:
            raise ValueError("Incoming snapshot adds no new fixtures.")
        cumulative_count = baseline.match_id.nunique() + incremental.match_id.nunique()
        manifest = append_snapshot_record(manifest, {
            "snapshot_id": args.snapshot_id,
            "cutoff": args.cutoff,
            "source_sha256": source_sha256(),
            "predictions_sha256": file_sha256(incoming_path),
            "matches_added": matches_added,
            "cumulative_matches": int(cumulative_count),
            "recorded_on": args.recorded_on or date.today().isoformat(),
        })

    cumulative = pd.concat([baseline, incremental], ignore_index=True)
    latest_cutoff = max(manifest.cutoff.astype(str))
    validate_predictions(cumulative, latest_cutoff)
    incremental.to_csv(incremental_path, index=False)
    manifest.to_csv(manifest_path, index=False)
    cumulative_summary(cumulative).to_csv(summary_path, index=False)
    print(f"Monitoring cutoff: {latest_cutoff}")
    print(f"Cumulative fixtures: {cumulative.match_id.nunique()}")
    print(f"New incremental fixtures: {incremental.match_id.nunique()}")
    print(cumulative_summary(cumulative).to_string(index=False))


if __name__ == "__main__":
    main()
