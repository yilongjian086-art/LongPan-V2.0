from __future__ import annotations

import json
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
    actual_class,
    fit_elo_poisson,
    matrix_wdl,
    padded_score_brier,
    predict_lambdas,
)
from elo_season_transition_v173 import pre_match_elo_features_policy  # noqa: E402
from run_multileague_v16 import (  # noqa: E402
    apply_aliases,
    load_aliases,
    read_season_json,
    strict_audit,
)

TEST_SEASON = "2025-26"
TRAIN_LAST_SEASON = "2024-25"
ALPHA = 0.08
BOOTSTRAP_REPLICATES = 20_000
BOOTSTRAP_SEED = 20261220
POLICIES = {
    "policy_a_carry_forward": {"base_decay": 0.0, "absence_extra_decay": 0.0},
    "policy_b_season_regression_10": {"base_decay": 0.10, "absence_extra_decay": 0.0},
}
METRIC_COLUMNS = {
    "wdl_log_loss": "wdl_log_loss",
    "score_log_loss": "score_log_loss",
    "wdl_brier": "wdl_brier",
    "score_brier": "score_brier",
    "top_scoreline_accuracy": "top_scoreline_correct",
}


def validate_temporal_split(training: pd.DataFrame, test: pd.DataFrame) -> None:
    if training.empty or test.empty:
        raise ValueError("Training and locked test data must both be non-empty.")
    if training["season"].astype(str).max() > TRAIN_LAST_SEASON:
        raise AssertionError("Training data contains a season after 2024-25.")
    if set(test["season"].astype(str)) != {TEST_SEASON}:
        raise AssertionError("Locked test data must contain only 2025-26.")
    if set(training["match_id"].astype(str)) & set(test["match_id"].astype(str)):
        raise AssertionError("Training and locked test match IDs overlap.")


