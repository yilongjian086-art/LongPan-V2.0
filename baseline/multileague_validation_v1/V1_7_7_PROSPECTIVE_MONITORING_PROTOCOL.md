# LongPan V1.7.7 - 2026-27 locked prospective monitoring protocol

Frozen: 2026-12-19, after V1.7.5 and V1.7.6 review.

## Purpose

Continue the untouched 2026-27 prospective evaluation without changing the trained model, season-transition policy, or hyperparameters. The initial seed is the V1.7.5 evaluation through 2026-12-18.

## Frozen model boundary

- Training data: 2015-16 through 2025-26 only.
- Test season: 2026-27 only.
- Candidate: Policy B, 10% offseason Elo regression.
- References: Policy A carry-forward and V1.6 independent Poisson.
- Elo K=20, Elo home advantage=65, initial rating=1500, Elo scale=400, Poisson alpha=0.08.
- No refitting beta, attack/defence, league scoring levels, calibration, or hyperparameters from 2026-27 outcomes.
- Same-date fixtures must all be predicted before any result on that date updates Elo.
- W/D/L probabilities must continue to be derived from each model's own score matrix.

## Seed snapshot

- Cutoff: 2026-12-18 inclusive.
- Completed fixtures: 268 (EPL 150, Bundesliga 118).
- Per-model predictions: 804 (three models per fixture).
- Seed prediction file: outputs/multileague_v175_prospective_predictions.csv.
- Seed sources, aliases, hashes, and cutoff exception: V1_7_5_1_DATA_SOURCE_MANIFEST.md and V1_7_5_1_DATA_CUTOFF_ADDENDUM.md.

## Append-only monitoring rules

1. Every new source snapshot receives a unique snapshot ID, explicit completed-match cutoff, source SHA-256, prediction-file SHA-256, and retrieval date.
2. The incremental prediction ledger may contain only fixtures dated after the previous cutoff. Each new fixture must have exactly one A, B, and V1.6 prediction.
3. An already recorded (model, match_id) row is immutable. An identical repeated row is idempotently ignored; any changed probability, score matrix, score, team, date, or metric causes a hard failure.
4. Backdated fixtures, source corrections to prior rows, duplicate fixtures, missing model rows, missing FT scores, unknown teams, and probability-integrity failures stop the update. Corrections require a separately reviewed correction protocol; they are never silently overwritten.
5. A source snapshot is archived before its outputs are appended. Do not replace the V1.7.5 seed files.
6. Cumulative summaries are recomputed from the immutable seed plus appended rows. Report EPL, Bundesliga, and pooled metrics separately.

## Metrics and interpretation

Continue reporting W/D/L Log Loss and Brier, exact-score Log Loss and score-matrix Brier, and highest-probability scoreline accuracy (diagnostic only). Do not interpret one matchday or one league's short-term change as proof of model superiority. Date-block intervals may be recomputed after sufficient additional fixtures, but no candidate or parameter selection is permitted from these monitoring updates.

## Implementation boundary

V1.7.7 establishes and validates the append-only ledger. It does not yet automate downloading external data or fabricate predictions for matches that have not completed. New prediction snapshots must be produced from the frozen A/B/V1.6 models using only information available before each fixture, then supplied to the ledger. Automated source refresh is a separate step after the source provider's update behavior is verified.

## Production decision

V1.6 independent Poisson remains the production baseline. Policy B remains experimental until a full 2026-27 season-level evaluation and further untouched evidence are available.
