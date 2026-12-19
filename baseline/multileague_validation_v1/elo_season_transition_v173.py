from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs"
REPO_ROOT = ROOT.parent.parent
sys.path.insert(0, str(REPO_ROOT / "baseline" / "laliga_pipeline_v1"))

from longpan_engine import fit_attack_defence, score_matrix  # noqa: E402
from elo_integrated_scoreline_v17 import (  # noqa: E402
    INITIAL_RATING,
    actual_class,
    fit_elo_poisson,
    matrix_wdl,
    padded_score_brier,
    predict_lambdas,
    wdl_losses,
)

# Pre-registered, fixed policies. No values are selected after looking at
# validation outcomes.
POLICIES = {
    "carry_forward": {"base_decay": 0.0, "absence_extra_decay": 0.0},
    "season_regression_10": {"base_decay": 0.10, "absence_extra_decay": 0.0},
    "season_regression_10_absence_extra_10": {
        "base_decay": 0.10,
        "absence_extra_decay": 0.10,
    },
}
MIN_TRAIN_SEASONS = 3
BOOTSTRAP_REPLICATES = 20000
BOOTSTRAP_SEED = 20261231


def pre_match_elo_features_policy(
    matches: pd.DataFrame,
    seasons: list[str],
    *,
    base_decay: float,
    absence_extra_decay: float,
) -> pd.DataFrame:
    """Build causal pre-match Elo features under one fixed season-boundary policy.

    At a season boundary, all known ratings receive base decay toward 1500.
    Teams absent from the immediately previous season receive the additional
    decay. Same-date fixtures all use the same pre-date ratings.
    """
    required = {
        "league", "season", "match_id", "date", "home_team", "away_team",
        "home_goals", "away_goals",
    }
    missing = required - set(matches.columns)
    if missing:
        raise ValueError(f"Missing Elo policy feature columns: {sorted(missing)}")
    for value, name in [
        (base_decay, "base_decay"),
        (absence_extra_decay, "absence_extra_decay"),
    ]:
        if not np.isfinite(value) or value < 0 or value >= 1:
            raise ValueError(f"{name} must be in [0, 1).")

    frame = matches.copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="raise")
    if frame["match_id"].duplicated().any():
        raise ValueError("match_id must be unique when building policy features.")
    season_order = {season: i for i, season in enumerate(seasons)}
    if not set(frame["season"]).issubset(season_order):
        raise ValueError("Match data contains a season outside the declared order.")

    output = []
    for league, league_frame in frame.groupby("league", sort=True):
        ratings: dict[str, float] = {}
        previous_active: set[str] = set()
        ordered_seasons = sorted(league_frame["season"].unique(), key=season_order.get)
        for season in ordered_seasons:
            season_frame = league_frame[league_frame.season == season].copy()
            active = set(season_frame.home_team) | set(season_frame.away_team)
            known = set(ratings)
            for team in known:
                decay = base_decay
                if team not in previous_active:
                    decay = 1.0 - (1.0 - base_decay) * (1.0 - absence_extra_decay)
                ratings[team] = INITIAL_RATING + (ratings[team] - INITIAL_RATING) * (1.0 - decay)

            ordered = season_frame.sort_values(["date", "match_id"])
            for date, day in ordered.groupby("date", sort=True):
                updates = []
                for row in day.itertuples(index=False):
                    home_rating = ratings.setdefault(row.home_team, INITIAL_RATING)
                    away_rating = ratings.setdefault(row.away_team, INITIAL_RATING)
                    diff = home_rating - away_rating
                    output.append({
                        "match_id": str(row.match_id),
                        "league": str(league),
                        "season": str(season),
                        "elo_home_pre": float(home_rating),
                        "elo_away_pre": float(away_rating),
                        "elo_diff_pre": float(diff),
                        "elo_diff_scaled": float(diff / 400.0),
                        "elo_feature_date": pd.Timestamp(date).date().isoformat(),
                    })
                    outcome = actual_class(int(row.home_goals), int(row.away_goals))
                    updates.append((row.home_team, row.away_team, outcome))
                for home, away, outcome in updates:
                    # Same fixed Elo update rule as V1.7; only the season
                    # boundary carryover policy differs between experiments.
                    from elo_integrated_scoreline_v17 import update_elo
                    update_elo(ratings, home, away, outcome)
            previous_active = active

    result = pd.DataFrame(output)
    if len(result) != len(frame) or result["match_id"].duplicated().any():
        raise AssertionError("Policy Elo features do not cover every match exactly once.")
    return result


