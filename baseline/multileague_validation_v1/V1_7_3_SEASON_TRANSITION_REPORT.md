# LongPan V1.7.3 - Pre-registered Elo season-transition experiment

## Frozen protocol
- This is an inner rolling validation over the historical development dataset (2015-16 through 2024-25). It is not a new untouched OOS test.
- 2025-26 is excluded from all policy construction, fitting, selection, and reporting in this experiment and remains reserved for a later locked time-out evaluation.
- Each validation fold trains only on seasons strictly earlier than the validation season. The first three seasons form the initial minimum training window; validation then proceeds season by season.
- Candidate season-transition policies were fixed before running the experiment: carry-forward; 10% annual regression toward 1500; 10% annual regression plus an additional 10% shrinkage for teams absent in the immediately previous season.
- No policy parameter is tuned. K=20, Elo home advantage=65, initial rating=1500, Elo scale=400, and attack/defence regularization alpha are unchanged.
- Each validation match uses its pre-match rating. Same-date fixtures are all predicted before that date's results update Elo.
- V1.6 independent Poisson is refit on each fold's training matches as a reference. W/D/L is always derived from each model's own score matrix.
- Paired uncertainty uses validation league-season blocks (20,000 replicates). Only two leagues and seven validation seasons per league are available, so intervals are descriptive and low-powered.

## Summary by policy and scope
     scope                                policy  validation_matches  validation_seasons  elo_wdl_log_loss  elo_wdl_brier  elo_score_log_loss  elo_score_brier  elo_top_scoreline_accuracy  v16_wdl_log_loss  v16_wdl_brier  v16_score_log_loss  v16_score_brier  v16_top_scoreline_accuracy  mean_elo_beta
   OVERALL                         carry_forward                4802                  14          0.991903       0.591006            3.046540         0.939105                    0.115993          1.002158       0.597876            3.058754         0.939792                    0.112661       0.160327
bundesliga                         carry_forward                2142                   7          1.010482       0.604447            3.111675         0.943346                    0.116713          1.011028       0.604649            3.111464         0.943328                    0.112512      -0.003525
       epl                         carry_forward                2660                   7          0.976942       0.580183            2.994089         0.935691                    0.115414          0.995015       0.592423            3.016308         0.936944                    0.112782       0.292270
   OVERALL                  season_regression_10                4802                  14          0.991494       0.590734            3.045660         0.939059                    0.114536          1.002158       0.597876            3.058754         0.939792                    0.112661       0.185736
bundesliga                  season_regression_10                2142                   7          1.010179       0.604189            3.111103         0.943319                    0.114846          1.011028       0.604649            3.111464         0.943328                    0.112512       0.013986
       epl                  season_regression_10                2660                   7          0.976448       0.579898            2.992962         0.935628                    0.114286          0.995015       0.592423            3.016308         0.936944                    0.112782       0.324039
   OVERALL season_regression_10_absence_extra_10                4802                  14          0.991538       0.590761            3.045679         0.939060                    0.114327          1.002158       0.597876            3.058754         0.939792                    0.112661       0.189033
bundesliga season_regression_10_absence_extra_10                2142                   7          1.010130       0.604147            3.111048         0.943315                    0.114846          1.011028       0.604649            3.111464         0.943328                    0.112512       0.017899
       epl season_regression_10_absence_extra_10                2660                   7          0.976566       0.579981            2.993041         0.935633                    0.113910          0.995015       0.592423            3.016308         0.936944                    0.112782       0.326841

## Paired league-season bootstrap
    league                                policy       comparison         metric  delta_reference_minus_candidate      ci95_low  ci95_high  positive_favors_candidate  validation_season_clusters  bootstrap_replicates
