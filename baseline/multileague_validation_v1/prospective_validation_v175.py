from __future__ import annotations

import argparse
import csv
import hashlib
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
from run_multileague_v16 import apply_aliases, load_aliases, read_season_json, strict_audit  # noqa: E402

TEST_SEASON = "2026-27"
TRAIN_LAST_SEASON = "2025-26"
CUTOFF = "2026-12-18"
ALPHA = 0.08
BOOTSTRAP_REPLICATES = 20_000
BOOTSTRAP_SEED = 20261221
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
PRIMARY_MATCHDAYS = {
    "epl": {str(i): 10 for i in range(1, 16)},
    "bundesliga": {str(i): 9 for i in range(1, 14)},
}
FINAL_MATCHDAYS = {
    "epl": {str(i): 10 for i in range(1, 16)},
    "bundesliga": {**{str(i): 9 for i in range(1, 14)}, "14": 1},
}
ALLOWED_UNSEEN = {
    "epl": {"Coventry City"},
    "bundesliga": {"Elversberg"},
}


def validate_temporal_split(training: pd.DataFrame, test: pd.DataFrame) -> None:
    if training.empty or test.empty:
        raise ValueError("Training and prospective test data must both be non-empty.")
    if training["season"].astype(str).max() > TRAIN_LAST_SEASON:
        raise AssertionError("Training data contains a season after 2025-26.")
    if set(test["season"].astype(str)) != {TEST_SEASON}:
        raise AssertionError("Prospective test data must contain only 2026-27.")
    if (pd.to_datetime(test["date"]).dt.date.astype(str) > CUTOFF).any():
        raise AssertionError("Test data contains a match after the frozen cutoff.")
    if set(training["match_id"].astype(str)) & set(test["match_id"].astype(str)):
        raise AssertionError("Training and prospective test match IDs overlap.")


