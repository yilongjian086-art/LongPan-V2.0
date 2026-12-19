# LongPan V1.7.5 - 2026-27 prospective-to-date validation

## Frozen boundary
- Training: 2015-16 through 2025-26 only.
- Test: completed 2026-27 fixtures dated through 2026-12-18 inclusive.
- Candidate: Policy B (10% season regression); references: Policy A carry-forward and V1.6 independent Poisson.
- Elo K=20, home advantage=65, initial Elo=1500, scale=400, Poisson alpha=0.08.
- Same-date fixtures are predicted before any same-date result updates Elo.
- Model coefficients are fitted on training only. Test results update causal Elo state only.
- New entrants Coventry City and Elversberg use neutral Elo 1500 and zero attack/defence offsets.

## Training-season audit
    league  season  source_rows  valid_ft_rows  issue_count issues strict_audit training_season
       epl 2025-26          380            380            0                PASS         2025-26
bundesliga 2025-26          306            306            0                PASS         2025-26

## Prospective source audit
    league  primary_result_rows                                                                                                                               matchday_counts  upcoming_fixture_rows  upcoming_rows_on_or_before_cutoff  future_fixture_rows upcoming_min_future_date     cutoff  completed_matches_after_supplement  distinct_teams                                                                                                                                                                                                                                                                                                     canonical_teams last_match_date strict_audit  aggregate_goals  home_wins  draws  away_wins independent_aggregate_cross_check
       epl                150.0 {"1": 10, "10": 10, "11": 10, "12": 10, "13": 10, "14": 10, "15": 10, "2": 10, "3": 10, "4": 10, "5": 10, "6": 10, "7": 10, "8": 10, "9": 10}                  230.0                                0.0                230.0               2026-12-19 2026-12-18                                 NaN             NaN                                                                                                                                                                                                                                                                                                                 NaN             NaN          NaN              NaN        NaN    NaN        NaN                               NaN
bundesliga                117.0                                  {"1": 9, "10": 9, "11": 9, "12": 9, "13": 9, "2": 9, "3": 9, "4": 9, "5": 9, "6": 9, "7": 9, "8": 9, "9": 9}                  189.0                                1.0                188.0               2026-12-19 2026-12-18                                 NaN             NaN                                                                                                                                                                                                                                                                                                                 NaN             NaN          NaN              NaN        NaN    NaN        NaN                               NaN
       epl                  NaN                                                                                                                                           NaN                    NaN                                NaN                  NaN                      NaN        NaN                               150.0            20.0  AFC Bournemouth | Arsenal | Aston Villa | Brentford | Brighton & Hove Albion | Chelsea | Coventry City | Crystal Palace | Everton | Fulham | Hull City | Ipswich Town | Leeds United | Liverpool | Manchester City | Manchester United | Newcastle United | Nottingham Forest | Sunderland AFC | Tottenham Hotspur      2026-12-14         PASS              NaN        NaN    NaN        NaN                               NaN
bundesliga                  NaN                                                                                                                                           NaN                    NaN                                NaN                  NaN                      NaN        NaN                               118.0            18.0 1. FC Köln | 1. FC Union Berlin | 1. FSV Mainz 05 | 1899 Hoffenheim | Bayer Leverkusen | Bayern München | Borussia Dortmund | Borussia Mönchengladbach | Eintracht Frankfurt | Elversberg | FC Augsburg | FC Schalke 04 | Hamburger SV | RB Leipzig | SC Freiburg | SC Paderborn 07 | VfB Stuttgart | Werder Bremen      2026-12-18         PASS              NaN        NaN    NaN        NaN                               NaN
       epl                  NaN                                                                                                                                           NaN                    NaN                                NaN                  NaN                      NaN        NaN                                 NaN             NaN                                                                                                                                                                                                                                                                                                                 NaN             NaN          NaN            419.0       63.0   45.0       42.0                              PASS
bundesliga                  NaN                                                                                                                                           NaN                    NaN                                NaN                  NaN                      NaN        NaN                                 NaN             NaN                                                                                                                                                                                                                                                                                                                 NaN             NaN          NaN            411.0       58.0   25.0       35.0                              PASS

## Archived input SHA-256
                                         path   bytes                                                           sha256
                        team_name_aliases.csv    1857 7bbc4d50eef7d34d8f22f173580ee5302224b7c15fb058466583361b29a35867
                   data/epl_2025-26_full.json 1029891 cbc433be6594afec7c495a80e034578245ddda8cb0e9826743297471f188ceae
            data/bundesliga_2025-26_full.json  883573 c812168182f7b8c5442b7de204ea0715cd3aa45ce07d0c6307b41d2f1b330322
                 data/epl_2026-27_results.csv   15352 760f8b10091ca9f4760951570942c7183d49d80a1b7972053a98884a9606ca6f
       data/epl_2026-27_upcoming_fixtures.csv    9109 156e29a841bf7e5c982284c54c4d2fc3a1817804bab026e17be103419a4773b1
          data/bundesliga_2026-27_results.csv   14211 d216d3e7cbe5a5d7d986b877e0ae52124088c4ca51956cac9337421a84fe3a95
data/bundesliga_2026-27_upcoming_fixtures.csv   10104 6e0488875bd132c7e53aa2d99e2072e1ac25a8c39f58a4a9de6c7de1c4b3d548
    data/bundesliga_2026-12-18_supplement.csv     264 9be2d1ab8626457daa991131dfddfc38db84e45b3986854beb926277f85d3849
    outputs/multileague_v16_matches_clean.csv  755326 c1cacac95a5fa931ed2823ce2d29ac7295eb3abe81f4e8959ae7f9bf081f9def

