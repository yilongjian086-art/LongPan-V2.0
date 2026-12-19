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

from elo_integrated_scoreline_v17 import fit_elo_poisson, predict_lambdas  # noqa: E402
from elo_season_transition_v173 import pre_match_elo_features_policy  # noqa: E402
from prospective_validation_v175 import load_training  # noqa: E402
from run_multileague_v16 import load_aliases  # noqa: E402

ALPHA = 0.08
POLICIES = {
    "policy_a_carry_forward": {"base_decay": 0.0, "absence_extra_decay": 0.0},
    "policy_b_season_regression_10": {"base_decay": 0.10, "absence_extra_decay": 0.0},
}
TRAIN_LAST_SEASON = "2025-26"
MIN_WINDOW_SEASONS = 3
MODEL_COLUMNS = ["match_id", "season", "date", "home_team", "away_team", "home_goals", "away_goals"]


def build_expanding_windows(seasons: list[str], min_window_seasons: int = MIN_WINDOW_SEASONS) -> list[list[str]]:
    if len(seasons) < min_window_seasons:
        raise ValueError("Not enough training seasons for expanding-window diagnostics.")
    if seasons != sorted(seasons):
        raise AssertionError("Training seasons must be chronologically ordered.")
    return [seasons[:end + 1] for end in range(min_window_seasons - 1, len(seasons))]


def validate_training_only(matches: pd.DataFrame) -> None:
    seasons = set(matches["season"].astype(str))
    if "2026-27" in seasons or max(seasons) > TRAIN_LAST_SEASON:
        raise AssertionError("V1.7.6 may use training data only through 2025-26.")
    if matches.empty:
        raise ValueError("Training-only diagnostic received no matches.")


def safe_correlation(x, y, method: str = "pearson") -> float:
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    mask = np.isfinite(x) & np.isfinite(y)
    x, y = x[mask], y[mask]
    if len(x) < 3 or np.std(x) < 1e-12 or np.std(y) < 1e-12:
        return float("nan")
    fn = pearsonr if method == "pearson" else spearmanr
    result = fn(x, y)
    return float(result.statistic if hasattr(result, "statistic") else result[0])


def count_sign_switches(values) -> int:
    signs = [int(np.sign(float(value))) for value in values if np.isfinite(float(value)) and float(value) != 0]
    return sum(left != right for left, right in zip(signs, signs[1:]))


def diagnose_window(group: pd.DataFrame, seasons: list[str], policy_name: str, policy: dict) -> dict:
    window = group[group.season.isin(seasons)].copy()
    if set(window.season.astype(str)) != set(seasons):
        raise AssertionError("Expanding window does not contain the exact frozen season set.")
    features = pre_match_elo_features_policy(
        window,
        seasons,
        base_decay=float(policy["base_decay"]),
        absence_extra_decay=float(policy["absence_extra_decay"]),
    )
    enriched = window.merge(
        features,
        on=["match_id", "league", "season"],
        how="left",
        validate="one_to_one",
    )
    if enriched["elo_diff_scaled"].isna().any():
        raise AssertionError("Missing causal pre-match Elo feature.")
    model = fit_elo_poisson(enriched, alpha=ALPHA)
    beta = float(model["elo_beta"])
    if not np.isfinite(beta):
        raise AssertionError("Non-finite Elo beta in training-only diagnostic.")

    elo_gap = enriched.elo_diff_scaled.to_numpy(dtype=float)
    baseline_strength_gap = []
    for row in enriched.itertuples(index=False):
        # Setting the Elo difference to zero isolates the fitted attack/defence
        # component from the same model; this is a descriptive overlap check.
        lambda_home, lambda_away = predict_lambdas(
            model, row.home_team, row.away_team, 0.0
        )
        baseline_strength_gap.append(
            np.log(max(float(lambda_home), 1e-12)) - np.log(max(float(lambda_away), 1e-12))
        )

    latest_season = seasons[-1]
    return {
        "policy": policy_name,
        "league": str(group.league.iloc[0]),
        "window_end_season": latest_season,
        "first_training_season": seasons[0],
        "last_training_season": seasons[-1],
        "training_season_count": len(seasons),
        "training_matches": len(enriched),
        "elo_beta": beta,
        "elo_beta_sign": "positive" if beta > 0 else ("negative" if beta < 0 else "zero"),
        "elo_diff_scaled_mean": float(np.mean(elo_gap)),
        "elo_diff_scaled_std": float(np.std(elo_gap, ddof=1)),
        "elo_effect_sd_log_goal_intensity": float(abs(beta) * np.std(elo_gap, ddof=1)),
        "corr_elo_with_fitted_attack_defence_gap_pearson": safe_correlation(
            elo_gap, baseline_strength_gap, "pearson"
        ),
        "corr_elo_with_fitted_attack_defence_gap_spearman": safe_correlation(
            elo_gap, baseline_strength_gap, "spearman"
        ),
        "training_only": True,
        "test_season_loaded": False,
    }