bundesliga                         carry_forward vs_carry_forward   wdl_log_loss                         0.000000  0.000000e+00   0.000000                       True                           7                 20000
bundesliga                         carry_forward   vs_v16_poisson   wdl_log_loss                         0.000546 -4.254641e-03   0.005261                       True                           7                 20000
bundesliga                         carry_forward vs_carry_forward score_log_loss                         0.000000  0.000000e+00   0.000000                       True                           7                 20000
bundesliga                         carry_forward   vs_v16_poisson score_log_loss                        -0.000211 -7.530153e-03   0.006709                       True                           7                 20000
bundesliga                         carry_forward vs_carry_forward      wdl_brier                         0.000000  0.000000e+00   0.000000                       True                           7                 20000
bundesliga                         carry_forward   vs_v16_poisson      wdl_brier                         0.000202 -3.083817e-03   0.003481                       True                           7                 20000
bundesliga                         carry_forward vs_carry_forward    score_brier                         0.000000  0.000000e+00   0.000000                       True                           7                 20000
bundesliga                         carry_forward   vs_v16_poisson    score_brier                        -0.000018 -3.843747e-04   0.000339                       True                           7                 20000
       epl                         carry_forward vs_carry_forward   wdl_log_loss                         0.000000  0.000000e+00   0.000000                       True                           7                 20000
       epl                         carry_forward   vs_v16_poisson   wdl_log_loss                         0.018073  6.878889e-03   0.033101                       True                           7                 20000
       epl                         carry_forward vs_carry_forward score_log_loss                         0.000000  0.000000e+00   0.000000                       True                           7                 20000
       epl                         carry_forward   vs_v16_poisson score_log_loss                         0.022220  7.885737e-03   0.038522                       True                           7                 20000
       epl                         carry_forward vs_carry_forward      wdl_brier                         0.000000  0.000000e+00   0.000000                       True                           7                 20000
       epl                         carry_forward   vs_v16_poisson      wdl_brier                         0.012239  4.631707e-03   0.022302                       True                           7                 20000
       epl                         carry_forward vs_carry_forward    score_brier                         0.000000  0.000000e+00   0.000000                       True                           7                 20000
       epl                         carry_forward   vs_v16_poisson    score_brier                         0.001254  4.673375e-04   0.002184                       True                           7                 20000
bundesliga                  season_regression_10 vs_carry_forward   wdl_log_loss                         0.000303  6.662535e-05   0.000544                       True                           7                 20000
bundesliga                  season_regression_10   vs_v16_poisson   wdl_log_loss                         0.000849 -3.753867e-03   0.005404                       True                           7                 20000
bundesliga                  season_regression_10 vs_carry_forward score_log_loss                         0.000572  1.572467e-04   0.001079                       True                           7                 20000
bundesliga                  season_regression_10   vs_v16_poisson score_log_loss                         0.000361 -6.565297e-03   0.006959                       True                           7                 20000
bundesliga                  season_regression_10 vs_carry_forward      wdl_brier                         0.000258  1.009155e-04   0.000427                       True                           7                 20000
bundesliga                  season_regression_10   vs_v16_poisson      wdl_brier                         0.000460 -2.718832e-03   0.003599                       True                           7                 20000
bundesliga                  season_regression_10 vs_carry_forward    score_brier                         0.000027 -2.348474e-08   0.000058                       True                           7                 20000
bundesliga                  season_regression_10   vs_v16_poisson    score_brier                         0.000010 -3.434808e-04   0.000345                       True                           7                 20000
       epl                  season_regression_10 vs_carry_forward   wdl_log_loss                         0.000495 -2.564512e-04   0.001267                       True                           7                 20000
       epl                  season_regression_10   vs_v16_poisson   wdl_log_loss                         0.018568  7.291659e-03   0.033077                       True                           7                 20000
       epl                  season_regression_10 vs_carry_forward score_log_loss                         0.001127  9.705730e-05   0.002137                       True                           7                 20000
       epl                  season_regression_10   vs_v16_poisson score_log_loss                         0.023346  9.118863e-03   0.039547                       True                           7                 20000
       epl                  season_regression_10 vs_carry_forward      wdl_brier                         0.000285 -1.701416e-04   0.000781                       True                           7                 20000
       epl                  season_regression_10   vs_v16_poisson      wdl_brier                         0.012524  4.713264e-03   0.022873                       True                           7                 20000
       epl                  season_regression_10 vs_carry_forward    score_brier                         0.000062 -2.189705e-05   0.000148                       True                           7                 20000
       epl                  season_regression_10   vs_v16_poisson    score_brier                         0.001316  5.531703e-04   0.002242                       True                           7                 20000
