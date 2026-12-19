from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import pearsonr, spearmanr

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs"
REPO_ROOT = ROOT.parent.parent
sys.path.insert(0, str(REPO_ROOT / "baseline" / "laliga_pipeline_v1"))
from longpan_engine import fit_attack_defence  # noqa: E402
from elo_integrated_scoreline_v17 import fit_elo_poisson, pre_match_elo_features  # noqa: E402


def safe_correlation(x, y, method="pearson"):
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    mask = np.isfinite(x) & np.isfinite(y)
    x, y = x[mask], y[mask]
    if len(x) < 3 or np.std(x) < 1e-12 or np.std(y) < 1e-12:
        return float("nan")
    fn = pearsonr if method == "pearson" else spearmanr
    result = fn(x, y)
    return float(result.statistic if hasattr(result, "statistic") else result[0])


def split_latest_training_season(train: pd.DataFrame, train_seasons: list[str]):
    if len(train_seasons) < 2:
        raise ValueError("At least two training seasons are required for a temporal diagnostic split.")
    heldout_season = train_seasons[-1]
    fit = train[train.season != heldout_season].copy()
    holdout = train[train.season == heldout_season].copy()
    if fit.empty or holdout.empty:
        raise ValueError("Temporal diagnostic split produced an empty partition.")
    if fit.season.max() >= heldout_season:
        raise AssertionError("Temporal diagnostic training data overlaps or follows its holdout season.")
    return fit, holdout, heldout_season


def diagnose_fold(group: pd.DataFrame, season: str, train_seasons: list[str], alpha: float) -> dict:
    train = group[group.season.isin(train_seasons)].copy()
    elo_model = fit_elo_poisson(train, alpha=alpha)
    z = train.elo_diff_scaled.to_numpy(dtype=float)

    # Measure overlap between Elo and the team's attack/defence strength already
    # represented by the non-Elo model, using training data only.
    base_full = fit_attack_defence(train, alpha=alpha)
    baseline_gap = []
    for row in train.itertuples(index=False):
        lh, la = base_full.predict_lambda(row.home_team, row.away_team)
        baseline_gap.append(np.log(max(lh, 1e-12)) - np.log(max(la, 1e-12)))

    # A strict chronological pseudo-OOS check: fit the no-Elo model only on
    # earlier training seasons, then test whether Elo explains residual goal
    # difference in the most recent season that is still inside the training
    # window of the real OOS fold.
    fit_part, holdout_part, holdout_season = split_latest_training_season(train, train_seasons)
    temporal_base = fit_attack_defence(fit_part, alpha=alpha)
    residual_gap, holdout_z = [], []
    for row in holdout_part.itertuples(index=False):
        lh, la = temporal_base.predict_lambda(row.home_team, row.away_team)
        residual_gap.append((int(row.home_goals) - int(row.away_goals)) - (lh - la))
        holdout_z.append(float(row.elo_diff_scaled))

    return {
        "league": str(group.league.iloc[0]),
        "oos_season": season,
        "train_first_season": train_seasons[0],
        "train_last_season": train_seasons[-1],
        "train_seasons_count": len(train_seasons),
        "train_matches": len(train),
        "elo_beta_train_only": float(elo_model["elo_beta"]),
        "elo_beta_sign": "positive" if elo_model["elo_beta"] > 0 else ("negative" if elo_model["elo_beta"] < 0 else "zero"),
        "elo_diff_scaled_mean": float(np.mean(z)),
        "elo_diff_scaled_std": float(np.std(z, ddof=1)),
        "elo_effect_sd_log_goal_intensity": float(abs(elo_model["elo_beta"]) * np.std(z, ddof=1)),
        "corr_elo_with_baseline_strength_gap_pearson": safe_correlation(z, baseline_gap, "pearson"),
        "corr_elo_with_baseline_strength_gap_spearman": safe_correlation(z, baseline_gap, "spearman"),
        "temporal_holdout_season": holdout_season,
        "temporal_holdout_matches": len(holdout_part),
        "temporal_holdout_corr_elo_vs_residual_goal_diff_pearson": safe_correlation(holdout_z, residual_gap, "pearson"),
        "temporal_holdout_corr_elo_vs_residual_goal_diff_spearman": safe_correlation(holdout_z, residual_gap, "spearman"),
        "temporal_holdout_mean_residual_goal_diff": float(np.mean(residual_gap)),
        "diagnostic_fit_excludes_oos_season": True,
    }


