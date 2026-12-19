# LongPan V1.7 - Dynamic Elo-integrated scoreline model

## Protocol
- The Elo feature is computed chronologically from historical results only. Every match uses ratings immediately before its date.
- All fixtures on the same date are predicted before any result from that date updates ratings.
- Each expanding-window fold fits the Elo coefficient jointly with attack, defence, league scoring level and home advantage using training matches only.
- Elo difference is scaled by 400 rating points. The coefficient is regularized using the existing alpha=0.08; no evaluation-season tuning is performed.
- V1.6 Poisson and V1.7 predictions are compared on exactly the same OOS fixtures. W/D/L is always summed from the model's own score matrix.
- Scoreline Log Loss uses the probability assigned to the observed exact score. Scoreline Brier uses a fixed 41x41 score grid.
- Bootstrap resamples complete league-season blocks within each league (20,000 replicates).

## Overall, league and league-season metrics
             scope  matches  v16_wdl_log_loss  v17_wdl_log_loss  v16_wdl_brier  v17_wdl_brier  v16_score_log_loss  v17_score_log_loss  v16_score_brier  v17_score_brier  v16_top_scoreline_accuracy  v17_top_scoreline_accuracy  v17_mean_elo_beta
           OVERALL     5488          1.002450          0.993046       0.598122       0.591852            3.043993            3.032700         0.938795         0.938169                    0.114249                    0.116800           0.137878
        bundesliga     2448          1.014812          1.014689       0.607182       0.607324            3.099199            3.100084         0.942564         0.942637                    0.113154                    0.115605          -0.048664
               epl     3040          0.992496          0.975617       0.590826       0.579394            2.999537            2.978437         0.935759         0.934571                    0.115132                    0.117763           0.288093
bundesliga/2017-18      306          1.041293          1.044140       0.624920       0.627462            3.013345            3.018952         0.937215         0.937679                    0.117647                    0.107843          -0.364649
bundesliga/2018-19      306          0.990334          0.994752       0.590540       0.593932            3.173630            3.180448         0.947394         0.947730                    0.111111                    0.111111          -0.225117
bundesliga/2019-20      306          1.003060          1.007831       0.600066       0.603501            3.158523            3.167177         0.947009         0.947362                    0.098039                    0.107843          -0.217703
bundesliga/2020-21      306          1.036870          1.045912       0.622855       0.629466            3.059657            3.075686         0.940306         0.941169                    0.130719                    0.127451          -0.156137
bundesliga/2021-22      306          1.000037          0.998748       0.596143       0.595110            3.052316            3.048638         0.939832         0.939793                    0.101307                    0.104575           0.097757
bundesliga/2022-23      306          1.002073          0.998980       0.598637       0.596527            3.118023            3.113851         0.942369         0.942169                    0.114379                    0.117647           0.081488
bundesliga/2023-24      306          1.011916          1.003690       0.604283       0.598944            3.088685            3.076807         0.939324         0.938667                    0.153595                    0.160131           0.150483
bundesliga/2024-25      306          1.032909          1.023461       0.620016       0.613646            3.129412            3.119115         0.947062         0.946530                    0.078431                    0.088235           0.244569
       epl/2017-18      380          0.974863          0.966337       0.579646       0.573870            2.882135            2.868877         0.927463         0.926730                    0.131579                    0.134211           0.258868
       epl/2018-19      380          0.920820          0.906020       0.540935       0.530820            2.925820            2.909562         0.933284         0.931896                    0.092105                    0.110526           0.308124
       epl/2019-20      380          0.977036          0.972829       0.581954       0.579254            2.862003            2.864631         0.928139         0.928208                    0.105263                    0.105263           0.281872
       epl/2020-21      380          1.049787          1.048605       0.626639       0.624911            3.046490            3.044241         0.936884         0.936646                    0.107895                    0.110526           0.215350
       epl/2021-22      380          0.956273          0.951442       0.566393       0.563805            2.924112            2.914167         0.930842         0.930350                    0.126316                    0.115789           0.197956
       epl/2022-23      380          1.032933          1.011543       0.618638       0.604181            3.091070            3.059892         0.939078         0.937050                    0.121053                    0.123684           0.255670
       epl/2023-24      380          0.953014          0.930561       0.562334       0.547859            3.194224            3.158158         0.948936         0.947862                    0.113158                    0.118421           0.372669
       epl/2024-25      380          1.075245          1.017597       0.650064       0.610452            3.070440            3.007971         0.941448         0.937823                    0.123684                    0.123684           0.414235

## Overall and per-league season-block paired bootstrap
     scope    metric  delta_v16_minus_v17_log_loss  log_loss_ci95_low  log_loss_ci95_high  delta_v16_minus_v17_brier  brier_ci95_low  brier_ci95_high resampling_unit  bootstrap_replicates
   OVERALL       wdl                      0.009405           0.003547            0.017009                   0.006269        0.002284         0.011501   league-season                 20000
   OVERALL scoreline                      0.011293           0.003779            0.019994                   0.000626        0.000215         0.001117   league-season                 20000
bundesliga       wdl                      0.000122          -0.003995            0.004400                  -0.000141       -0.003017         0.002859   league-season                 20000
bundesliga scoreline                     -0.000885          -0.007222            0.005367                  -0.000073       -0.000406         0.000261   league-season                 20000
       epl       wdl                      0.016880           0.007163            0.030030                   0.011431        0.004797         0.020399   league-season                 20000
       epl scoreline                      0.021099           0.008384            0.035940                   0.001189        0.000505         0.002022   league-season                 20000

Positive V1.6-minus-V1.7 delta means V1.7 has lower loss. The small number of season clusters requires cautious interpretation.

## Production decision
The pooled result is not sufficient for promotion. Each league must be reviewed independently; a gain concentrated in one league does not establish cross-league robustness.
V1.7 remains experimental until both leagues show consistent out-of-sample improvement in W/D/L and exact-score metrics with season-block intervals excluding zero. V1.6 remains the production baseline unless that gate is met.