bundesliga season_regression_10_absence_extra_10 vs_carry_forward   wdl_log_loss                         0.000353  6.705996e-05   0.000664                       True                           7                 20000
bundesliga season_regression_10_absence_extra_10   vs_v16_poisson   wdl_log_loss                         0.000899 -3.532787e-03   0.005313                       True                           7                 20000
bundesliga season_regression_10_absence_extra_10 vs_carry_forward score_log_loss                         0.000628  5.117622e-05   0.001259                       True                           7                 20000
bundesliga season_regression_10_absence_extra_10   vs_v16_poisson score_log_loss                         0.000416 -6.492928e-03   0.006892                       True                           7                 20000
bundesliga season_regression_10_absence_extra_10 vs_carry_forward      wdl_brier                         0.000300  1.003201e-04   0.000513                       True                           7                 20000
bundesliga season_regression_10_absence_extra_10   vs_v16_poisson      wdl_brier                         0.000502 -2.629659e-03   0.003598                       True                           7                 20000
bundesliga season_regression_10_absence_extra_10 vs_carry_forward    score_brier                         0.000031 -4.937294e-06   0.000069                       True                           7                 20000
bundesliga season_regression_10_absence_extra_10   vs_v16_poisson    score_brier                         0.000013 -3.389487e-04   0.000337                       True                           7                 20000
       epl season_regression_10_absence_extra_10 vs_carry_forward   wdl_log_loss                         0.000376 -4.921551e-04   0.001269                       True                           7                 20000
       epl season_regression_10_absence_extra_10   vs_v16_poisson   wdl_log_loss                         0.018449  7.214659e-03   0.033076                       True                           7                 20000
       epl season_regression_10_absence_extra_10 vs_carry_forward score_log_loss                         0.001048 -2.552428e-04   0.002351                       True                           7                 20000
       epl season_regression_10_absence_extra_10   vs_v16_poisson score_log_loss                         0.023267  9.404222e-03   0.039487                       True                           7                 20000
       epl season_regression_10_absence_extra_10 vs_carry_forward      wdl_brier                         0.000202 -3.345393e-04   0.000770                       True                           7                 20000
       epl season_regression_10_absence_extra_10   vs_v16_poisson      wdl_brier                         0.012441  4.887890e-03   0.022391                       True                           7                 20000
       epl season_regression_10_absence_extra_10 vs_carry_forward    score_brier                         0.000058 -3.713801e-05   0.000157                       True                           7                 20000
       epl season_regression_10_absence_extra_10   vs_v16_poisson    score_brier                         0.001311  5.560337e-04   0.002246                       True                           7                 20000

