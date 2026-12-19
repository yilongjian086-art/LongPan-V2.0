from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs"
CLASS_COLUMNS = ["p_home_win", "p_draw", "p_away_win"]
BASELINE_COLUMNS = ["baseline_p_home_win", "baseline_p_draw", "baseline_p_away_win"]


def per_match_losses(probabilities: np.ndarray, outcomes: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    p = np.clip(np.asarray(probabilities, dtype=float), 1e-15, 1.0)
    p = p / p.sum(axis=1, keepdims=True)
    y = np.asarray(outcomes, dtype=int)
    one_hot = np.eye(3)[y]
    log_loss = -np.log(p[np.arange(len(y)), y])
    brier = ((p - one_hot) ** 2).sum(axis=1)
    return log_loss, brier


def paired_bootstrap_ci(
    model_values: np.ndarray,
    baseline_values: np.ndarray,
    *,
    seed: int = 20261219,
    replicates: int = 20000,
    batch_size: int = 250,
) -> tuple[float, float, float]:
    """Percentile CI for paired mean(model loss - baseline loss)."""
    delta = np.asarray(model_values, dtype=float) - np.asarray(baseline_values, dtype=float)
    n = len(delta)
    if n == 0:
        raise ValueError("Cannot bootstrap an empty sample.")
    rng = np.random.default_rng(seed)
    boot_means = np.empty(replicates, dtype=float)
    offset = 0
    while offset < replicates:
        size = min(batch_size, replicates - offset)
        indices = rng.integers(0, n, size=(size, n))
        boot_means[offset:offset + size] = delta[indices].mean(axis=1)
        offset += size
    low, high = np.quantile(boot_means, [0.025, 0.975])
    return float(delta.mean()), float(low), float(high)


def evaluate_group(group: pd.DataFrame, scope_type: str, scope: str, seed: int) -> dict:
    outcomes = group["actual_class"].to_numpy(dtype=int)
    model = group[CLASS_COLUMNS].to_numpy(dtype=float)
    baseline = group[BASELINE_COLUMNS].to_numpy(dtype=float)
    model_ll, model_br = per_match_losses(model, outcomes)
    base_ll, base_br = per_match_losses(baseline, outcomes)
    ll_delta, ll_low, ll_high = paired_bootstrap_ci(model_ll, base_ll, seed=seed)
    br_delta, br_low, br_high = paired_bootstrap_ci(model_br, base_br, seed=seed + 1)
    return {
        "scope_type": scope_type,
        "scope": scope,
        "matches": len(group),
        "poisson_log_loss": float(model_ll.mean()),
        "frequency_baseline_log_loss": float(base_ll.mean()),
        "log_loss_delta_model_minus_baseline": ll_delta,
        "log_loss_delta_ci95_low": ll_low,
        "log_loss_delta_ci95_high": ll_high,
        "poisson_brier": float(model_br.mean()),
        "frequency_baseline_brier": float(base_br.mean()),
        "brier_delta_model_minus_baseline": br_delta,
        "brier_delta_ci95_low": br_low,
        "brier_delta_ci95_high": br_high,
        "poisson_accuracy": float((model.argmax(axis=1) == outcomes).mean()),
        "frequency_baseline_accuracy": float((baseline.argmax(axis=1) == outcomes).mean()),
    }


def build_comparison(predictions: pd.DataFrame) -> pd.DataFrame:
    required = {"league", "season", "actual_class", *CLASS_COLUMNS, *BASELINE_COLUMNS}
    missing = required - set(predictions.columns)
    if missing:
        raise ValueError(f"Prediction file missing columns: {sorted(missing)}")
    rows = []
    rows.append(evaluate_group(predictions, "overall", "ALL", 20261219))
    for league_index, (league, league_group) in enumerate(predictions.groupby("league", sort=True)):
        rows.append(evaluate_group(league_group, "league", league, 20261220 + league_index * 100))
        for season_index, (season, season_group) in enumerate(league_group.groupby("season", sort=True)):
            rows.append(evaluate_group(
                season_group, "league_season", f"{league}/{season}",
                20261300 + league_index * 100 + season_index,
            ))
    return pd.DataFrame(rows)


def main() -> None:
    prediction_path = OUT / "multileague_v16_rolling_predictions.csv"
    predictions = pd.read_csv(prediction_path)
    comparison = build_comparison(predictions)
    output_path = OUT / "multileague_v16_frequency_comparison.csv"
    comparison.to_csv(output_path, index=False)
    print(comparison.to_string(index=False))
    print(f"Saved: {output_path}")


if __name__ == "__main__":
    main()