def score_one(row, model: dict, baseline_model, use_elo: bool) -> dict:
    if use_elo:
        lh, la = predict_lambdas(model, row.home_team, row.away_team, row.elo_diff_scaled)
    else:
        lh, la = baseline_model.predict_lambda(row.home_team, row.away_team)
    matrix = score_matrix(lh, la)["matrix"]
    hg, ag = int(row.home_goals), int(row.away_goals)
    exact = float(matrix[hg, ag]) if hg < matrix.shape[0] and ag < matrix.shape[1] else 1e-15
    wdl = matrix_wdl(matrix)
    top = np.unravel_index(int(np.argmax(matrix)), matrix.shape)
    return {
        "wdl_p_home": float(wdl[0]),
        "wdl_p_draw": float(wdl[1]),
        "wdl_p_away": float(wdl[2]),
        "wdl_log_loss": float(-np.log(max(float(wdl[actual_class(hg, ag)]), 1e-15))),
        "wdl_brier": float(np.square(wdl - np.eye(3)[actual_class(hg, ag)]).sum()),
        "score_log_loss": float(-np.log(max(exact, 1e-15))),
        "score_brier": padded_score_brier(matrix, hg, ag),
        "top_scoreline_correct": bool(top == (hg, ag)),
        "matrix_sum": float(matrix.sum()),
        "wdl_sum": float(wdl.sum()),
    }