def main():
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    matches = pd.read_csv(OUT / "multileague_v16_matches_clean.csv", parse_dates=["date"])
    matches["match_id"] = matches["match_id"].astype(str)
    feature_parts = []
    for _, league_group in matches.groupby("league", sort=True):
        feature_parts.append(pre_match_elo_features(league_group))
    features = pd.concat(feature_parts, ignore_index=True)
    enriched = matches.merge(features, on="match_id", how="left", validate="one_to_one")
    if enriched[["elo_diff_pre", "elo_diff_scaled"]].isna().any().any():
        raise AssertionError("Training diagnostics found missing pre-match Elo features.")

    rows = []
    for league in config["leagues"]:
        group = enriched[enriched.league == league].copy()
        for i in range(2, len(config["seasons"])):
            season = config["seasons"][i]
            train_seasons = config["seasons"][:i]
            rows.append(diagnose_fold(group, season, train_seasons, float(config["regularization_alpha"])))

    diagnostics = pd.DataFrame(rows)
    OUT.mkdir(exist_ok=True)
    diagnostics.to_csv(OUT / "multileague_v171_training_diagnostics.csv", index=False)

    summary = []
    for league, block in diagnostics.groupby("league", sort=True):
        beta = block.elo_beta_train_only.to_numpy(dtype=float)
        summary.append({
            "league": league,
            "expanding_folds": len(block),
            "positive_beta_folds": int((beta > 0).sum()),
            "negative_beta_folds": int((beta < 0).sum()),
            "beta_min": float(beta.min()),
            "beta_max": float(beta.max()),
            "beta_mean": float(beta.mean()),
            "beta_std": float(beta.std(ddof=1)),
            "mean_abs_corr_elo_vs_baseline_strength": float(block.corr_elo_with_baseline_strength_gap_pearson.abs().mean()),
            "mean_temporal_holdout_residual_corr": float(block.temporal_holdout_corr_elo_vs_residual_goal_diff_pearson.mean()),
        })
    summary_frame = pd.DataFrame(summary)

    report = [
        "# LongPan V1.7.1 - Training-only Elo stability diagnostics",
        "",
        "## Scope and leakage boundary",
        "- This is a diagnostic stage, not a model-tuning stage. No parameter values are selected from OOS performance.",
        "- The script reads the audited historical match table and recomputes causal pre-match Elo features.",
        "- For each original V1.7 expanding fold, the Elo-Poisson coefficient is re-estimated using that fold's training seasons only.",
        "- The most recent season inside each training window is held out as a temporal pseudo-OOS diagnostic: the no-Elo attack/defence model is fit only on earlier training seasons, then residual goal difference is compared with that held-out season's pre-match Elo feature.",
        "- Correlation between Elo and baseline attack/defence strength is descriptive and is not interpreted as proof of harmful multicollinearity.",
        "- This report does not read V1.7 evaluation outcomes or alter V1.6/V1.7 predictions.",
        "",
        "## League-level coefficient stability",
        summary_frame.to_string(index=False),
        "",
        "## Expanding-window training diagnostics",
        diagnostics.to_string(index=False),
        "",
        "## Interpretation guardrails",
        "- A sign change in beta is a warning that the estimated conditional contribution of Elo is not stable across training windows; it is not, by itself, proof of a data defect.",
        "- High correlation with baseline team-strength gap suggests overlapping information, but regularization and the nonlinear Poisson likelihood mean correlation alone cannot establish parameter non-identifiability.",
        "- Temporal residual correlations are based on one most-recent training season per fold and should be interpreted as diagnostic evidence, not a final hypothesis test.",
        "- Do not change K-factor, Elo home advantage, offseason carryover, regularization, or beta constraints from this diagnostic alone.",
        "",
        "## Decision",
        "Keep V1.6 as production. Use these diagnostics to decide which hypotheses deserve a separately pre-registered experiment; do not tune on the already-consumed V1.7 OOS seasons.",
    ]
    (ROOT / "V1_7_1_TRAINING_DIAGNOSTICS_REPORT.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(summary_frame.to_string(index=False))
    print(diagnostics.to_string(index=False))


if __name__ == "__main__":
    main()