## Metrics by league
                        model     league  matches  wdl_log_loss  wdl_brier  score_log_loss  score_brier  top_scoreline_accuracy
       policy_a_carry_forward bundesliga      118      0.987854   0.591881        3.369111     0.957971                0.067797
       policy_a_carry_forward        epl      150      1.077341   0.651108        3.061662     0.940478                0.146667
policy_b_season_regression_10 bundesliga      118      0.986240   0.590448        3.365886     0.957945                0.067797
policy_b_season_regression_10        epl      150      1.067930   0.645046        3.047733     0.939507                0.140000
      v16_independent_poisson bundesliga      118      0.990924   0.594148        3.374781     0.958419                0.067797
      v16_independent_poisson        epl      150      1.088892   0.659778        3.077833     0.940879                0.120000
       policy_a_carry_forward    OVERALL      268      1.037940   0.625030        3.197031     0.948180                0.111940
policy_b_season_regression_10    OVERALL      268      1.031962   0.621007        3.187815     0.947625                0.108209
      v16_independent_poisson    OVERALL      268      1.045757   0.630881        3.208579     0.948602                0.097015

## Paired match-date block bootstrap
- Positive reference-minus-candidate loss deltas favor Policy B; for top-scoreline accuracy, positive candidate-minus-reference deltas favor Policy B.
- The intervals describe within-period date-block variation, not season-to-season uncertainty.
    league                     candidate               reference                 metric  delta_favors_candidate  ci95_low  ci95_high  positive_favors_candidate  resampling_unit  date_clusters  bootstrap_replicates
bundesliga policy_b_season_regression_10  policy_a_carry_forward           wdl_log_loss                0.001613 -0.001633   0.004895                       True match_date_block             40                 20000
bundesliga policy_b_season_regression_10  policy_a_carry_forward         score_log_loss                0.003224 -0.001398   0.008147                       True match_date_block             40                 20000
bundesliga policy_b_season_regression_10  policy_a_carry_forward              wdl_brier                0.001432 -0.000920   0.003788                       True match_date_block             40                 20000
bundesliga policy_b_season_regression_10  policy_a_carry_forward            score_brier                0.000026 -0.000336   0.000381                       True match_date_block             40                 20000
bundesliga policy_b_season_regression_10  policy_a_carry_forward top_scoreline_accuracy                0.000000  0.000000   0.000000                       True match_date_block             40                 20000
bundesliga policy_b_season_regression_10 v16_independent_poisson           wdl_log_loss                0.004684 -0.006094   0.015087                       True match_date_block             40                 20000
bundesliga policy_b_season_regression_10 v16_independent_poisson         score_log_loss                0.008895 -0.004167   0.022300                       True match_date_block             40                 20000
bundesliga policy_b_season_regression_10 v16_independent_poisson              wdl_brier                0.003699 -0.003856   0.010902                       True match_date_block             40                 20000
bundesliga policy_b_season_regression_10 v16_independent_poisson            score_brier                0.000474 -0.000414   0.001400                       True match_date_block             40                 20000
bundesliga policy_b_season_regression_10 v16_independent_poisson top_scoreline_accuracy                0.000000  0.000000   0.000000                       True match_date_block             40                 20000
       epl policy_b_season_regression_10  policy_a_carry_forward           wdl_log_loss                0.009411  0.002676   0.016235                       True match_date_block             46                 20000
       epl policy_b_season_regression_10  policy_a_carry_forward         score_log_loss                0.013929  0.006481   0.021501                       True match_date_block             46                 20000
       epl policy_b_season_regression_10  policy_a_carry_forward              wdl_brier                0.006062  0.001842   0.010222                       True match_date_block             46                 20000
       epl policy_b_season_regression_10  policy_a_carry_forward            score_brier                0.000971  0.000421   0.001510                       True match_date_block             46                 20000
       epl policy_b_season_regression_10  policy_a_carry_forward top_scoreline_accuracy               -0.006667 -0.021279   0.000000                       True match_date_block             46                 20000
       epl policy_b_season_regression_10 v16_independent_poisson           wdl_log_loss                0.020963  0.000208   0.043647                       True match_date_block             46                 20000
       epl policy_b_season_regression_10 v16_independent_poisson         score_log_loss                0.030100  0.001970   0.060408                       True match_date_block             46                 20000
       epl policy_b_season_regression_10 v16_independent_poisson              wdl_brier                0.014732 -0.000151   0.030567                       True match_date_block             46                 20000
       epl policy_b_season_regression_10 v16_independent_poisson            score_brier                0.001372 -0.000644   0.003479                       True match_date_block             46                 20000
       epl policy_b_season_regression_10 v16_independent_poisson top_scoreline_accuracy                0.020000 -0.013514   0.055556                       True match_date_block             46                 20000

## Fitted training-only Elo coefficients
                       policy     league  training_matches training_first_season training_last_season  elo_beta  base_decay  absence_extra_decay  alpha unseen_test_teams  unseen_team_initial_elo  unseen_team_attack_defence_offsets
       policy_a_carry_forward bundesliga              3366               2015-16              2025-26  0.255973         0.0                  0.0   0.08        Elversberg                     1500                                   0
       policy_a_carry_forward        epl              4180               2015-16              2025-26  0.470022         0.0                  0.0   0.08     Coventry City                     1500                                   0
policy_b_season_regression_10 bundesliga              3366               2015-16              2025-26  0.281289         0.1                  0.0   0.08        Elversberg                     1500                                   0
policy_b_season_regression_10        epl              4180               2015-16              2025-26  0.535286         0.1                  0.0   0.08     Coventry City                     1500                                   0

## Production boundary
This partial-season check is not a full-season independent test. V1.6 independent Poisson remains the production baseline.
