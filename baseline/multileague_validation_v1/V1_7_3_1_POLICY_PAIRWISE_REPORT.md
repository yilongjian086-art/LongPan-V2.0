# LongPan V1.7.3.1 - Direct comparison of season-regression policies

## Purpose
- Compare policy B (10% annual regression toward 1500) directly with policy C (the same 10% regression plus additional 10% shrinkage for teams absent in the previous season).
- This is a diagnostic of the incremental absence rule, not a new model-selection search.
- No parameters, model coefficients, or policy definitions are changed.
- Paired comparisons use identical match IDs and complete league-season blocks.

## Sign convention
- For loss metrics, delta is C minus B; positive values mean policy B has lower (better) loss.
- For top-scoreline accuracy, delta is C minus B; positive values mean policy C has higher accuracy.
- Bootstrap resamples complete validation seasons within each league (20,000 replicates). Only seven season clusters are available per league, so intervals are descriptive and low-powered.

## League-season paired deltas
    league  season  matches  wdl_log_loss_delta_c_minus_b  wdl_brier_delta_c_minus_b  score_log_loss_delta_c_minus_b  score_brier_delta_c_minus_b  top_scoreline_accuracy_delta_c_minus_b
bundesliga 2018-19      306                     -0.000115                  -0.000089                       -0.000177                    -0.000008                                0.000000
bundesliga 2019-20      306                     -0.000205                  -0.000149                       -0.000318                    -0.000020                                0.000000
bundesliga 2020-21      306                     -0.000133                  -0.000100                       -0.000234                    -0.000013                                0.000000
bundesliga 2021-22      306                     -0.000060                  -0.000049                       -0.000170                    -0.000003                                0.000000
bundesliga 2022-23      306                     -0.000064                  -0.000047                       -0.000015                    -0.000004                                0.000000
bundesliga 2023-24      306                      0.000223                   0.000130                        0.000453                     0.000026                                0.000000
bundesliga 2024-25      306                      0.000006                   0.000006                        0.000070                    -0.000003                                0.000000
       epl 2018-19      380                     -0.000015                  -0.000010                       -0.000009                    -0.000001                                0.000000
       epl 2019-20      380                     -0.000279                  -0.000179                       -0.000895                    -0.000047                                0.000000
       epl 2020-21      380                      0.000184                   0.000127                        0.000246                     0.000003                                0.000000
       epl 2021-22      380                      0.000144                   0.000096                        0.000307                     0.000027                                0.000000
       epl 2022-23      380                     -0.000111                  -0.000049                       -0.000197                    -0.000003                               -0.002632
       epl 2023-24      380                      0.000567                   0.000368                        0.000889                     0.000036                                0.000000
       epl 2024-25      380                      0.000342                   0.000228                        0.000212                     0.000017                                0.000000

## Paired season-block bootstrap
    league                 metric  delta_c_minus_b  ci95_low  ci95_high direction                              interpretation  season_clusters  bootstrap_replicates
bundesliga           wdl_log_loss        -0.000050 -0.000131   0.000053      loss      positive means policy B has lower loss                7                 20000
bundesliga              wdl_brier        -0.000042 -0.000098   0.000023      loss      positive means policy B has lower loss                7                 20000
bundesliga         score_log_loss        -0.000056 -0.000210   0.000144      loss      positive means policy B has lower loss                7                 20000
bundesliga            score_brier        -0.000004 -0.000012   0.000008      loss      positive means policy B has lower loss                7                 20000
bundesliga top_scoreline_accuracy         0.000000  0.000000   0.000000  accuracy positive means policy C has higher accuracy                7                 20000
       epl           wdl_log_loss         0.000119 -0.000073   0.000310      loss      positive means policy B has lower loss                7                 20000
       epl              wdl_brier         0.000083 -0.000038   0.000209      loss      positive means policy B has lower loss                7                 20000
       epl         score_log_loss         0.000079 -0.000312   0.000439      loss      positive means policy B has lower loss                7                 20000
       epl            score_brier         0.000005 -0.000016   0.000021      loss      positive means policy B has lower loss                7                 20000
       epl top_scoreline_accuracy        -0.000376 -0.001128   0.000000  accuracy positive means policy C has higher accuracy                7                 20000

## Interpretation boundary
- This diagnostic does not touch 2025-26 and cannot be used as final out-of-time evidence.
- The extra absence shrinkage rule is not eligible for promotion unless it demonstrates a repeatable incremental benefit over policy B.
