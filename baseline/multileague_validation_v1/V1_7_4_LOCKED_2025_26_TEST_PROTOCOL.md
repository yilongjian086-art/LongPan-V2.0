# LongPan V1.7.4 - Locked 2025-26 time-out evaluation protocol

Protocol frozen before retrieving or evaluating 2025-26 match results.

## Why this test exists

V1.7.3 compared three season-boundary mechanisms using historical development seasons through 2024-25. Its inner rolling validation is not an untouched final test. The 2025-26 season was excluded from V1.7.3 and is reserved here as a one-time temporal holdout.

## Frozen model selection

- Candidate under test: **Policy B - season_regression_10**. At the start of each new season, every previously rated team is shrunk 10% toward Elo 1500. A team not previously present in the historical dataset starts at 1500.
- Reference 1: **Policy A - carry_forward**. Previously rated teams keep their end-of-2024-25 rating unchanged at the 2025-26 season boundary. New teams start at 1500.
- Reference 2: **V1.6 independent Poisson** fitted on the same 2015-16 through 2024-25 training data.
- Policy C (additional absence shrinkage) is excluded from the holdout because the V1.7.3 internal comparison did not show an incremental benefit over Policy B.
- No other season-transition percentages, Elo K factors, home advantage, initial ratings, scales, regularization values, or model structures may be tested against this holdout.

## Frozen training and test boundary

- Training data: 2015-16 through 2024-25 only.
- Locked test data: 2025-26 only.
- Elo-Poisson coefficients (including the Elo beta) and attack/defence parameters are fitted only on training data.
- Hyperparameters remain unchanged: Elo K=20, Elo home advantage=65, initial rating=1500, Elo scale=400, Poisson regularization alpha=0.08.
- The 2025-26 results may update Elo ratings chronologically for later 2025-26 fixtures, but only after all fixtures on the same date have been predicted. Test-season results must never refit beta, attack/defence parameters, regularization, or the season-transition policy.
- All W/D/L probabilities must be summed from the corresponding model's own score probability matrix.

## Strict data gate

Before any model evaluation, both 2025-26 raw season files must pass the existing strict parser and audit:

- EPL: exactly 380 fixtures, 380 valid full-time scores, 20 distinct teams.
- Bundesliga: exactly 306 fixtures, 306 valid full-time scores, 18 distinct teams.
- No missing or invalid dates, team names, scores, duplicate fixtures, or home/away self-fixtures.
- Team aliases are applied using the archived explicit alias table. Any new alias must be justified by a source-name equivalence, recorded, and applied identically to every model.
- Archive the exact upstream source URL, retrieval commit/hash, raw file SHA-256, row counts, and audit output.
- If either league fails the strict audit, stop. Do not score a partial season or silently drop fixtures.

## Evaluation and reporting

Report each league separately and pooled, with match counts and:

1. W/D/L Log Loss (primary)
2. Exact-score Log Loss (primary)
3. W/D/L Brier (secondary)
4. Score-matrix Brier (secondary)
5. Highest-probability exact scoreline accuracy (diagnostic)

Also report the difference between Policy B and Policy A, and between Policy B and V1.6, on identical fixtures.

For paired uncertainty, resample complete match-date blocks within each league (20,000 replicates). This describes within-season variation only; it does not estimate season-to-season uncertainty. State this limitation prominently. Use the sign convention reference loss minus Policy B loss, so positive values favor Policy B.

## Interpretation and decision rules

- The holdout is a one-time evaluation. No parameter or policy tuning is allowed after seeing 2025-26 results.
- Policy B is considered holdout-positive only if its point estimates improve both primary losses against Policy A in both leagues, and the paired intervals do not show clear harm. Compare against V1.6 to determine whether it is competitive with the current production baseline.
- If results are mixed, inconclusive, or materially worse in either league, record the outcome as inconclusive/negative; do not search new decay values on 2025-26.
- Even a positive result does not automatically promote V1.7 to production. V1.6 remains production until additional untouched future-season evidence supports a change.
- Preserve all predictions, score matrices or sufficient per-match probabilities, audit outputs, and this protocol with the report.

## Frozen decision record

- Selected candidate: Policy B (10% season regression).
- Comparator policies: Policy A and V1.6 independent Poisson.
- Excluded candidate: Policy C (extra absence shrinkage).
- Test season: 2025-26.
- Freeze date: 2026-12-19.
- Production model before and after this test: V1.6 independent Poisson, unless a separate later decision is explicitly recorded.
