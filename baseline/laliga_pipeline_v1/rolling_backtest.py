from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar

from longpan_engine import fit_attack_defence, score_matrix

ROOT = Path(__file__).resolve().parent
OUTPUTS = ROOT / "outputs"
SEASONS = ["2015-16", "2016-17", "2017-18", "2018-19", "2019-20", "2020-21"]
ALPHA = 0.08


def wdl(matrix):
    return np.array([
        np.tril(matrix, -1).sum(),
        np.trace(matrix),
        np.triu(matrix, 1).sum(),
    ], dtype=float)


def temperature_matrix(matrix, temperature):
    """Power-temperature the full score matrix; derive W/D/L only afterwards."""
    if not np.isfinite(temperature) or temperature <= 0:
        raise ValueError("Temperature must be finite and positive.")
    scaled = np.power(np.maximum(matrix, 1e-300), 1.0 / temperature)
    return scaled / scaled.sum()


def actual_class(home_goals, away_goals):
    return 0 if home_goals > away_goals else (1 if home_goals == away_goals else 2)


def fit_temperature(rows):
    if not rows:
        return 1.0, float("nan")

    def objective(log_temperature):
        temperature = float(np.exp(log_temperature))
        loss = 0.0
        for row in rows:
            result = score_matrix(row["lambda_home"], row["lambda_away"])
            calibrated = wdl(temperature_matrix(result["matrix"], temperature))
            loss -= math.log(max(calibrated[row["actual_class"]], 1e-15))
        return loss / len(rows)

    result = minimize_scalar(
        objective, bounds=(-1.8, 1.8), method="bounded",
        options={"xatol": 1e-5},
    )
    return float(np.exp(result.x)), float(result.fun)


def metrics(probabilities, outcomes):
    p = np.clip(np.asarray(probabilities, dtype=float), 1e-15, 1.0)
    p = p / p.sum(axis=1, keepdims=True)
    y = np.asarray(outcomes, dtype=int)
    one_hot = np.eye(3)[y]
    return {
        "log_loss": float(-np.log(p[np.arange(len(y)), y]).mean()),
        "brier": float(((p - one_hot) ** 2).sum(axis=1).mean()),
        "accuracy": float((p.argmax(axis=1) == y).mean()),
    }


def ece_by_class(probabilities, outcomes, bins=10):
    y = np.asarray(outcomes, dtype=int)
    labels = ["home_win", "draw", "away_win"]
    rows = []
    for k, label in enumerate(labels):
        confidence = probabilities[:, k]
        observed = (y == k).astype(float)
        ece = 0.0
        for b in range(bins):
            low, high = b / bins, (b + 1) / bins
            mask = (confidence >= low) & (
                (confidence < high) if b < bins - 1 else (confidence <= high)
            )
            if mask.any():
                ece += mask.mean() * abs(confidence[mask].mean() - observed[mask].mean())
        rows.append({
            "class": label,
            "ece_10_bins": float(ece),
            "mean_predicted": float(confidence.mean()),
            "observed_rate": float(observed.mean()),
        })
    return rows


