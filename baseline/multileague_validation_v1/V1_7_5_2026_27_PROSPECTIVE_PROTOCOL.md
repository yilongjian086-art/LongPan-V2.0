# LongPan V1.7.5 - 2026-27 prospective-to-date validation protocol

Protocol originally frozen on 2026-12-19 before scoring 2026-27 results; cutoff clarified to 2026-12-18 in V1.7.5.1 before model scoring.

## Purpose

V1.7.4 completed a one-time 2025-26 temporal holdout. Policy B (10% offseason regression toward Elo 1500) improved primary-loss point estimates against both carry-forward and V1.6 in both leagues, but the Bundesliga date-block intervals were inconclusive. This follow-up tests whether the direction persists in the next season without changing the model.

## Frozen model choices

- Candidate: Policy B, 10% annual season regression toward 1500.
- Reference A: carry-forward.
- Reference B: V1.6 independent Poisson.
- Policy C remains excluded because V1.7.3.1 found no stable incremental advantage over Policy B across both leagues.
- No other decay rates, K factors, Elo home advantages, initial ratings, scales, regularization values, calibration, or model structures may be searched using 2026-27 results.

## Frozen temporal boundary

- Training: 2015-16 through 2025-26.
- Prospective test: 2026-27 matches with source match date on or before 2026-12-19.
- Matches dated after 2026-12-18 are excluded from this evaluation.
- Coefficients (Elo beta, attack/defence, league scoring level, and home advantage) are fitted only on training data through 2025-26.
- Test-season results may update Elo ratings chronologically only after all fixtures on the same date have been predicted. They must never refit model coefficients or alter the frozen policy.
- Hyperparameters remain Elo K=20, Elo home advantage=65, initial rating=1500, Elo scale=400, and Poisson alpha=0.08.
- Policy B applies its 10% regression at the 2026-27 season boundary. Policy A carries ratings forward unchanged.
- W/D/L probabilities are always summed from each model's own score matrix.

## Strict partial-season data gate

- Preserve the exact upstream source URLs, Git blob hashes, raw SHA-256 values, retrieval date, and alias changes.
- Audit the complete 2026-27 season source schedule for valid dates, team names, duplicate fixtures, and the expected 20 EPL / 18 Bundesliga teams.
- For fixtures dated on or before 2026-12-18, every fixture must have a valid integer full-time score. If a past-dated fixture has no FT score, stop and investigate; do not silently drop it.
- Fixtures dated after 2026-12-18 are not scored and are excluded from the test prediction set.
- Apply explicit team aliases identically to training and test data. Unknown team names or alias collisions stop the evaluation.
- Do not require a full-season match count because this is a prospective partial-season evaluation. Report the exact played fixture count and cutoff date for each league.
- If either league fails the strict gate, stop without scoring a partial/cleaned subset.

## Evaluation

Report each league separately and pooled, comparing Policy B against Policy A and V1.6 on identical fixtures:
1. W/D/L Log Loss (primary)
2. Exact-score Log Loss (primary)
3. W/D/L Brier (secondary)
4. Score-matrix Brier (secondary)
5. Highest-probability scoreline accuracy (diagnostic)

Use paired match-date block bootstrap with 20,000 replicates. Positive reference-minus-candidate loss deltas favor Policy B; for accuracy use candidate-minus-reference. The intervals describe within-period date-block uncertainty, not season-to-season uncertainty.

## Interpretation boundary

- This is a prospective-to-date check, not a full-season independent test.
- No parameter tuning, policy search, or post-result rerun is permitted.
- Mixed or inconclusive results mean the candidate remains experimental.
- Even a positive result does not automatically promote V1.7 to production. V1.6 remains production until multiple untouched periods support a change.
- Preserve all per-match predictions and score matrices, audit files, summaries, coefficients, bootstrap output, and report.

## Frozen decision record

- Candidate: Policy B (10% annual season regression).
- References: Policy A and V1.6 independent Poisson.
- Training boundary: through 2025-26.
- Test cutoff: 2026-12-18 inclusive (amended by V1.7.5.1).
- Freeze date: 2026-12-19.
- Production model: V1.6 independent Poisson.