def summarize_folds(folds: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (league, policy), block in folds.groupby(["league", "policy"], sort=True):
        ordered = block.sort_values("window_end_season")
        betas = ordered.elo_beta.to_numpy(dtype=float)
        rows.append({
            "league": league,
            "policy": policy,
            "expanding_windows": len(ordered),
            "training_first_season": ordered.first_training_season.iloc[0],
            "training_last_season": ordered.last_training_season.iloc[-1],
            "beta_mean": float(np.mean(betas)),
            "beta_std": float(np.std(betas, ddof=1)),
            "beta_min": float(np.min(betas)),
            "beta_max": float(np.max(betas)),
            "beta_mean_absolute": float(np.mean(np.abs(betas))),
            "positive_beta_windows": int((betas > 0).sum()),
            "negative_beta_windows": int((betas < 0).sum()),
            "beta_sign_switches": count_sign_switches(betas),
            "final_beta": float(betas[-1]),
            "mean_elo_effect_sd_log_goal_intensity": float(ordered.elo_effect_sd_log_goal_intensity.mean()),
            "mean_elo_baseline_gap_corr_pearson": float(ordered.corr_elo_with_fitted_attack_defence_gap_pearson.mean()),
            "mean_elo_baseline_gap_corr_spearman": float(ordered.corr_elo_with_fitted_attack_defence_gap_spearman.mean()),
        })
    return pd.DataFrame(rows)


def compare_policies(summary: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for league in sorted(summary.league.unique()):
        a = summary[(summary.league == league) & (summary.policy == "policy_a_carry_forward")].iloc[0]
        b = summary[(summary.league == league) & (summary.policy == "policy_b_season_regression_10")].iloc[0]
        rows.append({
            "league": league,
            "beta_std_A": float(a.beta_std),
            "beta_std_B": float(b.beta_std),
            "beta_std_delta_B_minus_A": float(b.beta_std - a.beta_std),
            "sign_switches_A": int(a.beta_sign_switches),
            "sign_switches_B": int(b.beta_sign_switches),
            "sign_switches_delta_B_minus_A": int(b.beta_sign_switches - a.beta_sign_switches),
            "mean_abs_beta_A": float(a.beta_mean_absolute),
            "mean_abs_beta_B": float(b.beta_mean_absolute),
            "final_beta_A": float(a.final_beta),
            "final_beta_B": float(b.final_beta),
            "interpretation": "descriptive_only_no_policy_selection",
        })
    return pd.DataFrame(rows)


def main() -> None:
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    aliases = load_aliases(ROOT / "team_name_aliases.csv")
    matches, training_audit = load_training(config, aliases)
    validate_training_only(matches)
    seasons = [*config["seasons"], "2025-26"]
    if set(matches.season.astype(str)) != set(seasons):
        raise AssertionError("Training dataset must cover exactly 2015-16 through 2025-26.")
    windows = build_expanding_windows(seasons)

    rows = []
    for league, group in matches.groupby("league", sort=True):
        for policy_name, policy in POLICIES.items():
            for window_seasons in windows:
                rows.append(diagnose_window(group, window_seasons, policy_name, policy))

    folds = pd.DataFrame(rows)
    summary = summarize_folds(folds)
    comparison = compare_policies(summary)
    OUT.mkdir(exist_ok=True)
    folds.to_csv(OUT / "multileague_v176_training_beta_folds.csv", index=False)
    summary.to_csv(OUT / "multileague_v176_training_beta_summary.csv", index=False)
    comparison.to_csv(OUT / "multileague_v176_policy_comparison.csv", index=False)
    training_audit.to_csv(OUT / "multileague_v176_2025_26_training_audit.csv", index=False)

    report = [
        "# LongPan V1.7.6 - Training-only Elo beta stability diagnostics",
        "",
        "## Frozen boundary",
        "- Uses only 2015-16 through 2025-26 training matches (7,546 total).",
        "- No 2026-27 results or fixtures are loaded by this diagnostic.",
        "- Expanding windows begin at 2015-16 through 2017-18 and extend one season at a time through 2025-26.",
        "- Policies compared: A carry-forward and B 10% offseason regression toward Elo 1500.",
        "- Elo K=20, home advantage=65, initial Elo=1500, scale=400, Poisson alpha=0.08.",
        "- No parameter search, no model changes, and no production promotion.",
        "",
        "## 2025-26 source audit",
        training_audit.to_string(index=False),
        "",
        "## Fold-level beta path",
        folds.to_string(index=False),
        "",
        "## Policy stability summary",
        summary.to_string(index=False),
        "",
        "## Descriptive A/B comparison",
        comparison.to_string(index=False),
        "",
        "The beta standard deviation, sign-switch count, and feature-overlap correlations are descriptive diagnostics across expanding training windows. They are not independent season-level significance tests and must not be used to tune hyperparameters.",
        "",
        "## Production boundary",
        "V1.6 independent Poisson remains the production baseline. V1.7.6 is a training-only diagnostic.",
    ]
    (ROOT / "V1_7_6_TRAINING_ONLY_BETA_STABILITY_REPORT.md").write_text(
        "\n".join(report) + "\n", encoding="utf-8"
    )
    print(summary.to_string(index=False))
    print(comparison.to_string(index=False))


if __name__ == "__main__":
    main()
