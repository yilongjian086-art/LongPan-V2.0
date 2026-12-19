# LongPan V1.6 - Elo benchmark and probability calibration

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

- Poisson minus Elo Log Loss delta: +0.015983 (95% CI +0.010401 to +0.021569). The interval excludes zero and favors Elo.
- Poisson minus Elo Brier delta: +0.010900 (95% CI +0.007204 to +0.014700). The interval interval excludes zero and favors Elo.
- Poisson minus calibrated-Poisson Log Loss delta: -0.001002 (95% CI -0.002750 to +0.000711).
- Poisson minus calibrated-Poisson Brier delta: -0.000556 (95% CI -0.001636 to +0.000541).
- Walk-forward calibration assessment: the evidence is mixed or inconclusive; retain raw Poisson probabilities pending further validation.
- Elo predicts W/D/L only and does not provide a scoreline matrix. It is therefore a benchmark, not a drop-in replacement for the scoreline model.
- Under season-block bootstrap, Elo has lower W/D/L Log Loss and Brier than Poisson in both EPL and Bundesliga; both league-level 95% intervals exclude zero. Elo still has no scoreline matrix and cannot replace the Poisson scoreline model.

## Interpretation guardrails

- Negative Poisson-minus-challenger loss deltas favor Poisson; inspect the paired 95% intervals in the comparison CSV.
- A calibration improvement is not automatically a better ranking model; inspect Log Loss, Brier, and reliability bins together.
- These historical leagues and seasons do not establish future profitability or superiority to bookmaker markets.
- Elo settings are fixed in advance in this experiment; do not tune them against the evaluation seasons.

## Reproducible outputs

- `multileague_v16_predictions.csv`: aligned Poisson, Elo, frequency, and walk-forward calibrated probabilities.
- `multileague_v16_comparison.csv`: overall, league, and season-level metrics with paired bootstrap intervals.
- `multileague_v16_reliability.csv`: one-vs-rest reliability bins.
- `multileague_v16_season_block_bootstrap.csv`: paired whole-season cluster bootstrap intervals (20,000 replicates).

## Season-block bootstrap (clustered inference)

- Resampling unit: complete league-season blocks; 20,000 paired bootstrap replicates.
- Seasons are sampled with replacement within each league. All matches in a sampled season remain together, and the overall estimate is pooled by match count.
- This addresses within-season match dependence better than treating every match as independent. There are only eight OOS season clusters per league, so cluster intervals remain an estimate with limited cluster count.

| Scope | Challenger | Clusters | Matches | Poisson−challenger LL delta (95% CI) | Poisson−challenger Brier delta (95% CI) |
|---|---|---:|---:|---:|---:|
| ALL | elo | 16 | 5488 | +0.015983 [+0.004742, +0.029178] | +0.010900 [+0.003497, +0.019892] |
| ALL | frequency | 16 | 5488 | -0.066318 [-0.082414, -0.049221] | -0.048616 [-0.059696, -0.036597] |
| ALL | poisson_calibrated | 16 | 5488 | -0.001002 [-0.003313, +0.001128] | -0.000556 [-0.002040, +0.000790] |
| bundesliga | elo | 8 | 2448 | +0.010224 [+0.002414, +0.018212] | +0.006918 [+0.001722, +0.012430] |
| bundesliga | frequency | 8 | 2448 | -0.058223 [-0.068334, -0.047538] | -0.042168 [-0.049410, -0.034350] |
| bundesliga | poisson_calibrated | 8 | 2448 | +0.000112 [-0.003048, +0.002823] | +0.000065 [-0.002163, +0.001945] |
| epl | elo | 8 | 3040 | +0.020621 [+0.001822, +0.043694] | +0.014106 [+0.001383, +0.029834] |
| epl | frequency | 8 | 3040 | -0.072837 [-0.101072, -0.042505] | -0.053807 [-0.073027, -0.032712] |
| epl | poisson_calibrated | 8 | 3040 | -0.001899 [-0.005185, +0.001212] | -0.001057 [-0.003089, +0.000753] |

Negative Poisson-minus-challenger values favor Poisson; positive values favor the challenger. These are the primary season-clustered intervals for V1.6. Match-level paired intervals in the comparison CSV are retained as descriptive secondary results.
