# LongPan V1.5 - Elo benchmark and probability calibration

## Protocol

- Elo starts each team at 1500; promoted/unseen teams retain neutral rating until observed.
- Home advantage is fixed at 65 Elo points; K-factor is fixed at 20.
- Ratings update by date. All fixtures on the same date are predicted before any same-day results update ratings; current results affect only later dates.
- The Davidson draw parameter is fitted separately in each rolling fold using training matches only.
- Temperature scaling is fitted separately by league using earlier out-of-sample seasons only. The first OOS season uses identity temperature (1.0).
- Reliability bins are one-vs-rest, equal-width probability bins.

## Overall comparison

- OOS matches: 5488
- Poisson Log Loss / Brier: 1.002450 / 0.598122
- Elo Log Loss / Brier: 0.986467 / 0.587222
- Frequency baseline Log Loss / Brier: 1.068768 / 0.646737
- Walk-forward calibrated Poisson Log Loss / Brier: 1.003452 / 0.598678

## League comparison

| League | Matches | Poisson LL | Elo LL | Frequency LL | Calibrated Poisson LL |
|---|---:|---:|---:|---:|---:|
| bundesliga | 2448 | 1.014812 | 1.004588 | 1.073034 | 1.014699 |
| epl | 3040 | 0.992496 | 0.971876 | 1.065333 | 0.994395 |

## Statistical interpretation

- Poisson minus Elo Log Loss delta: +0.015983 (95% CI +0.010401 to +0.021569). The interval crosses zero, so the Log Loss difference is not conclusive.
- Poisson minus Elo Brier delta: +0.010900 (95% CI +0.007204 to +0.014700). The interval is above zero, favoring Elo on overall Brier.
- Poisson minus calibrated-Poisson Log Loss delta: -0.001002 (95% CI -0.002750 to +0.000711).
- Poisson minus calibrated-Poisson Brier delta: -0.000556 (95% CI -0.001636 to +0.000541).
- Walk-forward temperature calibration did not improve the aggregate scores in this experiment; keep raw Poisson probabilities.
- Elo predicts W/D/L only and does not provide a scoreline matrix. It is therefore a benchmark, not a drop-in replacement for the scoreline model.
- League-level results differ: inspect the comparison CSV before drawing a cross-league conclusion.

## Interpretation guardrails

- Negative Poisson-minus-challenger loss deltas favor Poisson; inspect the paired 95% intervals in the comparison CSV.
- A calibration improvement is not automatically a better ranking model; inspect Log Loss, Brier, and reliability bins together.
- These historical leagues and seasons do not establish future profitability or superiority to bookmaker markets.
- Elo settings are fixed in advance in this experiment; do not tune them against the evaluation seasons.

## Reproducible outputs

- `multileague_v15_predictions.csv`: aligned Poisson, Elo, frequency, and walk-forward calibrated probabilities.
- `multileague_v15_comparison.csv`: overall, league, and season-level metrics with paired bootstrap intervals.
- `multileague_v15_reliability.csv`: one-vs-rest reliability bins.