def load_locked_test(config: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    aliases = load_aliases(ROOT / "team_name_aliases.csv")
    all_rows, audit_rows = [], []
    for league, league_cfg in config["leagues"].items():
        path = ROOT / "data" / f"{league}_2025-26_full.json"
        if not path.exists():
            raise FileNotFoundError(f"Missing locked source file: {path}")
        rows, audit = read_season_json(path, league, TEST_SEASON)
        frame = pd.DataFrame(rows)
        frame = apply_aliases(frame, aliases, league)
        audit_frame = strict_audit(
            frame,
            [audit],
            {
                "expected_matches_per_season": int(league_cfg["expected_matches_per_season"]),
                "expected_teams": int(league_cfg["expected_teams"]),
            },
        )
        team_list = sorted(set(frame.home_team) | set(frame.away_team))
        audit_rows.append({
            **audit,
            "canonical_team_count": len(team_list),
            "canonical_teams": " | ".join(team_list),
            "strict_audit": "PASS",
            "source_file": path.name,
        })
        all_rows.append(frame)
    return (
        pd.concat(all_rows, ignore_index=True).sort_values(["league", "date", "match_id"]).reset_index(drop=True),
        pd.DataFrame(audit_rows),
    )


def score_prediction(row, elo_model: dict | None, baseline_model, use_elo: bool) -> dict:
    if use_elo:
        lambda_home, lambda_away = predict_lambdas(
            elo_model, row.home_team, row.away_team, float(row.elo_diff_scaled)
        )
    else:
        lambda_home, lambda_away = baseline_model.predict_lambda(row.home_team, row.away_team)
    matrix = score_matrix(lambda_home, lambda_away)["matrix"]
    hg, ag = int(row.home_goals), int(row.away_goals)
    outcome = actual_class(hg, ag)
    wdl = matrix_wdl(matrix)
    if not np.isclose(matrix.sum(), 1.0, atol=1e-9) or not np.isclose(wdl.sum(), 1.0, atol=1e-9):
        raise AssertionError("Score matrix or derived W/D/L probabilities do not sum to one.")
    exact_probability = float(matrix[hg, ag]) if hg < matrix.shape[0] and ag < matrix.shape[1] else 1e-15
    top_home, top_away = np.unravel_index(int(np.argmax(matrix)), matrix.shape)
    return {
        "lambda_home": float(lambda_home),
        "lambda_away": float(lambda_away),
        "p_home_win": float(wdl[0]),
        "p_draw": float(wdl[1]),
        "p_away_win": float(wdl[2]),
        "wdl_log_loss": float(-np.log(max(float(wdl[outcome]), 1e-15))),
        "wdl_brier": float(np.square(wdl - np.eye(3)[outcome]).sum()),
        "exact_score_probability": exact_probability,
        "score_log_loss": float(-np.log(max(exact_probability, 1e-15))),
        "score_brier": padded_score_brier(matrix, hg, ag),
        "top_scoreline": f"{top_home}-{top_away}",
        "top_scoreline_correct": bool((top_home, top_away) == (hg, ag)),
        "matrix_sum": float(matrix.sum()),
        "wdl_sum": float(wdl.sum()),
        "score_matrix_json": json.dumps(matrix.tolist(), separators=(",", ":")),
    }


def build_policy_predictions(
    training: pd.DataFrame,
    test: pd.DataFrame,
    all_seasons: list[str],
    policy_name: str,
    policy: dict,
    alpha: float,
) -> tuple[pd.DataFrame, dict]:
    combined = pd.concat([training, test], ignore_index=True)
    features = pre_match_elo_features_policy(
        combined,
        all_seasons,
        base_decay=float(policy["base_decay"]),
        absence_extra_decay=float(policy["absence_extra_decay"]),
    )
    enriched = combined.merge(features, on=["match_id", "league", "season"], how="left", validate="one_to_one")
    if enriched["elo_diff_scaled"].isna().any():
        raise AssertionError("Missing causal pre-match Elo features.")
    train = enriched[enriched.season != TEST_SEASON].copy()
    test_enriched = enriched[enriched.season == TEST_SEASON].copy()
    validate_temporal_split(train, test_enriched)

    prediction_rows, coefficient_rows = [], []
    for league, train_league in train.groupby("league", sort=True):
        test_league = test_enriched[test_enriched.league == league].sort_values(["date", "match_id"])
        if test_league.empty:
            raise AssertionError(f"No locked test matches for {league}.")
        known = set(train_league.home_team) | set(train_league.away_team)
        test_teams = set(test_league.home_team) | set(test_league.away_team)
        unseen = sorted(test_teams - known)
        if unseen:
            raise AssertionError(f"Unexpected unseen 2025-26 teams after alias mapping: {unseen}")

        elo_model = fit_elo_poisson(train_league, alpha=alpha)
        if not np.isfinite(elo_model["elo_beta"]):
            raise AssertionError("Non-finite Elo coefficient.")
        baseline_model = fit_attack_defence(
            train_league[["match_id", "season", "date", "home_team", "away_team", "home_goals", "away_goals"]],
            alpha=alpha,
        )
        if not baseline_model.success:
            raise RuntimeError(f"V1.6 baseline fit failed for {league}: {baseline_model.message}")
        coefficient_rows.append({
            "policy": policy_name,
            "league": league,
            "training_matches": len(train_league),
            "training_first_season": min(train_league.season),
            "training_last_season": max(train_league.season),
            "elo_beta": float(elo_model["elo_beta"]),
            "base_decay": float(policy["base_decay"]),
            "absence_extra_decay": float(policy["absence_extra_decay"]),
            "alpha": alpha,
        })
        for row in test_league.itertuples(index=False):
            scored = score_prediction(row, elo_model, baseline_model, True)
            prediction_rows.append({
                "model": policy_name,
                "league": league,
                "season": TEST_SEASON,
                "match_id": str(row.match_id),
                "date": pd.Timestamp(row.date).date().isoformat(),
                "home_team": row.home_team,
                "away_team": row.away_team,
                "actual_score": f"{int(row.home_goals)}-{int(row.away_goals)}",
                "actual_class": actual_class(int(row.home_goals), int(row.away_goals)),
                "elo_beta": float(elo_model["elo_beta"]),
                **scored,
            })
    return pd.DataFrame(prediction_rows), pd.DataFrame(coefficient_rows)


def build_v16_predictions(training: pd.DataFrame, test: pd.DataFrame, alpha: float) -> pd.DataFrame:
    rows = []
    for league, train_league in training.groupby("league", sort=True):
        test_league = test[test.league == league].sort_values(["date", "match_id"])
        baseline_model = fit_attack_defence(
            train_league[["match_id", "season", "date", "home_team", "away_team", "home_goals", "away_goals"]],
            alpha=alpha,
        )
        if not baseline_model.success:
            raise RuntimeError(f"V1.6 baseline fit failed for {league}: {baseline_model.message}")
        for row in test_league.itertuples(index=False):
            scored = score_prediction(row, None, baseline_model, False)
            rows.append({
                "model": "v16_independent_poisson",
                "league": league,
                "season": TEST_SEASON,
                "match_id": str(row.match_id),
                "date": pd.Timestamp(row.date).date().isoformat(),
                "home_team": row.home_team,
                "away_team": row.away_team,
                "actual_score": f"{int(row.home_goals)}-{int(row.away_goals)}",
                "actual_class": actual_class(int(row.home_goals), int(row.away_goals)),
                "elo_beta": np.nan,
                **scored,
            })
    return pd.DataFrame(rows)


def summarize_predictions(predictions: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (model, league), block in predictions.groupby(["model", "league"], sort=True):
        rows.append({
            "model": model,
            "league": league,
            "matches": len(block),
            "wdl_log_loss": block.wdl_log_loss.mean(),
            "wdl_brier": block.wdl_brier.mean(),
            "score_log_loss": block.score_log_loss.mean(),
            "score_brier": block.score_brier.mean(),
            "top_scoreline_accuracy": block.top_scoreline_correct.astype(float).mean(),
        })
    for model, block in predictions.groupby("model", sort=True):
        rows.append({
            "model": model,
            "league": "OVERALL",
            "matches": len(block),
            "wdl_log_loss": block.wdl_log_loss.mean(),
            "wdl_brier": block.wdl_brier.mean(),
            "score_log_loss": block.score_log_loss.mean(),
            "score_brier": block.score_brier.mean(),
            "top_scoreline_accuracy": block.top_scoreline_correct.astype(float).mean(),
        })
    return pd.DataFrame(rows)


def date_block_bootstrap(
    candidate: pd.DataFrame,
    reference: pd.DataFrame,
    metric: str,
    *,
    is_accuracy: bool = False,
    replicates: int = BOOTSTRAP_REPLICATES,
    seed: int = BOOTSTRAP_SEED,
) -> tuple[float, float, float, int]:
    keys = ["match_id", "date"]
    left = candidate[keys + [metric]].rename(columns={metric: "candidate_value"})
    right = reference[keys + [metric]].rename(columns={metric: "reference_value"})
    paired = left.merge(right, on=keys, how="inner", validate="one_to_one")
    if len(paired) != len(candidate) or len(paired) != len(reference):
        raise AssertionError("Candidate/reference fixtures are not exactly paired.")
    if is_accuracy:
        paired["delta"] = paired.candidate_value.astype(float) - paired.reference_value.astype(float)
    else:
        paired["delta"] = paired.reference_value.astype(float) - paired.candidate_value.astype(float)
    block = paired.groupby("date", sort=True).delta.agg(["sum", "count"])
    if len(block) < 2:
        raise ValueError("At least two match-date clusters are required.")
    sums = block["sum"].to_numpy(dtype=float)
    counts = block["count"].to_numpy(dtype=float)
    point = float(sums.sum() / counts.sum())
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(block), size=(replicates, len(block)))
    boot = sums[draws].sum(axis=1) / counts[draws].sum(axis=1)
    return point, float(np.quantile(boot, 0.025)), float(np.quantile(boot, 0.975)), len(block)


def build_bootstrap(predictions: pd.DataFrame) -> pd.DataFrame:
    rows = []
    comparisons = [
        ("policy_b_season_regression_10", "policy_a_carry_forward"),
        ("policy_b_season_regression_10", "v16_independent_poisson"),
    ]
    for league in sorted(predictions.league.unique()):
        league_data = predictions[predictions.league == league]
        for candidate_name, reference_name in comparisons:
            candidate = league_data[league_data.model == candidate_name]
            reference = league_data[league_data.model == reference_name]
            if candidate.empty or reference.empty:
                raise AssertionError(f"Missing comparator rows for {league}: {candidate_name} / {reference_name}")
            for metric_name, column in METRIC_COLUMNS.items():
                is_accuracy = metric_name == "top_scoreline_accuracy"
                point, low, high, clusters = date_block_bootstrap(
                    candidate,
                    reference,
                    column,
                    is_accuracy=is_accuracy,
                    seed=BOOTSTRAP_SEED + (0 if league == "bundesliga" else 100) + (0 if reference_name == "policy_a_carry_forward" else 500) + list(METRIC_COLUMNS).index(metric_name),
                )
                rows.append({
                    "league": league,
                    "candidate": candidate_name,
                    "reference": reference_name,
                    "metric": metric_name,
                    "delta_favors_candidate": point,
                    "ci95_low": low,
                    "ci95_high": high,
                    "positive_favors_candidate": True,
                    "resampling_unit": "match_date_block",
                    "date_clusters": clusters,
                    "bootstrap_replicates": BOOTSTRAP_REPLICATES,
                })
    return pd.DataFrame(rows)


def main() -> None:
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    training = pd.read_csv(OUT / "multileague_v16_matches_clean.csv", parse_dates=["date"])
    training["match_id"] = training["match_id"].astype(str)
    training = training[training.season <= TRAIN_LAST_SEASON].copy()
    if set(training.season.astype(str)) != set(config["seasons"]):
        raise AssertionError("Training seasons do not exactly match the frozen 2015-16 through 2024-25 window.")
    for league, league_cfg in config["leagues"].items():
        expected_training_rows = int(league_cfg["expected_matches_per_season"]) * len(config["seasons"])
        actual_training_rows = int((training.league == league).sum())
        if actual_training_rows != expected_training_rows:
            raise AssertionError(
                f"{league}: expected {expected_training_rows} training matches, got {actual_training_rows}."
            )
    test, audit = load_locked_test(config)
    validate_temporal_split(training, test)

    all_seasons = [*config["seasons"], TEST_SEASON]
    policy_predictions, coefficients = [], []
    for name, policy in POLICIES.items():
        pred, coeff = build_policy_predictions(
            training, test, all_seasons, name, policy, ALPHA
        )
        policy_predictions.append(pred)
        coefficients.append(coeff)
    v16_predictions = build_v16_predictions(training, test, ALPHA)
    predictions = pd.concat([*policy_predictions, v16_predictions], ignore_index=True)
    summaries = summarize_predictions(predictions)
    bootstrap = build_bootstrap(predictions)
    coefficient_frame = pd.concat(coefficients, ignore_index=True)

    expected = sum(int(cfg["expected_matches_per_season"]) for cfg in config["leagues"].values())
    if len(test) != expected or len(predictions) != expected * 3:
        raise AssertionError("Locked test prediction coverage does not match the frozen fixture counts.")
    if predictions.duplicated(["model", "match_id"]).any():
        raise AssertionError("Duplicate model/fixture predictions.")

    OUT.mkdir(exist_ok=True)
    audit.to_csv(OUT / "multileague_v174_source_audit.csv", index=False)
    predictions.to_csv(OUT / "multileague_v174_locked_predictions.csv", index=False)
    summaries.to_csv(OUT / "multileague_v174_locked_summary.csv", index=False)
    bootstrap.to_csv(OUT / "multileague_v174_locked_bootstrap.csv", index=False)
    coefficient_frame.to_csv(OUT / "multileague_v174_locked_coefficients.csv", index=False)

    report = [
        "# LongPan V1.7.4 - Locked 2025-26 time-out evaluation",
        "",
        "## Frozen protocol",
        "- Candidate: 10% annual season regression toward Elo 1500 (Policy B).",
        "- References: carry-forward Policy A and V1.6 independent Poisson.",
        "- Training: 2015-16 through 2024-25 only. Locked test: 2025-26 only.",
        "- Elo K=20, Elo home advantage=65, initial rating=1500, Elo scale=400, alpha=0.08.",
        "- Elo and Poisson coefficients are fitted only on training data. Test-season results update Elo only after all fixtures on the same date have been predicted.",
        "- W/D/L probabilities are derived from each model's own score matrix. Per-match score matrices are preserved in the prediction CSV.",
        "- No hyperparameter tuning or production promotion is performed by this script.",
        "",
        "## Strict source audit",
        audit.to_string(index=False),
        "",
        "## Locked test metrics by league",
        summaries.to_string(index=False),
        "",
        "## Paired match-date block bootstrap",
        "- Positive reference-minus-candidate loss deltas favor Policy B. For top-scoreline accuracy, positive candidate-minus-reference deltas favor Policy B.",
        "- The bootstrap resamples match-date blocks within this single test season. It does not estimate season-to-season uncertainty.",
        bootstrap.to_string(index=False),
        "",
        "## Fitted training-only Elo coefficients",
        coefficient_frame.to_string(index=False),
        "",
        "## Production boundary",
        "V1.6 independent Poisson remains the production baseline. A single locked season can provide temporal evidence but is not sufficient by itself to promote V1.7.",
    ]
    (ROOT / "V1_7_4_LOCKED_2025_26_TEST_REPORT.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(summaries.to_string(index=False))
    print(bootstrap.to_string(index=False))


if __name__ == "__main__":
    main()
