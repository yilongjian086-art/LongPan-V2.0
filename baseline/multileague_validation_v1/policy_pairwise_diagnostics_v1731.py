from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs"
POLICY_B = "season_regression_10"
POLICY_C = "season_regression_10_absence_extra_10"
BOOTSTRAP_REPLICATES = 20_000
BOOTSTRAP_SEED = 20261219

METRICS = {
    "wdl_log_loss": ("elo_wdl_log_loss", "loss", "positive means policy B has lower loss"),
    "wdl_brier": ("elo_wdl_brier", "loss", "positive means policy B has lower loss"),
    "score_log_loss": ("elo_score_log_loss", "loss", "positive means policy B has lower loss"),
    "score_brier": ("elo_score_brier", "loss", "positive means policy B has lower loss"),
    "top_scoreline_accuracy": (
        "elo_top_scoreline_correct",
        "accuracy",
        "positive means policy C has higher accuracy",
    ),
}


def paired_season_deltas(predictions: pd.DataFrame) -> pd.DataFrame:
    required = {
        "policy", "league", "season", "match_id",
        *[column for column, _, _ in METRICS.values()],
    }
    missing = required - set(predictions.columns)
    if missing:
        raise ValueError(f"Missing prediction columns: {sorted(missing)}")

    selected = predictions[predictions.policy.isin([POLICY_B, POLICY_C])].copy()
    if selected.duplicated(["policy", "league", "season", "match_id"]).any():
        raise ValueError("Policy fixture keys must be unique.")

    rows = []
    for (league, season), group in selected.groupby(["league", "season"], sort=True):
        b = group[group.policy == POLICY_B].set_index("match_id")
        c = group[group.policy == POLICY_C].set_index("match_id")
        if len(b) == 0 or set(b.index) != set(c.index):
            raise AssertionError(f"Unpaired fixtures for {league}/{season}.")
        row = {
            "league": league,
            "season": season,
            "matches": len(b),
        }
        for metric, (column, direction, _) in METRICS.items():
            b_values = b[column].astype(float)
            c_values = c[column].astype(float)
            if direction == "accuracy":
                row[f"{metric}_delta_c_minus_b"] = float(c_values.mean() - b_values.mean())
            else:
                row[f"{metric}_delta_c_minus_b"] = float(c_values.mean() - b_values.mean())
        rows.append(row)
    result = pd.DataFrame(rows)
    if result.empty:
        raise AssertionError("No paired league-season blocks found.")
    return result


def cluster_bootstrap(
    season_deltas: pd.DataFrame,
    metric: str,
    *,
    replicates: int = BOOTSTRAP_REPLICATES,
    seed: int = BOOTSTRAP_SEED,
) -> tuple[float, float, float]:
    column = f"{metric}_delta_c_minus_b"
    values = season_deltas[column].to_numpy(dtype=float)
    if len(values) < 2:
        raise ValueError("At least two season clusters are required.")
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(values), size=(replicates, len(values)))
    boot = values[draws].mean(axis=1)
    return float(values.mean()), float(np.quantile(boot, 0.025)), float(np.quantile(boot, 0.975))


def main() -> None:
    predictions = pd.read_csv(OUT / "multileague_v173_predictions.csv")
    season_deltas = paired_season_deltas(predictions)
    bootstrap_rows = []
    for league, block in season_deltas.groupby("league", sort=True):
        for metric, (_, direction, interpretation) in METRICS.items():
            point, low, high = cluster_bootstrap(
                block,
                metric,
                seed=BOOTSTRAP_SEED + (0 if league == "bundesliga" else 100) + list(METRICS).index(metric),
            )
            bootstrap_rows.append({
                "league": league,
                "metric": metric,
                "delta_c_minus_b": point,
                "ci95_low": low,
                "ci95_high": high,
                "direction": direction,
                "interpretation": interpretation,
                "season_clusters": int(len(block)),
                "bootstrap_replicates": BOOTSTRAP_REPLICATES,
            })

    bootstrap = pd.DataFrame(bootstrap_rows)
    OUT.mkdir(exist_ok=True)
    season_deltas.to_csv(OUT / "multileague_v173_pairwise_season_deltas.csv", index=False)
    bootstrap.to_csv(OUT / "multileague_v173_pairwise_bootstrap.csv", index=False)

    report = [
        "# LongPan V1.7.3.1 - Direct comparison of season-regression policies",
        "",
        "## Purpose",
        "- Compare policy B (10% annual regression toward 1500) directly with policy C (the same 10% regression plus additional 10% shrinkage for teams absent in the previous season).",
        "- This is a diagnostic of the incremental absence rule, not a new model-selection search.",
        "- No parameters, model coefficients, or policy definitions are changed.",
        "- Paired comparisons use identical match IDs and complete league-season blocks.",
        "",
        "## Sign convention",
        "- For loss metrics, delta is C minus B; positive values mean policy B has lower (better) loss.",
        "- For top-scoreline accuracy, delta is C minus B; positive values mean policy C has higher accuracy.",
        "- Bootstrap resamples complete validation seasons within each league (20,000 replicates). Only seven season clusters are available per league, so intervals are descriptive and low-powered.",
        "",
        "## League-season paired deltas",
        season_deltas.to_string(index=False),
        "",
        "## Paired season-block bootstrap",
        bootstrap.to_string(index=False),
        "",
        "## Interpretation boundary",
        "- This diagnostic does not touch 2025-26 and cannot be used as final out-of-time evidence.",
        "- The extra absence shrinkage rule is not eligible for promotion unless it demonstrates a repeatable incremental benefit over policy B.",
    ]
    (ROOT / "V1_7_3_1_POLICY_PAIRWISE_REPORT.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(bootstrap.to_string(index=False))


if __name__ == "__main__":
    main()
