from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import gammaln

from longpan_engine import clean_matches, fit_attack_defence, score_matrix

ROOT = Path(__file__).resolve().parent
OUTPUTS = ROOT / "outputs"
SEASONS = ["2015-16", "2016-17", "2017-18", "2018-19", "2019-20", "2020-21"]
ALPHA = 0.08


def clean(matches):
    return clean_matches(matches)


def wdl(matrix):
    return np.array([
        np.tril(matrix, -1).sum(),
        np.trace(matrix),
        np.triu(matrix, 1).sum(),
    ], dtype=float)


def actual_class(home_goals, away_goals):
    return 0 if home_goals > away_goals else (1 if home_goals == away_goals else 2)


def score_metrics(probabilities, outcomes):
    p = np.clip(np.asarray(probabilities, dtype=float), 1e-15, 1.0)
    p = p / p.sum(axis=1, keepdims=True)
    y = np.asarray(outcomes, dtype=int)
    one_hot = np.eye(3)[y]
    return (
        float(-np.log(p[np.arange(len(y)), y]).mean()),
        float(((p - one_hot) ** 2).sum(axis=1).mean()),
        float((p.argmax(axis=1) == y).mean()),
    )


def fit_dixon_coles(train, alpha=ALPHA):
    """Joint Poisson attack/defence fit with a Dixon-Coles low-score rho parameter."""
    df = clean(train)
    teams = sorted(set(df.home_team) | set(df.away_team))
    n = len(teams)
    idx = {team: i for i, team in enumerate(teams)}
    hi = df.home_team.map(idx).to_numpy(dtype=int)
    ai = df.away_team.map(idx).to_numpy(dtype=int)
    yh = df.home_goals.to_numpy(dtype=int)
    ya = df.away_goals.to_numpy(dtype=int)

    def unpack(theta):
        mu, home_advantage, rho = theta[:3]
        attack_free = theta[3:3 + n - 1]
        defence_free = theta[3 + n - 1:3 + 2 * (n - 1)]
        attack = np.r_[attack_free, -np.sum(attack_free)]
        defence = np.r_[defence_free, -np.sum(defence_free)]
        return mu, home_advantage, rho, attack, defence

    def objective(theta):
        mu, home_advantage, rho, attack, defence = unpack(theta)
        eta_home = np.clip(mu + home_advantage + attack[hi] - defence[ai], -8, 5)
        eta_away = np.clip(mu + attack[ai] - defence[hi], -8, 5)
        lambda_home = np.exp(eta_home)
        lambda_away = np.exp(eta_away)

        nll = np.sum(lambda_home - yh * eta_home + gammaln(yh + 1))
        nll += np.sum(lambda_away - ya * eta_away + gammaln(ya + 1))

        tau = np.ones(len(df), dtype=float)
        mask_00 = (yh == 0) & (ya == 0)
        mask_01 = (yh == 0) & (ya == 1)
        mask_10 = (yh == 1) & (ya == 0)
        mask_11 = (yh == 1) & (ya == 1)
        tau[mask_00] = 1 - lambda_home[mask_00] * lambda_away[mask_00] * rho
        tau[mask_01] = 1 + lambda_home[mask_01] * rho
        tau[mask_10] = 1 + lambda_away[mask_10] * rho
        tau[mask_11] = 1 - rho
        if np.any(tau <= 0) or not np.all(np.isfinite(tau)):
            return 1e20
        return float(nll - np.log(tau).sum() + alpha * (
            np.sum(attack ** 2) + np.sum(defence ** 2)
        ))

    average_goals = max((yh.sum() + ya.sum()) / (2 * len(df)), 0.2)
    initial = np.zeros(3 + 2 * (n - 1), dtype=float)
    initial[0] = math.log(average_goals)
    initial[2] = -0.05
    bounds = [(None, None), (None, None), (-0.15, 0.05)] + [
        (None, None)
    ] * (2 * (n - 1))
    result = minimize(
        objective, initial, method="L-BFGS-B", bounds=bounds,
        options={"maxiter": 4000, "ftol": 1e-11},
    )
    mu, home_advantage, rho, attack, defence = unpack(result.x)
    return {
        "mu": float(mu),
        "home_advantage": float(home_advantage),
        "rho": float(rho),
        "attack": {team: float(attack[idx[team]]) for team in teams},
        "defence": {team: float(defence[idx[team]]) for team in teams},
        "success": bool(result.success),
        "message": str(result.message),
    }


