# LongPan V1.7 - Dynamic Elo-integrated scoreline model

## Protocol
- The Elo feature is computed chronologically from historical results only. Every match uses ratings immediately before its date.
- All fixtures on the same date are predicted before any result from that date updates ratings.
- Each expanding-window fold fits the Elo coefficient jointly with attack, defence, league scoring level and home advantage using training matches only.
- Elo difference is scaled by 400 rating points. The coefficient is regularized using the existing alpha=0.08; no evaluation-season tuning is performed.
- V1.6 Poisson and V1.7 predictions are compared on exactly the same OOS fixtures. W/D/L is always summed from the model's own score matrix.
- Scoreline Log Loss uses the probability assigned to the observed exact score. Scoreline Brier uses a fixed 41x41 score grid.
- Bootstrap resamples complete league-season blocks within each league (20,000 replicates).

## Overall and league metrics
     scope  matches  v16_wdl_log_loss  v17_wdl_log_loss  v16_wdl_brier  v17_wdl_brier  v16_score_log_loss  v17_score_log_loss  v16_score_brier  v17_score_brier  v16_top_scoreline_accuracy  v17_top_scoreline_accuracy  v17_mean_elo_beta
   OVERALL     5488          1.002450          0.993046       0.598122       0.591852            3.043993            3.032700         0.938795         0.938169                    0.114249                    0.116800           0.137882
bundesliga     2448          1.014812          1.014689       0.607182       0.607324            3.099199            3.100084         0.942564         0.942637                    0.113154                    0.115605          -0.048653
       epl     3040          0.992496          0.975617       0.590826       0.579394            2.999537            2.978437         0.935759         0.934571                    0.115132                    0.117763           0.288092

## Season-block paired bootstrap
   metric  delta_v16_minus_v17_log_loss  log_loss_ci95_low  log_loss_ci95_high  delta_v16_minus_v17_brier  brier_ci95_low  brier_ci95_high resampling_unit
      wdl                      0.009405           0.003547            0.017009                   0.006269        0.002284         0.011501   league-season
scoreline                      0.011293           0.003779            0.019995                   0.000626        0.000215         0.001117   league-season

Positive V1.6-minus-V1.7 delta means V1.7 has lower loss. The small number of season clusters requires cautious interpretation.

## Production decision
V1.7 remains experimental until both leagues and both W/D/L and exact-score metrics show consistent out-of-sample improvement with season-block intervals excluding zero. V1.6 remains the production baseline unless that gate is met.
