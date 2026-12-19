from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs"
POISSON = ["p_home_win", "p_draw", "p_away_win"]
MODELS = {
    "elo": ["elo_p_home_win", "elo_p_draw", "elo_p_away_win"],
    "frequency": ["baseline_p_home_win", "baseline_p_draw", "baseline_p_away_win"],
    "poisson_calibrated": ["cal_p_home_win", "cal_p_draw", "cal_p_away_win"],
}


def per_match_losses(probabilities: np.ndarray, outcomes: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    p = np.asarray(probabilities, dtype=float)
    y = np.asarray(outcomes, dtype=int)
    if p.ndim != 2 or p.shape[1] != 3 or len(p) != len(y) or len(y) == 0:
        raise ValueError("Expected aligned non-empty three-class probabilities and outcomes.")
    if not np.isfinite(p).all() or (p < 0).any():
        raise ValueError("Probabilities must be finite and non-negative.")
    p = np.clip(p, 1e-15, 1.0)
    p = p / p.sum(axis=1, keepdims=True)
    one_hot = np.eye(3)[y]
    return -np.log(p[np.arange(len(y)), y]), ((p - one_hot) ** 2).sum(axis=1)


def season_cluster_sums(
    group: pd.DataFrame,
    model_columns: list[str],
    metric: str,
) -> tuple[list[str], np.ndarray, np.ndarray]:
    """Return paired Poisson-minus-model loss sums, grouped by league-season cluster."""
    seasons = []
    sums = []
    counts = []
    for (league, season), block in group.groupby(["league", "season"], sort=True):
        outcomes = block["actual_class"].to_numpy(dtype=int)
        left_ll, left_br = per_match_losses(block[POISSON].to_numpy(dtype=float), outcomes)
        right_ll, right_br = per_match_losses(block[model_columns].to_numpy(dtype=float), outcomes)
        left, right = (left_ll, right_ll) if metric == "log_loss" else (left_br, right_br)
        seasons.append(f"{league}/{season}")
        sums.append(float((left - right).sum()))
        counts.append(len(block))
    return seasons, np.asarray(sums, dtype=float), np.asarray(counts, dtype=float)


def stratified_season_block_ci(
    group: pd.DataFrame,
    model_columns: list[str],
    metric: str,
    *,
    seed: int,
    replicates: int = 20000,
) -> tuple[float, float, float, int]:
    """
    Paired cluster bootstrap: resample whole seasons with replacement within each
    league. Every match in a selected league-season block stays together.
    The overall estimate is pooled by match count across league strata.
    """
    if metric not in {"log_loss", "brier"}:
        raise ValueError("metric must be log_loss or brier")
    rng = np.random.default_rng(seed)
    point_sum = 0.0
    point_count = 0.0
    bootstrap_sum = np.zeros(replicates, dtype=float)
    bootstrap_count = np.zeros(replicates, dtype=float)
    total_clusters = 0

    for _, league_group in group.groupby("league", sort=True):
        labels, sums, counts = season_cluster_sums(league_group, model_columns, metric)
        cluster_count = len(labels)
        if cluster_count < 2:
            raise ValueError("At least two league-season clusters are required per league.")
        total_clusters += cluster_count
        point_sum += sums.sum()
        point_count += counts.sum()

        sampled = rng.integers(0, cluster_count, size=(replicates, cluster_count))
        bootstrap_sum += sums[sampled].sum(axis=1)
        bootstrap_count += counts[sampled].sum(axis=1)

    if point_count <= 0 or (bootstrap_count <= 0).any():
        raise ValueError("Bootstrap received no matches.")
    point = point_sum / point_count
    estimates = bootstrap_sum / bootstrap_count
    low, high = np.quantile(estimates, [0.025, 0.975])
    return float(point), float(low), float(high), total_clusters


def compare_scope(group: pd.DataFrame, scope_type: str, scope: str, seed: int, replicates: int) -> dict:
    row = {
        "scope_type": scope_type,
        "scope": scope,
        "matches": int(len(group)),
        "league_season_clusters": int(group[["league", "season"]].drop_duplicates().shape[0]),
        "resampling_unit": "whole_league_season",
        "stratification": "within_league",
        "bootstrap_replicates": replicates,
    }
    for index, (model_name, columns) in enumerate(MODELS.items()):
        for metric_index, metric in enumerate(["log_loss", "brier"]):
            delta, low, high, clusters = stratified_season_block_ci(
                group, columns, metric,
                seed=seed + index * 100 + metric_index, replicates=replicates,
            )
            prefix = f"poisson_minus_{model_name}_{metric}"
            row[f"{prefix}_delta"] = delta
            row[f"{prefix}_ci95_low"] = low
            row[f"{prefix}_ci95_high"] = high
            row[f"{prefix}_clusters"] = clusters
    return row


def build_block_comparisons(predictions: pd.DataFrame, replicates: int = 20000) -> pd.DataFrame:
    required = {
        "league", "season", "actual_class", *POISSON,
        *(column for columns in MODELS.values() for column in columns),
    }
    missing = required - set(predictions.columns)
    if missing:
        raise ValueError(f"Predictions missing required columns: {sorted(missing)}")
    if replicates < 1000:
        raise ValueError("Use at least 1,000 bootstrap replicates.")
    rows = [compare_scope(predictions, "overall", "ALL", 20261229, replicates)]
    for index, (league, group) in enumerate(predictions.groupby("league", sort=True)):
        rows.append(compare_scope(group, "league", league, 20261300 + index * 100, replicates))
    return pd.DataFrame(rows)


def main() -> None:
    predictions = pd.read_csv(OUT / "multileague_v16_predictions.csv")
    replicates = 20000
    results = build_block_comparisons(predictions, replicates=replicates)
    path = OUT / "multileague_v16_season_block_bootstrap.csv"
    results.to_csv(path, index=False)
    print(results.to_string(index=False))
    report_path = ROOT / "V1_6_ELO_CALIBRATION_REPORT.md"
    report = report_path.read_text(encoding="utf-8").splitlines() if report_path.exists() else ["# LongPan V1.6"]
    report += [
        "",
        "## Season-block bootstrap (clustered inference)",
        "",
        f"- Resampling unit: complete league-season blocks; {replicates:,} paired bootstrap replicates.",
        "- Seasons are sampled with replacement within each league. All matches in a sampled season remain together, and the overall estimate is pooled by match count.",
        "- This addresses within-season match dependence better than treating every match as independent. There are only eight OOS season clusters per league, so cluster intervals remain an estimate with limited cluster count.",
        "",
        "| Scope | Challenger | Clusters | Matches | Poisson−challenger LL delta (95% CI) | Poisson−challenger Brier delta (95% CI) |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for row in results.itertuples(index=False):
        for challenger in ["elo", "frequency", "poisson_calibrated"]:
            ll = getattr(row, f"poisson_minus_{challenger}_log_loss_delta")
            ll_low = getattr(row, f"poisson_minus_{challenger}_log_loss_ci95_low")
            ll_high = getattr(row, f"poisson_minus_{challenger}_log_loss_ci95_high")
            br = getattr(row, f"poisson_minus_{challenger}_brier_delta")
            br_low = getattr(row, f"poisson_minus_{challenger}_brier_ci95_low")
            br_high = getattr(row, f"poisson_minus_{challenger}_brier_ci95_high")
            report.append(
                f"| {row.scope} | {challenger} | {row.league_season_clusters} | {row.matches} | "
                f"{ll:+.6f} [{ll_low:+.6f}, {ll_high:+.6f}] | "
                f"{br:+.6f} [{br_low:+.6f}, {br_high:+.6f}] |"
            )
    report += [
        "",
        "Negative Poisson-minus-challenger values favor Poisson; positive values favor the challenger. These are the primary season-clustered intervals for V1.6. Match-level paired intervals in the comparison CSV are retained as descriptive secondary results.",
    ]
    report_path.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"Saved season-block bootstrap results and updated report: {path}")


if __name__ == "__main__":
    main()
