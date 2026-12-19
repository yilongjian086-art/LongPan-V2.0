# LongPan V1.7.4 - Locked 2025-26 time-out evaluation

## Frozen protocol
- Candidate: 10% annual season regression toward Elo 1500 (Policy B).
- References: carry-forward Policy A and V1.6 independent Poisson.
- Training: 2015-16 through 2024-25 only. Locked test: 2025-26 only.
- Elo K=20, Elo home advantage=65, initial rating=1500, Elo scale=400, alpha=0.08.
- Elo and Poisson coefficients are fitted only on training data. Test-season results update Elo only after all fixtures on the same date have been predicted.
- W/D/L probabilities are derived from each model's own score matrix. Per-match score matrices are preserved in the prediction CSV.
- No hyperparameter tuning or production promotion is performed by this script.

## Strict source audit
    league  season  source_rows  valid_ft_rows  issue_count issues  canonical_team_count                                                                                                                                                                                                                                                                                                                  canonical_teams strict_audit                  source_file
       epl 2025-26          380            380            0                           20    AFC Bournemouth | Arsenal | Aston Villa | Brentford | Brighton & Hove Albion | Burnley | Chelsea | Crystal Palace | Everton | Fulham | Leeds United | Liverpool | Manchester City | Manchester United | Newcastle United | Nottingham Forest | Sunderland AFC | Tottenham Hotspur | West Ham United | Wolverhampton Wanderers         PASS        epl_2025-26_full.json
bundesliga 2025-26          306            306            0                           18 1. FC Heidenheim 1846 | 1. FC Köln | 1. FC Union Berlin | 1. FSV Mainz 05 | 1899 Hoffenheim | Bayer Leverkusen | Bayern München | Borussia Dortmund | Borussia Mönchengladbach | Eintracht Frankfurt | FC Augsburg | FC St. Pauli 1910 | Hamburger SV | RB Leipzig | SC Freiburg | VfB Stuttgart | VfL Wolfsburg | Werder Bremen         PASS bundesliga_2025-26_full.json

## Locked test metrics by league
                        model     league  matches  wdl_log_loss  wdl_brier  score_log_loss  score_brier  top_scoreline_accuracy
       policy_a_carry_forward bundesliga      306      0.964514   0.570619        3.066261     0.941903                0.114379
       policy_a_carry_forward        epl      380      1.047356   0.631834        2.894707     0.931382                0.102632
policy_b_season_regression_10 bundesliga      306      0.963962   0.570072        3.065748     0.941860                0.117647
policy_b_season_regression_10        epl      380      1.039736   0.626775        2.886874     0.930738                0.107895
      v16_independent_poisson bundesliga      306      0.968513   0.573729        3.071777     0.941936                0.111111
      v16_independent_poisson        epl      380      1.065936   0.643647        2.911007     0.932723                0.121053
       policy_a_carry_forward    OVERALL      686      1.010403   0.604528        2.971231     0.936075                0.107872
policy_b_season_regression_10    OVERALL      686      1.005936   0.601482        2.966663     0.935699                0.112245
      v16_independent_poisson    OVERALL      686      1.022479   0.612459        2.982721     0.936832                0.116618

## Paired match-date block bootstrap
- Positive reference-minus-candidate loss deltas favor Policy B. For top-scoreline accuracy, positive candidate-minus-reference deltas favor Policy B.
- The bootstrap resamples match-date blocks within this single test season. It does not estimate season-to-season uncertainty.
    league                     candidate               reference                 metric  delta_favors_candidate  ci95_low  ci95_high  positive_favors_candidate  resampling_unit  date_clusters  bootstrap_replicates
bundesliga policy_b_season_regression_10  policy_a_carry_forward           wdl_log_loss                0.000551 -0.000879   0.001967                       True match_date_block            100                 20000
bundesliga policy_b_season_regression_10  policy_a_carry_forward         score_log_loss                0.000514 -0.001178   0.002274                       True match_date_block            100                 20000
bundesliga policy_b_season_regression_10  policy_a_carry_forward              wdl_brier                0.000547 -0.000475   0.001576                       True match_date_block            100                 20000
bundesliga policy_b_season_regression_10  policy_a_carry_forward            score_brier                0.000042 -0.000134   0.000208                       True match_date_block            100                 20000
bundesliga policy_b_season_regression_10  policy_a_carry_forward top_scoreline_accuracy                0.003268  0.000000   0.010381                       True match_date_block            100                 20000
bundesliga policy_b_season_regression_10 v16_independent_poisson           wdl_log_loss                0.004550 -0.003508   0.012768                       True match_date_block            100                 20000
bundesliga policy_b_season_regression_10 v16_independent_poisson         score_log_loss                0.006029 -0.003624   0.015949                       True match_date_block            100                 20000
bundesliga policy_b_season_regression_10 v16_independent_poisson              wdl_brier                0.003657 -0.002118   0.009384                       True match_date_block            100                 20000
bundesliga policy_b_season_regression_10 v16_independent_poisson            score_brier                0.000076 -0.000669   0.000826                       True match_date_block            100                 20000
bundesliga policy_b_season_regression_10 v16_independent_poisson top_scoreline_accuracy                0.006536 -0.006329   0.019869                       True match_date_block            100                 20000
       epl policy_b_season_regression_10  policy_a_carry_forward           wdl_log_loss                0.007620  0.003082   0.012318                       True match_date_block            114                 20000
       epl policy_b_season_regression_10  policy_a_carry_forward         score_log_loss                0.007833  0.002922   0.012689                       True match_date_block            114                 20000
       epl policy_b_season_regression_10  policy_a_carry_forward              wdl_brier                0.005059  0.002072   0.008048                       True match_date_block            114                 20000
       epl policy_b_season_regression_10  policy_a_carry_forward            score_brier                0.000644  0.000118   0.001166                       True match_date_block            114                 20000
       epl policy_b_season_regression_10  policy_a_carry_forward top_scoreline_accuracy                0.005263 -0.008746   0.020101                       True match_date_block            114                 20000
       epl policy_b_season_regression_10 v16_independent_poisson           wdl_log_loss                0.026200  0.007346   0.044413                       True match_date_block            114                 20000
       epl policy_b_season_regression_10 v16_independent_poisson         score_log_loss                0.024133  0.005704   0.043321                       True match_date_block            114                 20000
       epl policy_b_season_regression_10 v16_independent_poisson              wdl_brier                0.016872  0.003354   0.029842                       True match_date_block            114                 20000
       epl policy_b_season_regression_10 v16_independent_poisson            score_brier                0.001985 -0.000016   0.003941                       True match_date_block            114                 20000
       epl policy_b_season_regression_10 v16_independent_poisson top_scoreline_accuracy               -0.013158 -0.034392   0.007979                       True match_date_block            114                 20000

## Fitted training-only Elo coefficients
                       policy     league  training_matches training_first_season training_last_season  elo_beta  base_decay  absence_extra_decay  alpha
       policy_a_carry_forward bundesliga              3060               2015-16              2024-25  0.254655         0.0                  0.0   0.08
       policy_a_carry_forward        epl              3800               2015-16              2024-25  0.481225         0.0                  0.0   0.08
policy_b_season_regression_10 bundesliga              3060               2015-16              2024-25  0.278405         0.1                  0.0   0.08
policy_b_season_regression_10        epl              3800               2015-16              2024-25  0.536932         0.1                  0.0   0.08

## Production boundary
V1.6 independent Poisson remains the production baseline. A single locked season can provide temporal evidence but is not sufficient by itself to promote V1.7.
