"""Score frozen walk-forward forecast artifacts and summarize metrics by fold.

This is the evaluation stage after a model runner has emitted pre-kickoff score
matrices. It does not fit models or generate predictions.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from review_metrics_v21 import score_forecast, ReviewMetricError


def score_artifact(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("artifact_must_be_object")
    if payload.get("status") not in ("frozen_forecasts", "forecast_artifact"):
        raise ValueError("artifact_status_must_identify_frozen_forecasts")
    fold_id = payload.get("fold_id")
    if not isinstance(fold_id, str) or not fold_id.strip():
        raise ValueError("fold_id_required")
    records = payload.get("forecasts")
    if not isinstance(records, list) or not records:
        raise ValueError("forecasts_must_be_nonempty_list")
    scored = []
    seen = set()
    for index, record in enumerate(records):
        try:
            row = score_forecast(record)
        except ReviewMetricError as exc:
            raise ValueError(f"fold_{fold_id}_forecast_{index}_invalid:{exc}") from exc
        if row["fixture_id"] in seen:
            raise ValueError(f"fold_{fold_id}_duplicate_fixture_id:{row['fixture_id']}")
        seen.add(row["fixture_id"])
        scored.append(row)
    n = len(scored)
    return {
        "fold_id": fold_id,
        "n": n,
        "wdl_accuracy": sum(x["wdl_correct"] for x in scored) / n,
        "mean_wdl_log_loss": sum(x["wdl_log_loss"] for x in scored) / n,
        "mean_wdl_brier": sum(x["wdl_brier"] for x in scored) / n,
        "mean_exact_score_log_loss": sum(x["exact_score_log_loss"] for x in scored) / n,
        "mean_score_matrix_brier": sum(x["score_matrix_brier"] for x in scored) / n,
        "per_match": scored,
    }


def evaluate_artifacts(paths: list[Path]) -> dict[str, Any]:
    folds = [score_artifact(json.loads(path.read_text(encoding="utf-8"))) for path in paths]
    ids = [row["fold_id"] for row in folds]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate_fold_id_across_artifacts")
    total_n = sum(row["n"] for row in folds)
    # Match-weighted pooled metrics are calculated from individual scored records,
    # never from the unweighted mean of fold-level means.
    matches = [match for fold in folds for match in fold["per_match"]]
    pooled = {
        "n": total_n,
        "wdl_accuracy": sum(x["wdl_correct"] for x in matches) / total_n,
        "mean_wdl_log_loss": sum(x["wdl_log_loss"] for x in matches) / total_n,
        "mean_wdl_brier": sum(x["wdl_brier"] for x in matches) / total_n,
        "mean_exact_score_log_loss": sum(x["exact_score_log_loss"] for x in matches) / total_n,
        "mean_score_matrix_brier": sum(x["score_matrix_brier"] for x in matches) / total_n,
    }
    return {
        "schema": "longpan_v21_walkforward_scoring_report_v1",
        "status": "scored_frozen_forecasts_not_model_fit",
        "model_fit_performed": False,
        "predictions_generated": False,
        "fold_count": len(folds),
        "pooled_match_weighted": pooled,
        "folds": folds,
        "metric_conventions": {
            "wdl_brier": "sum of three class squared errors per fixture",
            "score_matrix_brier": "sum of squared errors over all score cells per fixture",
            "log_loss": "natural log loss; zero probability floored at 1e-15",
            "pooled": "match-weighted from per-match scores; not average of fold means",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", nargs="+", required=True, type=Path,
                        help="JSON frozen-forecast artifacts, one per fold")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = evaluate_artifacts(args.artifacts)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\\n",
                           encoding="utf-8")
    print(f"Scored {report['pooled_match_weighted']['n']} forecasts across "
          f"{report['fold_count']} folds; report={args.output}")


if __name__ == "__main__":
    main()