## Fold-level training coefficients
                               policy     league validation_season train_first_season train_last_season  train_matches  validation_matches  elo_beta  base_decay  absence_extra_decay
                        carry_forward bundesliga           2018-19            2015-16           2017-18            918                 306 -0.225113         0.0                  0.0
                        carry_forward bundesliga           2019-20            2015-16           2018-19           1224                 306 -0.217696         0.0                  0.0
                        carry_forward bundesliga           2020-21            2015-16           2019-20           1530                 306 -0.156165         0.0                  0.0
                        carry_forward bundesliga           2021-22            2015-16           2020-21           1836                 306  0.097766         0.0                  0.0
                        carry_forward bundesliga           2022-23            2015-16           2021-22           2142                 306  0.081491         0.0                  0.0
                        carry_forward bundesliga           2023-24            2015-16           2022-23           2448                 306  0.150473         0.0                  0.0
                        carry_forward bundesliga           2024-25            2015-16           2023-24           2754                 306  0.244570         0.0                  0.0
                        carry_forward        epl           2018-19            2015-16           2017-18           1140                 380  0.308145         0.0                  0.0
                        carry_forward        epl           2019-20            2015-16           2018-19           1520                 380  0.281863         0.0                  0.0
                        carry_forward        epl           2020-21            2015-16           2019-20           1900                 380  0.215343         0.0                  0.0
                        carry_forward        epl           2021-22            2015-16           2020-21           2280                 380  0.197977         0.0                  0.0
                        carry_forward        epl           2022-23            2015-16           2021-22           2660                 380  0.255664         0.0                  0.0
                        carry_forward        epl           2023-24            2015-16           2022-23           3040                 380  0.372676         0.0                  0.0
                        carry_forward        epl           2024-25            2015-16           2023-24           3420                 380  0.414225         0.0                  0.0
                 season_regression_10 bundesliga           2018-19            2015-16           2017-18            918                 306 -0.212183         0.1                  0.0
                 season_regression_10 bundesliga           2019-20            2015-16           2018-19           1224                 306 -0.199103         0.1                  0.0
                 season_regression_10 bundesliga           2020-21            2015-16           2019-20           1530                 306 -0.151355         0.1                  0.0
                 season_regression_10 bundesliga           2021-22            2015-16           2020-21           1836                 306  0.122838         0.1                  0.0
                 season_regression_10 bundesliga           2022-23            2015-16           2021-22           2142                 306  0.100865         0.1                  0.0
                 season_regression_10 bundesliga           2023-24            2015-16           2022-23           2448                 306  0.166690         0.1                  0.0
                 season_regression_10 bundesliga           2024-25            2015-16           2023-24           2754                 306  0.270151         0.1                  0.0
                 season_regression_10        epl           2018-19            2015-16           2017-18           1140                 380  0.322087         0.1                  0.0
                 season_regression_10        epl           2019-20            2015-16           2018-19           1520                 380  0.294423         0.1                  0.0
                 season_regression_10        epl           2020-21            2015-16           2019-20           1900                 380  0.241336         0.1                  0.0
                 season_regression_10        epl           2021-22            2015-16           2020-21           2280                 380  0.233797         0.1                  0.0
                 season_regression_10        epl           2022-23            2015-16           2021-22           2660                 380  0.290413         0.1                  0.0
                 season_regression_10        epl           2023-24            2015-16           2022-23           3040                 380  0.423285         0.1                  0.0
                 season_regression_10        epl           2024-25            2015-16           2023-24           3420                 380  0.462932         0.1                  0.0
season_regression_10_absence_extra_10 bundesliga           2018-19            2015-16           2017-18            918                 306 -0.204637         0.1                  0.1
season_regression_10_absence_extra_10 bundesliga           2019-20            2015-16           2018-19           1224                 306 -0.192204         0.1                  0.1
season_regression_10_absence_extra_10 bundesliga           2020-21            2015-16           2019-20           1530                 306 -0.148260         0.1                  0.1
season_regression_10_absence_extra_10 bundesliga           2021-22            2015-16           2020-21           1836                 306  0.127662         0.1                  0.1
season_regression_10_absence_extra_10 bundesliga           2022-23            2015-16           2021-22           2142                 306  0.104968         0.1                  0.1
season_regression_10_absence_extra_10 bundesliga           2023-24            2015-16           2022-23           2448                 306  0.168385         0.1                  0.1
season_regression_10_absence_extra_10 bundesliga           2024-25            2015-16           2023-24           2754                 306  0.269382         0.1                  0.1
season_regression_10_absence_extra_10        epl           2018-19            2015-16           2017-18           1140                 380  0.322768         0.1                  0.1
season_regression_10_absence_extra_10        epl           2019-20            2015-16           2018-19           1520                 380  0.294664         0.1                  0.1
season_regression_10_absence_extra_10        epl           2020-21            2015-16           2019-20           1900                 380  0.247546         0.1                  0.1
season_regression_10_absence_extra_10        epl           2021-22            2015-16           2020-21           2280                 380  0.237611         0.1                  0.1
season_regression_10_absence_extra_10        epl           2022-23            2015-16           2021-22           2660                 380  0.292561         0.1                  0.1
season_regression_10_absence_extra_10        epl           2023-24            2015-16           2022-23           3040                 380  0.427030         0.1                  0.1
season_regression_10_absence_extra_10        epl           2024-25            2015-16           2023-24           3420                 380  0.465710         0.1                  0.1

## Decision rule
- No model is promoted on pooled results alone.
- A season-transition policy is eligible for a future locked 2025-26 evaluation only if it does not materially harm either league and shows consistent direction across W/D/L and exact-score metrics in the inner rolling validation.
- The inner validation results are used only to freeze a small candidate set and protocol. They are not presented as independent evidence of final generalization.
- V1.6 remains the production baseline until a candidate passes the separately locked time-out evaluation.
