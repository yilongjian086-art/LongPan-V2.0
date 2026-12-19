# LongPan V1.5 - Elo benchmark and probability calibration

## Protocol

- Elo starts each team at 1500; promoted/unseen teams retain neutral rating until observed.
- Home advantage is fixed at 65 Elo points; K-factor is fixed at 20.
- Ratings update chronologically after each result. Evaluation predictions are generated before the current match and then ratings update for later fixtures.
- The Davidson draw parameter is fitted separately in each rolling fold using training matches only.
- Temperature scaling is fitted separately by league using earlier out-of-sample seasons only. The first OOS season uses identity temperature (1.0).
- Reliability bins are one-vs-rest, equal-width probability bins.

## Overall comparison

- OOS matches: 2744
- Poisson Log Loss / Brier: 0.997248 / 0.594472
- Elo Log Loss / Brier: 0.990123 / 0.589305
- Frequency baseline Log Loss / Brier: 1.070523 / 0.647987
- Walk-forward calibrated Poisson Log Loss / Brier: 0.999594 / 0.595829

## League comparison

| League | Matches | Poisson LL | Elo LL | Frequency LL | Calibrated Poisson LL |
|---|---:|---:|---:|---:|---:|
| bundesliga | 1224 | 1.017890 | 1.007295 | 1.075185 | 1.019002 |
| epl | 1520 | 0.980626 | 0.976295 | 1.066769 | 0.983966 |

## Statistical interpretation

- Poisson minus Elo Log Loss delta: +0.007125 (95% CI -0.000165 to +0.014474). The interval crosses zero, so the Log Loss difference is not conclusive.
- Poisson minus Elo Brier delta: +0.005167 (95% CI +0.000209 to +0.010091). The interval is above zero, favoring Elo on overall Brier.
- Poisson minus calibrated-Poisson Log Loss delta: -0.002346 (95% CI -0.005312 to +0.000603).
- Poisson minus calibrated-Poisson Brier delta: -0.001358 (95% CI -0.003214 to +0.000540).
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