def read_csv_dicts(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def load_training(config: dict, aliases) -> tuple[pd.DataFrame, pd.DataFrame]:
    historical = pd.read_csv(OUT / "multileague_v16_matches_clean.csv", parse_dates=["date"])
    historical["match_id"] = historical["match_id"].astype(str)
    historical = historical[historical.season <= "2024-25"].copy()
    new_rows, audit_rows = [], []
    for league, league_cfg in config["leagues"].items():
        path = ROOT / "data" / f"{league}_2025-26_full.json"
        rows, audit = read_season_json(path, league, "2025-26")
        frame = apply_aliases(pd.DataFrame(rows), aliases, league)
        strict_audit(
            frame,
            [audit],
            {
                "expected_matches_per_season": int(league_cfg["expected_matches_per_season"]),
                "expected_teams": int(league_cfg["expected_teams"]),
            },
        )
        audit_rows.append({
            **audit,
            "league": league,
            "strict_audit": "PASS",
            "training_season": "2025-26",
        })
        new_rows.append(frame)
    training = pd.concat([historical, *new_rows], ignore_index=True)
    training["match_id"] = training["match_id"].astype(str)
    if training.duplicated(["match_id"]).any():
        raise AssertionError("Duplicate training match IDs after adding 2025-26.")
    expected_seasons = set(config["seasons"]) | {"2025-26"}
    if set(training.season.astype(str)) != expected_seasons:
        raise AssertionError("Training seasons do not exactly match 2015-16 through 2025-26.")
    for league, league_cfg in config["leagues"].items():
        expected = int(league_cfg["expected_matches_per_season"]) * len(expected_seasons)
        actual = int((training.league == league).sum())
        if actual != expected:
            raise AssertionError(f"{league}: expected {expected} training matches, got {actual}.")
    return training, pd.DataFrame(audit_rows)


def validate_upcoming_fixture_snapshot(league: str, upcoming: list[dict]) -> tuple[int, int, str]:
    on_or_before = [r for r in upcoming if r["date"] <= CUTOFF]
    future = [r for r in upcoming if r["date"] > CUTOFF]
    if league == "epl":
        if on_or_before:
            raise AssertionError("EPL upcoming schedule contains an unexpected fixture on/before cutoff.")
    elif league == "bundesliga":
        expected = [{
            "gw": "14",
            "date": CUTOFF,
            "home": "FC Bayern München",
            "away": "SV Werder Bremen",
        }]
        observed = [
            {"gw": str(r["gw"]), "date": r["date"], "home": r["home"], "away": r["away"]}
            for r in on_or_before
        ]
        if observed != expected:
            raise AssertionError(f"Unexpected Bundesliga schedule rows on/before cutoff: {observed}.")
    else:
        raise ValueError(f"Unsupported league: {league}")
    return len(on_or_before), len(future), min((r["date"] for r in future), default="")


def load_prospective_test(aliases) -> tuple[pd.DataFrame, pd.DataFrame]:
    result_files = {
        "epl": ROOT / "data" / "epl_2026-27_results.csv",
        "bundesliga": ROOT / "data" / "bundesliga_2026-27_results.csv",
    }
    fixture_files = {
        "epl": ROOT / "data" / "epl_2026-27_upcoming_fixtures.csv",
        "bundesliga": ROOT / "data" / "bundesliga_2026-27_upcoming_fixtures.csv",
    }
    supplement_file = ROOT / "data" / "bundesliga_2026-12-18_supplement.csv"
    frames, audits = [], []
    for league, path in result_files.items():
        raw_rows = read_csv_dicts(path)
        selected = [r for r in raw_rows if r["date"] <= CUTOFF]
        matchday_counts: dict[str, int] = {}
        rows = []
        for index, r in enumerate(selected):
            if not r.get("ft_home") or not r.get("ft_away"):
                raise AssertionError(f"Missing FT score in {league} source row {index + 2}.")
            hg, ag = int(r["ft_home"]), int(r["ft_away"])
            if hg < 0 or ag < 0:
                raise AssertionError("Negative full-time score.")
            gw = str(r["gw"])
            matchday_counts[gw] = matchday_counts.get(gw, 0) + 1
            rows.append({
                "match_id": f"{league}:2026-27:{gw}:{r['date']}:{r['home']}:{r['away']}",
                "league": league,
                "season": TEST_SEASON,
                "date": pd.to_datetime(r["date"]),
                "home_team_raw": r["home"],
                "away_team_raw": r["away"],
                "home_team": r["home"],
                "away_team": r["away"],
                "home_goals": hg,
                "away_goals": ag,
                "matchday": gw,
                "source": "open-matchday_results",
            })
        expected = PRIMARY_MATCHDAYS[league]
        if matchday_counts != expected:
            raise AssertionError(
                f"{league}: matchday coverage mismatch; expected {expected}, got {matchday_counts}."
            )
        frame = pd.DataFrame(rows)
        frames.append(frame)

        upcoming = read_csv_dicts(fixture_files[league])
        on_or_before_count, future_count, upcoming_min_date = validate_upcoming_fixture_snapshot(league, upcoming)
        audits.append({
            "league": league,
            "primary_result_rows": len(frame),
            "matchday_counts": json.dumps(matchday_counts, sort_keys=True),
            "upcoming_fixture_rows": len(upcoming),
            "upcoming_rows_on_or_before_cutoff": on_or_before_count,
            "future_fixture_rows": future_count,
            "upcoming_min_future_date": upcoming_min_date,
            "cutoff": CUTOFF,
        })

    supplement_rows = read_csv_dicts(supplement_file)
    if len(supplement_rows) != 1:
        raise AssertionError("Expected exactly one independently corroborated Bundesliga supplement.")
    sup = supplement_rows[0]
    if sup["date"] != CUTOFF or sup["home"] != "FC Bayern München" or sup["away"] != "SV Werder Bremen":
        raise AssertionError("Unexpected supplemental fixture identity/date.")
    if (int(sup["ft_home"]), int(sup["ft_away"])) != (2, 0):
        raise AssertionError("Unexpected supplemental FT score.")
    supplement = pd.DataFrame([{
        "match_id": "bundesliga:2026-27:14:2026-12-18:FC Bayern München:SV Werder Bremen",
        "league": "bundesliga",
        "season": TEST_SEASON,
        "date": pd.to_datetime(sup["date"]),
        "home_team_raw": sup["home"],
        "away_team_raw": sup["away"],
        "home_team": sup["home"],
        "away_team": sup["away"],
        "home_goals": int(sup["ft_home"]),
        "away_goals": int(sup["ft_away"]),
        "matchday": str(sup["matchday"]),
        "source": "independent_supplement",
    }])
    frames.append(supplement)

    test = pd.concat(frames, ignore_index=True)
    test = pd.concat(
        [apply_aliases(test[test.league == league].copy(), aliases, league) for league in ["epl", "bundesliga"]],
        ignore_index=True,
    ).sort_values(["league", "date", "match_id"]).reset_index(drop=True)

    if test.duplicated(["league", "date", "home_team", "away_team"]).any():
        raise AssertionError("Duplicate prospective fixtures after alias normalization.")
    if (test.home_team == test.away_team).any():
        raise AssertionError("Self-fixture detected.")
    if test[["date", "home_team", "away_team", "home_goals", "away_goals"]].isna().any().any():
        raise AssertionError("Missing date, team, or FT score in prospective test.")
    if (test.home_goals < 0).any() or (test.away_goals < 0).any():
        raise AssertionError("Negative full-time score.")

    for league, expected_teams in [("epl", 20), ("bundesliga", 18)]:
        block = test[test.league == league]
        team_set = set(block.home_team) | set(block.away_team)
        expected_matches = 150 if league == "epl" else 118
        final_counts = {str(k): int(v) for k, v in block.groupby("matchday").size().to_dict().items()}
        if len(block) != expected_matches or len(team_set) != expected_teams or final_counts != FINAL_MATCHDAYS[league]:
            raise AssertionError(
                f"{league}: expected {expected_matches} matches/{expected_teams} teams and matchdays {FINAL_MATCHDAYS[league]}, got {len(block)}/{len(team_set)} and {final_counts}."
            )
        audits.append({
            "league": league,
            "completed_matches_after_supplement": len(block),
            "distinct_teams": len(team_set),
            "canonical_teams": " | ".join(sorted(team_set)),
            "last_match_date": block.date.max().date().isoformat(),
            "strict_audit": "PASS",
        })

    # Independent aggregate checks against current season result summaries.
    for league, expected_totals in {
        "epl": (419, 63, 45, 42),
        "bundesliga": (411, 58, 25, 35),
    }.items():
        block = test[test.league == league]
        goals = int((block.home_goals + block.away_goals).sum())
        home_wins = int((block.home_goals > block.away_goals).sum())
        draws = int((block.home_goals == block.away_goals).sum())
        away_wins = int((block.home_goals < block.away_goals).sum())
        observed = (goals, home_wins, draws, away_wins)
        if observed != expected_totals:
            raise AssertionError(f"{league} aggregate cross-check failed: expected {expected_totals}, got {observed}.")
        audits.append({
            "league": league,
            "aggregate_goals": goals,
            "home_wins": home_wins,
            "draws": draws,
            "away_wins": away_wins,
            "independent_aggregate_cross_check": "PASS",
        })

    return test, pd.DataFrame(audits)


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
        known = set(train_league.home_team) | set(train_league.away_team)
        test_teams = set(test_league.home_team) | set(test_league.away_team)
        unseen = sorted(test_teams - known)
        if set(unseen) != ALLOWED_UNSEEN[league]:
            raise AssertionError(f"{league}: unexpected unseen team set {unseen}.")
        elo_model = fit_elo_poisson(train_league, alpha=alpha)
        if not np.isfinite(elo_model["elo_beta"]):
            raise AssertionError("Non-finite Elo coefficient.")
        for team in unseen:
            if team in elo_model["attack"] or team in elo_model["defence"]:
                raise AssertionError(f"Unseen team {team} unexpectedly has fitted team effects.")
        baseline_model = fit_attack_defence(
            train_league[["match_id", "season", "date", "home_team", "away_team", "home_goals", "away_goals"]],
            alpha=alpha,
        )
        if not baseline_model.success:
            raise RuntimeError(f"V1.6 baseline fit failed for {league}: {baseline_model.message}")

        # New entrants must receive the frozen neutral Elo prior on their first appearance.
        for team in unseen:
            appearances = test_league[(test_league.home_team == team) | (test_league.away_team == team)]
            first_date = appearances.date.min()
            first_rows = appearances[appearances.date == first_date]
            for row in first_rows.itertuples(index=False):
                rating = float(row.elo_home_pre) if row.home_team == team else float(row.elo_away_pre)
                if not np.isclose(rating, 1500.0, atol=1e-9):
                    raise AssertionError(f"New team {team} did not start at neutral Elo 1500.")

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
            "unseen_test_teams": " | ".join(unseen),
            "unseen_team_initial_elo": 1500,
            "unseen_team_attack_defence_offsets": 0,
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


def date_block_bootstrap(candidate, reference, metric, *, is_accuracy=False, replicates=BOOTSTRAP_REPLICATES, seed=BOOTSTRAP_SEED):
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
    sums, counts = block["sum"].to_numpy(dtype=float), block["count"].to_numpy(dtype=float)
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
            for metric_name, column in METRIC_COLUMNS.items():
                is_accuracy = metric_name == "top_scoreline_accuracy"
                point, low, high, clusters = date_block_bootstrap(
                    candidate, reference, column, is_accuracy=is_accuracy,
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


def build_source_hashes() -> pd.DataFrame:
    paths = [
        ROOT / "team_name_aliases.csv",
        ROOT / "data" / "epl_2025-26_full.json",
        ROOT / "data" / "bundesliga_2025-26_full.json",
        ROOT / "data" / "epl_2026-27_results.csv",
        ROOT / "data" / "epl_2026-27_upcoming_fixtures.csv",
        ROOT / "data" / "bundesliga_2026-27_results.csv",
        ROOT / "data" / "bundesliga_2026-27_upcoming_fixtures.csv",
        ROOT / "data" / "bundesliga_2026-12-18_supplement.csv",
        OUT / "multileague_v16_matches_clean.csv",
    ]
    rows = []
    for path in paths:
        payload = path.read_bytes()
        rows.append({
            "path": str(path.relative_to(ROOT)),
            "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
        })
    return pd.DataFrame(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the locked V1.7.5 prospective evaluation.")
    parser.add_argument(
        "--predictions-output", type=Path,
        default=OUT / "multileague_v175_prospective_predictions.csv",
        help="Optional alternate path for regenerated predictions; defaults to the canonical output path.",
    )
    args = parser.parse_args()
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    aliases = load_aliases(ROOT / "team_name_aliases.csv")
    training, train_audit = load_training(config, aliases)
    test, test_audit = load_prospective_test(aliases)
    validate_temporal_split(training, test)
    all_seasons = [*config["seasons"], "2025-26", TEST_SEASON]

    policy_predictions, coefficients = [], []
    for name, policy in POLICIES.items():
        pred, coeff = build_policy_predictions(training, test, all_seasons, name, policy, ALPHA)
        policy_predictions.append(pred)
        coefficients.append(coeff)
    v16_predictions = build_v16_predictions(training, test, ALPHA)
    predictions = pd.concat([*policy_predictions, v16_predictions], ignore_index=True)
    summaries = summarize_predictions(predictions)
    bootstrap = build_bootstrap(predictions)
    coefficient_frame = pd.concat(coefficients, ignore_index=True)
    source_hashes = build_source_hashes()

    expected_test = 150 + 118
    if len(test) != expected_test or len(predictions) != expected_test * 3:
        raise AssertionError("Prospective prediction coverage does not match the frozen fixture counts.")
    if predictions.duplicated(["model", "match_id"]).any():
        raise AssertionError("Duplicate model/fixture predictions.")

    OUT.mkdir(exist_ok=True)
    test_audit.to_csv(OUT / "multileague_v175_source_audit.csv", index=False)
    train_audit.to_csv(OUT / "multileague_v175_2025_26_training_audit.csv", index=False)
    args.predictions_output.parent.mkdir(parents=True, exist_ok=True)
    predictions.to_csv(args.predictions_output, index=False)
    summaries.to_csv(OUT / "multileague_v175_prospective_summary.csv", index=False)
    bootstrap.to_csv(OUT / "multileague_v175_prospective_bootstrap.csv", index=False)
    coefficient_frame.to_csv(OUT / "multileague_v175_coefficients.csv", index=False)
    source_hashes.to_csv(OUT / "multileague_v175_source_hashes.csv", index=False)

    report = [
        "# LongPan V1.7.5 - 2026-27 prospective-to-date validation",
        "",
        "## Frozen boundary",
        "- Training: 2015-16 through 2025-26 only.",
        "- Test: completed 2026-27 fixtures dated through 2026-12-18 inclusive.",
        "- Candidate: Policy B (10% season regression); references: Policy A carry-forward and V1.6 independent Poisson.",
        "- Elo K=20, home advantage=65, initial Elo=1500, scale=400, Poisson alpha=0.08.",
        "- Same-date fixtures are predicted before any same-date result updates Elo.",
        "- Model coefficients are fitted on training only. Test results update causal Elo state only.",
        "- New entrants Coventry City and Elversberg use neutral Elo 1500 and zero attack/defence offsets.",
        "",
        "## Training-season audit",
        train_audit.to_string(index=False),
        "",
        "## Prospective source audit",
        test_audit.to_string(index=False),
        "",
        "## Archived input SHA-256",
        source_hashes.to_string(index=False),
        "",
        "## Metrics by league",
        summaries.to_string(index=False),
        "",
        "## Paired match-date block bootstrap",
        "- Positive reference-minus-candidate loss deltas favor Policy B; for top-scoreline accuracy, positive candidate-minus-reference deltas favor Policy B.",
        "- The intervals describe within-period date-block variation, not season-to-season uncertainty.",
        bootstrap.to_string(index=False),
        "",
        "## Fitted training-only Elo coefficients",
        coefficient_frame.to_string(index=False),
        "",
        "## Production boundary",
        "This partial-season check is not a full-season independent test. V1.6 independent Poisson remains the production baseline.",
    ]
    (ROOT / "V1_7_5_2026_27_PROSPECTIVE_REPORT.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(summaries.to_string(index=False))
    print(bootstrap.to_string(index=False))


if __name__ == "__main__":
    main()