def evaluate_policy(
    enriched: pd.DataFrame,
    seasons: list[str],
    alpha: float,
    policy_name: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    prediction_rows = []
    fold_rows = []
    for league, league_frame in enriched.groupby("league", sort=True):
        for i in range(MIN_TRAIN_SEASONS, len(seasons)):
            validation_season = seasons[i]
            train_seasons = seasons[:i]
            train = league_frame[league_frame.season.isin(train_seasons)].copy()
            validation = league_frame[league_frame.season == validation_season].copy()
            if train.empty or validation.empty:
                raise ValueError(f"Empty fold for {league}/{validation_season}.")
            elo_model = fit_elo_poisson(train, alpha=alpha)
            baseline_model = fit_attack_defence(
                train[["match_id", "season", "date", "home_team", "away_team", "home_goals", "away_goals"]],
                alpha=alpha,
            )
            if not baseline_model.success:
                raise RuntimeError(f"Baseline fit failed for {league}/{validation_season}.")
            for row in validation.sort_values(["date", "match_id"]).itertuples(index=False):
                candidate = score_one(row, elo_model, baseline_model, True)
                baseline = score_one(row, elo_model, baseline_model, False)
                prediction_rows.append({
                    "policy": policy_name,
                    "league": league,
                    "season": validation_season,
                    "match_id": str(row.match_id),
                    "date": pd.Timestamp(row.date).date().isoformat(),
                    "home_team": row.home_team,
                    "away_team": row.away_team,
                    "actual_score": f"{int(row.home_goals)}-{int(row.away_goals)}",
                    "actual_class": actual_class(int(row.home_goals), int(row.away_goals)),
                    "elo_beta": float(elo_model["elo_beta"]),
                    "elo_diff_scaled": float(row.elo_diff_scaled),
                    **{f"elo_{k}": v for k, v in candidate.items()},
                    **{f"v16_{k}": v for k, v in baseline.items()},
                })
            fold_rows.append({
                "policy": policy_name,
                "league": league,
                "validation_season": validation_season,
                "train_first_season": train_seasons[0],
                "train_last_season": train_seasons[-1],
                "train_matches": len(train),
                "validation_matches": len(validation),
                "elo_beta": float(elo_model["elo_beta"]),
                "base_decay": POLICIES[policy_name]["base_decay"],
                "absence_extra_decay": POLICIES[policy_name]["absence_extra_decay"],
            })
    return pd.DataFrame(prediction_rows), pd.DataFrame(fold_rows)


def summarize(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    groups = [("OVERALL", frame)] + [(name, block) for name, block in frame.groupby("league", sort=True)]
    for scope, block in groups:
        rows.append({
            "scope": scope,
            "policy": str(block.policy.iloc[0]),
            "validation_matches": len(block),
            "validation_seasons": int(block[["league", "season"]].drop_duplicates().shape[0]),
            "elo_wdl_log_loss": float(block.elo_wdl_log_loss.mean()),
            "elo_wdl_brier": float(block.elo_wdl_brier.mean()),
            "elo_score_log_loss": float(block.elo_score_log_loss.mean()),
            "elo_score_brier": float(block.elo_score_brier.mean()),
            "elo_top_scoreline_accuracy": float(block.elo_top_scoreline_correct.mean()),
            "v16_wdl_log_loss": float(block.v16_wdl_log_loss.mean()),
            "v16_wdl_brier": float(block.v16_wdl_brier.mean()),
            "v16_score_log_loss": float(block.v16_score_log_loss.mean()),
            "v16_score_brier": float(block.v16_score_brier.mean()),
            "v16_top_scoreline_accuracy": float(block.v16_top_scoreline_correct.mean()),
            "mean_elo_beta": float(block.elo_beta.mean()),
        })
    return pd.DataFrame(rows)


def cluster_bootstrap_delta(
    candidate: pd.DataFrame,
    reference: pd.DataFrame,
    candidate_col: str,
    reference_col: str,
    *,
    seed: int,
    replicates: int = BOOTSTRAP_REPLICATES,
) -> tuple[float, float, float]:
    """Positive delta means candidate loss is lower than reference loss."""
    keys = ["league", "season", "match_id"]
    left = candidate[keys + [candidate_col]].rename(columns={candidate_col: "candidate_loss"})
    right = reference[keys + [reference_col]].rename(columns={reference_col: "reference_loss"})
    merged = left.merge(
        right,
        on=keys,
        how="inner",
        validate="one_to_one",
    )
    if len(merged) != len(candidate) or len(merged) != len(reference):
        raise AssertionError("Paired policy predictions are not aligned.")
    merged["delta"] = merged["reference_loss"] - merged["candidate_loss"]
    season_blocks = []
    for _, block in merged.groupby("season", sort=True):
        season_blocks.append((float(block.delta.sum()), len(block)))
    if len(season_blocks) < 2:
        raise ValueError("At least two validation season blocks are required.")
    arr = np.asarray(season_blocks, dtype=float)
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(arr), size=(replicates, len(arr)))
    sampled_sum = arr[indices, 0].sum(axis=1)
    sampled_n = arr[indices, 1].sum(axis=1)
    samples = sampled_sum / sampled_n
    point = float(merged.delta.mean())
    low, high = np.quantile(samples, [0.025, 0.975])
    return point, float(low), float(high)


def main() -> None:
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    seasons = config["seasons"]
    matches = pd.read_csv(OUT / "multileague_v16_matches_clean.csv", parse_dates=["date"])
    matches["match_id"] = matches["match_id"].astype(str)

    all_predictions = []
    all_folds = []
    for policy_name, settings in POLICIES.items():
        features = []
        for _, league_frame in matches.groupby("league", sort=True):
            features.append(pre_match_elo_features_policy(
                league_frame,
                seasons,
                base_decay=settings["base_decay"],
                absence_extra_decay=settings["absence_extra_decay"],
            ))
        feature_frame = pd.concat(features, ignore_index=True)
        enriched = matches.merge(feature_frame, on=["match_id", "league", "season"], how="left", validate="one_to_one")
        if enriched[["elo_diff_pre", "elo_diff_scaled"]].isna().any().any():
            raise AssertionError(f"Missing policy Elo feature for {policy_name}.")
        predictions, folds = evaluate_policy(enriched, seasons, float(config["regularization_alpha"]), policy_name)
        all_predictions.append(predictions)
        all_folds.append(folds)

    predictions = pd.concat(all_predictions, ignore_index=True)
    folds = pd.concat(all_folds, ignore_index=True)
    summaries = pd.concat(
        [summarize(block) for _, block in predictions.groupby("policy", sort=True)],
        ignore_index=True,
    )

    bootstrap_rows = []
    policy_names = list(POLICIES)
    reference = predictions[predictions.policy == "carry_forward"]
    for policy_index, policy in enumerate(policy_names):
        candidate = predictions[predictions.policy == policy]
        for league_index, league in enumerate(sorted(predictions.league.unique())):
            cand_league = candidate[candidate.league == league]
            ref_league = reference[reference.league == league]
            base_cols = {
                "wdl_log_loss": ("elo_wdl_log_loss", "v16_wdl_log_loss"),
                "score_log_loss": ("elo_score_log_loss", "v16_score_log_loss"),
                "wdl_brier": ("elo_wdl_brier", "v16_wdl_brier"),
                "score_brier": ("elo_score_brier", "v16_score_brier"),
            }
            for metric_index, (metric, (cand_col, base_col)) in enumerate(base_cols.items()):
                for comparison_name, ref_frame, ref_col in [
                    ("vs_carry_forward", ref_league, cand_col),
                    ("vs_v16_poisson", cand_league, base_col),
                ]:
                    if comparison_name == "vs_carry_forward" and policy == "carry_forward":
                        point, low, high = 0.0, 0.0, 0.0
                    else:
                        point, low, high = cluster_bootstrap_delta(
                            cand_league,
                            ref_frame,
                            cand_col,
                            ref_col,
                            seed=BOOTSTRAP_SEED + policy_index * 1000 + league_index * 100 + metric_index * 10 + (0 if comparison_name == "vs_carry_forward" else 1),
                        )
                    bootstrap_rows.append({
                        "league": league,
                        "policy": policy,
                        "comparison": comparison_name,
                        "metric": metric,
                        "delta_reference_minus_candidate": point,
                        "ci95_low": low,
                        "ci95_high": high,
                        "positive_favors_candidate": True,
                        "validation_season_clusters": int(cand_league.season.nunique()),
                        "bootstrap_replicates": BOOTSTRAP_REPLICATES,
                    })

    OUT.mkdir(exist_ok=True)
    predictions.to_csv(OUT / "multileague_v173_predictions.csv", index=False)
    folds.to_csv(OUT / "multileague_v173_folds.csv", index=False)
    summaries.to_csv(OUT / "multileague_v173_summary.csv", index=False)
    bootstrap = pd.DataFrame(bootstrap_rows)
    bootstrap.to_csv(OUT / "multileague_v173_bootstrap.csv", index=False)

    report = [
        "# LongPan V1.7.3 - Pre-registered Elo season-transition experiment",
        "",
        "## Frozen protocol",
        "- This is an inner rolling validation over the historical development dataset (2015-16 through 2024-25). It is not a new untouched OOS test.",
        "- 2025-26 is excluded from all policy construction, fitting, selection, and reporting in this experiment and remains reserved for a later locked time-out evaluation.",
        "- Each validation fold trains only on seasons strictly earlier than the validation season. The first three seasons form the initial minimum training window; validation then proceeds season by season.",
        "- Candidate season-transition policies were fixed before running the experiment: carry-forward; 10% annual regression toward 1500; 10% annual regression plus an additional 10% shrinkage for teams absent in the immediately previous season.",
        "- No policy parameter is tuned. K=20, Elo home advantage=65, initial rating=1500, Elo scale=400, and attack/defence regularization alpha are unchanged.",
        "- Each validation match uses its pre-match rating. Same-date fixtures are all predicted before that date's results update Elo.",
        "- V1.6 independent Poisson is refit on each fold's training matches as a reference. W/D/L is always derived from each model's own score matrix.",
        "- Paired uncertainty uses validation league-season blocks (20,000 replicates). Only two leagues and seven validation seasons per league are available, so intervals are descriptive and low-powered.",
        "",
        "## Summary by policy and scope",
        summaries.to_string(index=False),
        "",
        "## Paired league-season bootstrap",
        bootstrap.to_string(index=False),
        "",
        "## Fold-level training coefficients",
        folds.to_string(index=False),
        "",
        "## Decision rule",
        "- No model is promoted on pooled results alone.",
        "- A season-transition policy is eligible for a future locked 2025-26 evaluation only if it does not materially harm either league and shows consistent direction across W/D/L and exact-score metrics in the inner rolling validation.",
        "- The inner validation results are used only to freeze a small candidate set and protocol. They are not presented as independent evidence of final generalization.",
        "- V1.6 remains the production baseline until a candidate passes the separately locked time-out evaluation.",
    ]
    (ROOT / "V1_7_3_SEASON_TRANSITION_REPORT.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(summaries.to_string(index=False))
    print(bootstrap.to_string(index=False))


if __name__ == "__main__":
    main()
