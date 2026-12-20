"""Leakage-aware expanding-window V1.6 Poisson runner for V2.1 fold manifests.

This first executable model runner uses only canonical historical result rows.
It intentionally excludes unverified news, odds, lineup, and source-capture
snapshots. Same-date fixtures are forecast before that date's results update
team histories. Every fold is fitted only on strictly earlier dates.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from chronological_walkforward_split_v21 import chronological_split
from walkforward_fold_manifest_v21 import validate_fixture_rows
from review_metrics_v21 import score_forecast, ReviewMetricError

CLASSES = ("H", "D", "A")


def _validate_fold_specs(specs: Any) -> list[dict[str, str]]:
    if not isinstance(specs, list) or not specs:
        raise ValueError("fold_specs_must_be_nonempty_list")
    ids = set()
    out = []
    for i, spec in enumerate(specs):
        if not isinstance(spec, dict):
            raise ValueError(f"fold_{i}_must_be_object")
        fid = spec.get("fold_id", f"fold_{i+1:02d}")
        if not isinstance(fid, str) or not fid.strip() or fid in ids:
            raise ValueError("fold_id_must_be_unique_nonempty")
        ids.add(fid)
        for key in ("train_end", "test_start", "test_end"):
            if key not in spec:
                raise ValueError(f"fold_{fid}_missing_{key}")
        out.append({"fold_id": fid, "train_end": spec["train_end"],
                    "test_start": spec["test_start"], "test_end": spec["test_end"]})
    return out


def _actual_class(hg: int, ag: int) -> int:
    return 0 if hg > ag else 1 if hg == ag else 2


def _matrix(lh: float, la: float, max_goals: int = 10) -> list[list[float]]:
    if not (math.isfinite(lh) and math.isfinite(la) and lh > 0 and la > 0):
        raise ValueError("expected_goals_must_be_positive_finite")
    home = [math.exp(-lh + g * math.log(lh) - math.lgamma(g + 1)) for g in range(max_goals + 1)]
    away = [math.exp(-la + g * math.log(la) - math.lgamma(g + 1)) for g in range(max_goals + 1)]
    matrix = [[home[i] * away[j] for j in range(max_goals + 1)] for i in range(max_goals + 1)]
    total = sum(sum(row) for row in matrix)
    # Conditional renormalization on the registered finite score grid; explicit
    # truncation is recorded in each artifact for auditability.
    return [[x / total for x in row] for row in matrix]


def _wdl(matrix: list[list[float]]) -> list[float]:
    h = d = a = 0.0
    for i, row in enumerate(matrix):
        for j, p in enumerate(row):
            if i > j:
                h += p
            elif i == j:
                d += p
            else:
                a += p
    return [h, d, a]


def _fit(train: list[dict[str, Any]], alpha: float = 0.08) -> dict[str, Any]:
    # Simple, transparent V1.6-style attack/defence Poisson model.
    # Uses only prior training fixtures; no external covariates.
    teams = sorted({x["home_team"] for x in train} | {x["away_team"] for x in train})
    if len(train) < 30 or len(teams) < 2:
        raise ValueError("training_fold_needs_at_least_30_matches_and_2_teams")
    n = len(teams)
    idx = {team: i for i, team in enumerate(teams)}
    hi = np.array([idx[x["home_team"]] for x in train], dtype=int)
    ai = np.array([idx[x["away_team"]] for x in train], dtype=int)
    yh = np.array([x["ft_score"][0] for x in train], dtype=float)
    ya = np.array([x["ft_score"][1] for x in train], dtype=float)
    avg = max((yh.sum() + ya.sum()) / (2 * len(train)), 0.2)
    theta = np.zeros(1 + 1 + 2 * (n - 1), dtype=float)
    theta[0] = math.log(avg)

    try:
        from scipy.optimize import minimize
        from scipy.special import gammaln
    except ImportError as exc:
        raise RuntimeError("scipy_required_for_model_fit") from exc

    def unpack(t):
        mu, home_adv = t[:2]
        attack = np.r_[t[2:2+n-1], -np.sum(t[2:2+n-1])]
        defence = np.r_[t[2+n-1:2+2*(n-1)], -np.sum(t[2+n-1:2+2*(n-1)])]
        return mu, home_adv, attack, defence

    def objective(t):
        mu, ha, att, deff = unpack(t)
        eh = np.clip(mu + ha + att[hi] - deff[ai], -8, 5)
        ea = np.clip(mu + att[ai] - deff[hi], -8, 5)
        loss = np.sum(np.exp(eh) - yh * eh + gammaln(yh + 1))
        loss += np.sum(np.exp(ea) - ya * ea + gammaln(ya + 1))
        return float(loss + alpha * (np.sum(att**2) + np.sum(deff**2)))

    result = minimize(objective, theta, method="L-BFGS-B",
                     options={"maxiter": 2500, "ftol": 1e-10})
    if not result.success or not math.isfinite(float(result.fun)):
        raise RuntimeError(f"model_optimizer_failed:{result.message}")
    mu, ha, att, deff = unpack(result.x)
    return {"teams": teams, "mu": float(mu), "home_advantage": float(ha),
            "attack": {team: float(att[idx[team]]) for team in teams},
            "defence": {team: float(deff[idx[team]]) for team in teams},
            "alpha": alpha, "optimizer_message": str(result.message)}


def _predict(model: dict[str, Any], home: str, away: str) -> tuple[float, float]:
    # Newly promoted/unseen teams receive neutral league-average attack/defence (0).
    # This preserves forecast coverage but is a deliberately weak prior; report it.
    attack_home = model["attack"].get(home, 0.0)
    defence_home = model["defence"].get(home, 0.0)
    attack_away = model["attack"].get(away, 0.0)
    defence_away = model["defence"].get(away, 0.0)
    lh = math.exp(np.clip(model["mu"] + model["home_advantage"] +
                          attack_home - defence_away, -8, 5))
    la = math.exp(np.clip(model["mu"] + attack_away -
                          defence_home, -8, 5))
    return lh, la


def run_folds(fixtures: list[dict[str, Any]], specs: list[dict[str, str]],
              alpha: float = 0.08, max_goals: int = 10) -> dict[str, Any]:
    rows = validate_fixture_rows(fixtures)
    outputs = []
    for spec in specs:
        split = chronological_split(rows, spec["train_end"], spec["test_start"], spec["test_end"])
        train = split["train"]
        test = split["test"]
        model = _fit(train, alpha=alpha)
        forecasts = []
        # All test matches are evaluated with one fixed model trained before
        # the test period. This is expanding-window season/fold evaluation.
        for match in test:
            lh, la = _predict(model, match["home_team"], match["away_team"])
            matrix = _matrix(lh, la, max_goals=max_goals)
            kickoff = match.get("kickoff_at")
            forecast_at = match.get("forecast_at")
            if not isinstance(kickoff, str) or not isinstance(forecast_at, str):
                raise ValueError(f"fixture_{match['fixture_id']}_requires_forecast_at_and_kickoff_at_timezone_datetimes")
            record = {
                "fixture_id": match["fixture_id"],
                "forecast_at": forecast_at,
                "kickoff_at": kickoff,
                "actual_home_goals": match["ft_score"][0],
                "actual_away_goals": match["ft_score"][1],
                "score_matrix": matrix,
            }
            # Metric validation enforces forecast timestamp strictly before kickoff.
            try:
                scored = score_forecast(record)
            except ReviewMetricError as exc:
                raise ValueError(f"fixture_{match['fixture_id']}_forecast_validation_failed:{exc}") from exc
            forecasts.append({
                **record,
                "home_team": match["home_team"], "away_team": match["away_team"],
                "actual_class": _actual_class(*match["ft_score"]),
                "lambda_home": lh, "lambda_away": la,
                "score_grid_max_goals": max_goals,
                "score_grid_truncated_and_renormalized": True,
                "wdl_probabilities": _wdl(matrix),
                "scoring": scored,
            })
        outputs.append({
            "schema": "longpan_v21_frozen_forecast_artifact_v1",
            "status": "frozen_forecasts",
            "fold_id": spec["fold_id"],
            "train_end_exclusive": split["train_end_exclusive"],
            "test_start_exclusive": split["test_start_exclusive"],
            "test_end_inclusive": split["test_end_inclusive"],
            "train_matches": len(train), "test_matches": len(test),
            "purged_boundary_matches": len(split["purged_boundary_rows"]),
            "model": "V1.6-style regularized attack_defence Poisson",
            "model_fit_performed": True, "predictions_generated": True,
            "forecast_timestamp_verified_from_source": False,
            "limitations": [
                "Historical final-score archive does not verify forecast source capture timestamp.",
                "Forecast and kickoff timezone timestamps are supplied in fixture records and validated, not independently sourced.",
                "No odds, lineup, injury, news or team-strength covariates in this first runner.",
                "Poisson score grid is finite and conditionally renormalized; tail mass is not separately retained.",
                "This experimental runner does not alter V1.6 production.",
            ],
            "forecasts": forecasts,
        })
    return {"schema": "longpan_v21_expanding_window_run_v1",
            "status": "experimental_oos_runner_not_production",
            "fold_count": len(outputs), "folds": outputs}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", required=True, type=Path)
    parser.add_argument("--folds", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--alpha", type=float, default=0.08)
    parser.add_argument("--max-goals", type=int, default=10)
    args = parser.parse_args()
    fixtures = json.loads(args.fixtures.read_text(encoding="utf-8"))
    specs = _validate_fold_specs(json.loads(args.folds.read_text(encoding="utf-8")))
    result = run_folds(fixtures, specs, alpha=args.alpha, max_goals=args.max_goals)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for fold in result["folds"]:
        path = args.output_dir / f"{fold['fold_id']}.json"
        path.write_text(json.dumps(fold, indent=2, ensure_ascii=False) + "\\n", encoding="utf-8")
    summary = {"schema": result["schema"], "status": result["status"],
               "fold_count": result["fold_count"],
               "artifacts": [f"{x['fold_id']}.json" for x in result["folds"]]}
    (args.output_dir / "run_summary.json").write_text(json.dumps(summary, indent=2) + "\\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