def main():
    source = OUTPUTS / "laliga_matches_clean.csv"
    if not source.exists():
        raise FileNotFoundError("Run python run_pipeline.py first to create the clean match CSV.")

    matches = pd.read_csv(source, parse_dates=["date"])
    oof_rows, predictions, fold_details = [], [], []

    # Expanding-window walk-forward: every evaluation season is strictly after its training data.
    for index in range(2, len(SEASONS)):
        season = SEASONS[index]
        train_seasons = SEASONS[:index]
        train = matches[matches["season"].isin(train_seasons)].copy()
        evaluation = matches[matches["season"] == season].copy()
        model = fit_attack_defence(train, alpha=ALPHA)
        if not model.success:
            raise RuntimeError(f"Model failed to converge for {season}: {model.message}")

        fold = []
        for row in evaluation.itertuples(index=False):
            lambda_home, lambda_away = model.predict_lambda(row.home_team, row.away_team)
            result = score_matrix(lambda_home, lambda_away)
            outcome = actual_class(row.home_goals, row.away_goals)
            probabilities = wdl(result["matrix"])
            record = {
                "season": season,
                "date": row.date.date().isoformat(),
                "home_team": row.home_team,
                "away_team": row.away_team,
                "actual_score": f"{row.home_goals}-{row.away_goals}",
                "actual_class": outcome,
                "lambda_home": lambda_home,
                "lambda_away": lambda_away,
                "raw_p_home": probabilities[0],
                "raw_p_draw": probabilities[1],
                "raw_p_away": probabilities[2],
                "truncated_tail_mass": result["truncated_tail_mass"],
            }
            fold.append(record)
            oof_rows.append(record)

        # Only previous-season out-of-fold forecasts may train this fold's calibrator.
        prior_oof = [
            item for item in oof_rows
            if SEASONS.index(item["season"]) < index
            and SEASONS.index(item["season"]) >= 2
        ]
        temperature, calibration_train_nll = fit_temperature(prior_oof)

        for record in fold:
            result = score_matrix(record["lambda_home"], record["lambda_away"])
            calibrated_matrix = temperature_matrix(result["matrix"], temperature)
            calibrated = wdl(calibrated_matrix)
            record.update({
                "temperature": temperature,
                "calibration_training_matches": len(prior_oof),
                "calibrated_p_home": calibrated[0],
                "calibrated_p_draw": calibrated[1],
                "calibrated_p_away": calibrated[2],
                "calibrated_matrix_sum": float(calibrated_matrix.sum()),
                "calibrated_wdl_sum": float(calibrated.sum()),
            })
            predictions.append(record)

        fold_details.append({
            "season": season,
            "train_seasons": ",".join(train_seasons),
            "train_matches": len(train),
            "evaluation_matches": len(evaluation),
            "optimizer_success": model.success,
            "temperature": temperature,
            "calibration_training_matches": len(prior_oof),
            "calibrator_train_log_loss": calibration_train_nll,
        })

    frame = pd.DataFrame(predictions)
    outcomes = frame["actual_class"].to_numpy(dtype=int)
    raw = frame[["raw_p_home", "raw_p_draw", "raw_p_away"]].to_numpy(dtype=float)
    calibrated = frame[["calibrated_p_home", "calibrated_p_draw", "calibrated_p_away"]].to_numpy(dtype=float)
    assert np.allclose(calibrated.sum(axis=1), 1.0, atol=1e-10)
    assert np.allclose(frame["calibrated_matrix_sum"], 1.0, atol=1e-10)
    assert np.allclose(frame["calibrated_wdl_sum"], 1.0, atol=1e-10)

    summaries = []
    for season, group in frame.groupby("season", sort=True):
        indices = group.index.to_numpy()
        raw_metrics = metrics(raw[indices], outcomes[indices])
        calibrated_metrics = metrics(calibrated[indices], outcomes[indices])
        summaries.append({
            "season": season,
            "matches": len(group),
            "temperature": float(group["temperature"].iloc[0]),
            **{f"raw_{key}": value for key, value in raw_metrics.items()},
            **{f"calibrated_{key}": value for key, value in calibrated_metrics.items()},
            "log_loss_delta_cal_minus_raw": calibrated_metrics["log_loss"] - raw_metrics["log_loss"],
            "brier_delta_cal_minus_raw": calibrated_metrics["brier"] - raw_metrics["brier"],
        })

    overall = []
    for label, probabilities in [("raw", raw), ("calibrated", calibrated)]:
        overall.append({"model": label, "matches": len(frame), **metrics(probabilities, outcomes)})

    diagnostics = []
    for label, probabilities in [("raw", raw), ("calibrated", calibrated)]:
        diagnostics.extend({"model": label, **item} for item in ece_by_class(probabilities, outcomes))

    pd.DataFrame(fold_details).to_csv(OUTPUTS / "rolling_fold_details.csv", index=False)
    frame.to_csv(OUTPUTS / "rolling_predictions.csv", index=False)
    pd.DataFrame(summaries).to_csv(OUTPUTS / "rolling_summary_by_season.csv", index=False)
    pd.DataFrame(overall).to_csv(OUTPUTS / "rolling_summary_overall.csv", index=False)
    pd.DataFrame(diagnostics).to_csv(OUTPUTS / "calibration_diagnostics.csv", index=False)

    print("FOLD DETAILS")
    print(pd.DataFrame(fold_details).to_string(index=False))
    print("\nSEASON SUMMARY")
    print(pd.DataFrame(summaries).to_string(index=False))
    print("\nOVERALL")
    print(pd.DataFrame(overall).to_string(index=False))
    print("\nCALIBRATION DIAGNOSTICS")
    print(pd.DataFrame(diagnostics).to_string(index=False))


if __name__ == "__main__":
    main()
