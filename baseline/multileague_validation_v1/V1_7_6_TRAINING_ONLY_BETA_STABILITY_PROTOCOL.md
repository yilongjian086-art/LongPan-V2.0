# LongPan V1.7.6 - Training-only Elo beta stability diagnostic protocol

Frozen: 2026-12-19.

## Purpose

V1.7.5 showed positive final training-only Elo beta estimates under both Policy A and Policy B in both leagues, while historical expanding windows previously showed sign instability in Bundesliga. V1.7.6 measures whether the 10% season-regression policy changes the coefficient path and overlap between Elo and the fitted attack/defence component.

## Data boundary

- Training data only: 2015-16 through 2025-26.
- 2026-27 match results, fixtures, predictions, and scores are not loaded.
- The 2025-26 source files and historical cleaned training dataset must pass their existing strict audits.
- Expanding windows start with 2015-16 through 2017-18 and extend one season at a time through 2025-26.

## Fixed policies and parameters

- Policy A: carry-forward, base decay 0%, absence extra decay 0%.
- Policy B: 10% offseason regression toward Elo 1500, absence extra decay 0%.
- Elo K=20, home advantage=65, initial rating=1500, Elo scale=400, Poisson alpha=0.08.
- No search over decay rates, K, home advantage, alpha, beta constraints, or calibration.

## Diagnostics

For each league, policy, and expanding window:
- Fit the Elo-integrated scoreline model on that window only.
- Record beta, beta sign, beta standard deviation path, absolute beta, and the implied log-goal-intensity effect standard deviation.
- Isolate the fitted attack/defence intensity gap by predicting with Elo difference set to zero, then calculate its correlation with the pre-match Elo difference.
- Summarize beta mean/std/range, positive and negative windows, sign switches, and A/B descriptive deltas.

## Interpretation boundary

- This is a coefficient-path and feature-overlap diagnostic, not a predictive performance test.
- The expanding windows overlap heavily; no significance claims are permitted from the fold count.
- A smaller beta variance or fewer sign switches does not prove better forecasts.
- Do not tune or change any model parameter from these results.
- V1.6 independent Poisson remains the production baseline.

## Deliverables

- diagnose_policy_beta_stability_v176.py
- test_policy_beta_stability_v176.py
- outputs/multileague_v176_training_beta_folds.csv
- outputs/multileague_v176_training_beta_summary.csv
- outputs/multileague_v176_policy_comparison.csv
- V1_7_6_TRAINING_ONLY_BETA_STABILITY_REPORT.md
