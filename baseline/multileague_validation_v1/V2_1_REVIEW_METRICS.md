# V2.1 probability review metrics

## Scope
Scores frozen pre-match probability records after the result is known. This utility does not fit, calibrate, tune, or replace any model.

## Strict input contract
Each record contains unique fixture_id, forecast_at and kickoff_at with explicit timezone, actual full-time home/away goals, and a normalized score_matrix. Forecast timestamp must precede kickoff. Score matrix is rectangular, finite, non-negative and sums to one. Actual score must lie within matrix support. Cup records must state the competition's chosen target explicitly upstream (this scorer assumes the supplied result is the target, normally 90-minute FT).

## Metrics
- W/D/L probabilities are summed from the exact same score matrix.
- W/D/L log loss and 3-class Brier score.
- Exact score probability/log loss and full score-matrix Brier.
- Per-fixture correctness and aggregate means.
- Duplicate fixture IDs are rejected; no missing results are imputed.

## Limitations
Accuracy tie-breaking is deterministic (H then D then A). Log loss floors zero probabilities at 1e-15. Matrix Brier scores depend on the score-grid support and must be compared only across consistent grids. This is an evaluation layer, not a production prediction pipeline.
