"""Strict post-match scoring for frozen pre-match LongPan forecasts."""
from __future__ import annotations
from datetime import datetime
import math
from typing import Any, Iterable

EPS = 1e-15
CLASSES = ("H", "D", "A")

class ReviewMetricError(ValueError):
    """Forecast/result record violates the scoring contract."""

def _parse_datetime(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ReviewMetricError(f"{field} must be a non-empty ISO datetime string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ReviewMetricError(f"{field} must be ISO datetime") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ReviewMetricError(f"{field} must include an explicit timezone")
    return parsed

def _validate_score(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ReviewMetricError(f"{field} must be a non-negative integer")
    return value

def _validate_matrix(matrix: Any) -> list[list[float]]:
    if not isinstance(matrix, list) or not matrix or any(not isinstance(r, list) or not r for r in matrix):
        raise ReviewMetricError("score_matrix must be a non-empty rectangular list")
    if any(len(r) != len(matrix[0]) for r in matrix):
        raise ReviewMetricError("score_matrix must be rectangular")
    out = []
    for row in matrix:
        vals = []
        for x in row:
            if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x < 0:
                raise ReviewMetricError("matrix cells must be finite non-negative numeric probabilities")
            vals.append(float(x))
        out.append(vals)
    total = sum(map(sum, out))
    if not math.isclose(total, 1.0, rel_tol=0, abs_tol=1e-8):
        raise ReviewMetricError(f"score_matrix must sum to 1.0 (got {total:.12g})")
    return out

def _wdl(matrix):
    h = d = a = 0.0
    for i, row in enumerate(matrix):
        for j, p in enumerate(row):
            if i > j: h += p
            elif i == j: d += p
            else: a += p
    return [h, d, a]

def score_forecast(record: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(record, dict): raise ReviewMetricError("record must be an object")
    fid = record.get("fixture_id")
    if not isinstance(fid, str) or not fid.strip(): raise ReviewMetricError("fixture_id required")
    issued = _parse_datetime(record.get("forecast_at"), "forecast_at")
    kickoff = _parse_datetime(record.get("kickoff_at"), "kickoff_at")
    if issued >= kickoff: raise ReviewMetricError("forecast_at must be strictly before kickoff_at")
    hg = _validate_score(record.get("actual_home_goals"), "actual_home_goals")
    ag = _validate_score(record.get("actual_away_goals"), "actual_away_goals")
    matrix = _validate_matrix(record.get("score_matrix"))
    if hg >= len(matrix) or ag >= len(matrix[0]):
        raise ReviewMetricError("actual score falls outside score_matrix support")
    p = _wdl(matrix)
    actual = 0 if hg > ag else 1 if hg == ag else 2
    onehot = [float(i == actual) for i in range(3)]
    wdl_brier = sum((x-y)**2 for x,y in zip(p, onehot))
    matrix_brier = sum((matrix[i][j] - float((i,j)==(hg,ag)))**2
                       for i in range(len(matrix)) for j in range(len(matrix[0])))
    predicted = max(range(3), key=lambda i: p[i])
    exact_p = matrix[hg][ag]
    logloss = lambda x: -math.log(max(x, EPS))
    return {"fixture_id": fid, "predicted_wdl": CLASSES[predicted], "actual_wdl": CLASSES[actual],
            "wdl_correct": predicted == actual, "wdl_probabilities": dict(zip(CLASSES, p)),
            "wdl_log_loss": logloss(p[actual]), "wdl_brier": wdl_brier,
            "exact_score_probability": exact_p, "exact_score_log_loss": logloss(exact_p),
            "score_matrix_brier": matrix_brier, "actual_score": f"{hg}-{ag}"}

def evaluate_forecasts(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    scored, seen = [], set()
    for record in records:
        row = score_forecast(record)
        if row["fixture_id"] in seen: raise ReviewMetricError(f"duplicate fixture_id: {row['fixture_id']}")
        seen.add(row["fixture_id"]); scored.append(row)
    if not scored: raise ReviewMetricError("at least one forecast record is required")
    n = len(scored)
    return {"n": n, "wdl_accuracy": sum(x["wdl_correct"] for x in scored)/n,
            "mean_wdl_log_loss": sum(x["wdl_log_loss"] for x in scored)/n,
            "mean_wdl_brier": sum(x["wdl_brier"] for x in scored)/n,
            "mean_exact_score_log_loss": sum(x["exact_score_log_loss"] for x in scored)/n,
            "mean_score_matrix_brier": sum(x["score_matrix_brier"] for x in scored)/n,
            "per_match": scored,
            "metric_conventions": {"wdl_brier":"sum of 3 class squared errors per fixture",
                "score_matrix_brier":"sum of squared errors over score cells per fixture",
                "log_loss":"natural log loss; zero probability floored at 1e-15",
                "accuracy":"argmax matrix-derived H/D/A; ties break H then D then A"}}
