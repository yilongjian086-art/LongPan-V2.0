# V1.7.5.1 - Data cutoff and new-team handling addendum

This addendum supersedes only the test cutoff and source-handling details in V1.7.5. It does not change the candidate policy, model parameters, training boundary, or scoring metrics.

## Cutoff clarification

- Original protocol date: 2026-12-19 inclusive.
- Amended evaluation cutoff: **2026-12-18 inclusive**, the latest fully completed calendar date in the frozen source snapshot retrieved on 2026-12-19.
- Fixtures scheduled for 2026-12-19 or later are not evaluated because they had not completed at the time of the snapshot.
- This is a data-availability clarification made before model scoring, not a parameter or candidate-selection change. The snapshot must not be refreshed to add later results.

## Source selection

- The OpenFootball 2026-27 JSON snapshot was rejected for evaluation because many past-dated fixtures had placeholder or missing FT scores.
- Primary results snapshots are the Open-Matchday 2026/27 results CSVs. The project registry identifies multiple providers for the league data. Only match date, home team, away team, full-time home goals, and full-time away goals are consumed; odds and other match statistics are ignored.
- EPL has 150 completed fixtures across Matchdays 1-15, exactly 10 per matchday, with full-time scores. The next matchday begins on 2026-12-19 and is excluded.
- Bundesliga has 117 completed fixtures across Matchdays 1-13, exactly 9 per matchday, plus the 2026-12-18 Matchday 14 fixture Bayern Munich 2-0 Werder Bremen. The latter is supplemented explicitly from two independent published result sources; it is not silently imputed.
- The Bundesliga 118-match aggregate after supplementation is 411 goals, 58 home wins, 25 draws, and 35 away wins. This matches the independent season page's published 411 goals and 49.2% / 21.2% / 29.7% outcome rates.
- Fixtures dated 2026-12-19 and later are excluded.

## New-team handling

- Canonical team names are resolved by explicit aliases.
- Two 2026-27 clubs have no training-season history through 2025-26: Coventry City and Elversberg.
- They are known entrants, not unresolved names. They start with neutral Elo 1500 and neutral attack/defence effects (zero team offsets). No subjective strength adjustment is allowed.
- All other test teams must map to the existing historical canonical names. Unresolved names, alias collisions, duplicate fixtures, or missing FT scores stop the run.

## Frozen boundary retained

- Training: 2015-16 through 2025-26.
- Test: completed 2026-27 matches dated 2026-08-01 through 2026-12-18.
- Policy B remains the sole candidate; Policy A and V1.6 remain comparators.
- Elo K=20, home advantage=65, initial rating=1500, scale=400, Poisson alpha=0.08.
- Same-date fixtures are all predicted before any result on that date updates Elo.
- No 2026-27 result may refit beta, attack/defence parameters, or any hyperparameter.