def dixon_coles_matrix(lambda_home, lambda_away, rho):
    result = score_matrix(lambda_home, lambda_away)
    matrix = result["matrix"].copy()
    factors = [
        1 - lambda_home * lambda_away * rho,
        1 + lambda_home * rho,
        1 + lambda_away * rho,
        1 - rho,
    ]
    if min(factors) <= 0:
        raise ValueError(f"Non-positive Dixon-Coles correction factor: {factors}")
    matrix[0, 0] *= factors[0]
    matrix[0, 1] *= factors[1]
    matrix[1, 0] *= factors[2]
    matrix[1, 1] *= factors[3]
    matrix /= matrix.sum()
    return matrix


def main():
    source = OUTPUTS / "laliga_matches_clean.csv"
    if not source.exists():
        raise FileNotFoundError("Run python run_pipeline.py first to create the clean match CSV.")
    matches = clean(pd.read_csv(source, parse_dates=["date"]))
    predictions, folds = [], []

    # Both models use identical expanding-window folds and evaluation matches.
    for index in range(2, len(SEASONS)):
        season = SEASONS[index]
        train_seasons = SEASONS[:index]
        train = matches[matches["season"].isin(train_seasons)].copy()
        evaluation = matches[matches["season"] == season].copy()
        baseline = fit_attack_defence(train, alpha=ALPHA)
        dc = fit_dixon_coles(train, alpha=ALPHA)
        if not baseline.success or not dc["success"]:
            raise RuntimeError(f"Optimizer did not converge for fold {season}.")

        folds.append({
            "season": season,
            "train_seasons": ",".join(train_seasons),
            "train_matches": len(train),
            "evaluation_matches": len(evaluation),
            "dc_rho": dc["rho"],
            "baseline_converged": baseline.success,
            "dc_converged": dc["success"],
        })

        for row in evaluation.itertuples(index=False):
            base_home, base_away = baseline.predict_lambda(row.home_team, row.away_team)
            dc_home = math.exp(
                dc["mu"] + dc["home_advantage"]
                + dc["attack"].get(row.home_team, 0.0)
                - dc["defence"].get(row.away_team, 0.0)
            )
            dc_away = math.exp(
                dc["mu"] + dc["attack"].get(row.away_team, 0.0)
                - dc["defence"].get(row.home_team, 0.0)
            )
            base_matrix = score_matrix(base_home, base_away)["matrix"]
            dc_matrix = dixon_coles_matrix(dc_home, dc_away, dc["rho"])
            base_probs = wdl(base_matrix)
            dc_probs = wdl(dc_matrix)
            predictions.append({
                "season": season,
                "date": row.date.date().isoformat(),
                "home_team": row.home_team,
                "away_team": row.away_team,
                "actual_score": f"{row.home_goals}-{row.away_goals}",
                "actual_class": actual_class(row.home_goals, row.away_goals),
                "base_p_home": base_probs[0],
                "base_p_draw": base_probs[1],
                "base_p_away": base_probs[2],
                "dc_p_home": dc_probs[0],
                "dc_p_draw": dc_probs[1],
                "dc_p_away": dc_probs[2],
                "dc_rho": dc["rho"],
                "base_matrix_sum": float(base_matrix.sum()),
                "dc_matrix_sum": float(dc_matrix.sum()),
                "base_wdl_sum": float(base_probs.sum()),
                "dc_wdl_sum": float(dc_probs.sum()),
                "base_actual_score_probability": float(base_matrix[int(row.home_goals), int(row.away_goals)]) if row.home_goals < base_matrix.shape[0] and row.away_goals < base_matrix.shape[1] else 1e-15,
                "dc_actual_score_probability": float(dc_matrix[int(row.home_goals), int(row.away_goals)]) if row.home_goals < dc_matrix.shape[0] and row.away_goals < dc_matrix.shape[1] else 1e-15,
            })

    frame = pd.DataFrame(predictions)
    outcomes = frame["actual_class"].to_numpy(dtype=int)
    summaries = []
    for season, group in frame.groupby("season", sort=True):
        for model, columns, score_column in [
            ("independent_poisson", ["base_p_home", "base_p_draw", "base_p_away"], "base_actual_score_probability"),
            ("dixon_coles", ["dc_p_home", "dc_p_draw", "dc_p_away"], "dc_actual_score_probability"),
        ]:
            probabilities = group[columns].to_numpy(dtype=float)
            y = group["actual_class"].to_numpy(dtype=int)
            metric = score_metrics(probabilities, y)
            summaries.append({
                "season": season,
                "model": model,
                "matches": len(group),
                "log_loss": metric[0],
                "brier": metric[1],
                "accuracy": metric[2],
                "mean_actual_score_probability": float(group[score_column].mean()),
            })

    overall = []
    for model, columns, score_column in [
        ("independent_poisson", ["base_p_home", "base_p_draw", "base_p_away"], "base_actual_score_probability"),
        ("dixon_coles", ["dc_p_home", "dc_p_draw", "dc_p_away"], "dc_actual_score_probability"),
    ]:
        probabilities = frame[columns].to_numpy(dtype=float)
        metric = score_metrics(probabilities, outcomes)
        overall.append({
            "model": model,
            "matches": len(frame),
            "log_loss": metric[0],
            "brier": metric[1],
            "accuracy": metric[2],
            "mean_actual_score_probability": float(frame[score_column].mean()),
        })

    # Paired bootstrap over per-match proper scores; negative deltas favor Dixon-Coles.
    raw_probabilities = frame[["base_p_home", "base_p_draw", "base_p_away"]].to_numpy(dtype=float)
    dc_probabilities = frame[["dc_p_home", "dc_p_draw", "dc_p_away"]].to_numpy(dtype=float)
    row_indices = np.arange(len(outcomes))
    raw_nll = -np.log(np.clip(raw_probabilities[row_indices, outcomes], 1e-15, 1.0))
    dc_nll = -np.log(np.clip(dc_probabilities[row_indices, outcomes], 1e-15, 1.0))
    one_hot = np.eye(3)[outcomes]
    raw_brier = ((raw_probabilities - one_hot) ** 2).sum(axis=1)
    dc_brier = ((dc_probabilities - one_hot) ** 2).sum(axis=1)
    differences = {
        "log_loss": dc_nll - raw_nll,
        "brier": dc_brier - raw_brier,
    }
    rng = np.random.default_rng(20261218)
    bootstrap_rows = []
    bootstrap_replicates = 20000
    for metric_name, values in differences.items():
        samples = np.empty(bootstrap_replicates, dtype=float)
        for b in range(bootstrap_replicates):
            sample_indices = rng.integers(0, len(values), size=len(values))
            samples[b] = values[sample_indices].mean()
        bootstrap_rows.append({
            "metric": metric_name,
            "mean_delta_dc_minus_base": float(values.mean()),
            "ci_2_5": float(np.quantile(samples, 0.025)),
            "ci_97_5": float(np.quantile(samples, 0.975)),
            "bootstrap_replicates": bootstrap_replicates,
            "random_seed": 20261218,
        })

    assert np.allclose(frame["dc_matrix_sum"], 1.0, atol=1e-10)
    assert np.allclose(frame["dc_wdl_sum"], 1.0, atol=1e-10)
    frame.to_csv(OUTPUTS / "dixon_coles_predictions.csv", index=False)
    pd.DataFrame(folds).to_csv(OUTPUTS / "dixon_coles_fold_details.csv", index=False)
    pd.DataFrame(summaries).to_csv(OUTPUTS / "dixon_coles_summary_by_season.csv", index=False)
    pd.DataFrame(overall).to_csv(OUTPUTS / "dixon_coles_summary_overall.csv", index=False)
    pd.DataFrame(bootstrap_rows).to_csv(OUTPUTS / "dixon_coles_bootstrap.csv", index=False)
    print("FOLD DETAILS")
    print(pd.DataFrame(folds).to_string(index=False))
    print("\nBY SEASON")
    print(pd.DataFrame(summaries).to_string(index=False))
    print("\nOVERALL")
    print(pd.DataFrame(overall).to_string(index=False))
    print("\\nPAIRED BOOTSTRAP")
    print(pd.DataFrame(bootstrap_rows).to_string(index=False))


if __name__ == "__main__":
    main()
