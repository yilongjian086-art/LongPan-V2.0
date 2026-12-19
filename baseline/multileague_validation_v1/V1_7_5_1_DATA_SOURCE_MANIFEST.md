# V1.7.5.1 - 2026-27 prospective test source manifest

Retrieved: 2026-12-19
Evaluation cutoff: 2026-12-18 inclusive
Primary repository: https://github.com/oladeeayo/open-matchday
Upstream commit: 9e3b6654e343f8d41039a02fdbe2032e256a904d

## Archived source snapshots

| League | Type | Archived path | Upstream Git blob SHA | Upstream size |
|---|---|---|---|---:|
| EPL | results | data/epl_2026-27_results.csv | df1f16b3d1bc813030176a8b082eb34a979a9a44 | 15,352 bytes |
| EPL | upcoming fixtures | data/epl_2026-27_upcoming_fixtures.csv | 64dc9b47664a640327306ace19f830253669bb42 | 9,109 bytes |
| Bundesliga | results | data/bundesliga_2026-27_results.csv | 86c46bfcb5528b7a09ff9e631ee9d4ddf95c9156 | 14,211 bytes |
| Bundesliga | upcoming fixtures | data/bundesliga_2026-27_upcoming_fixtures.csv | 580f72524052e230bbfe2a66f563365f10d68f19 | 10,104 bytes |
| Bundesliga | independently corroborated supplement | data/bundesliga_2026-12-18_supplement.csv | local archived snapshot | 1 row |

Raw source URLs:
- https://raw.githubusercontent.com/oladeeayo/open-matchday/master/data/ENG_1_premier-league/results_2627.csv
- https://raw.githubusercontent.com/oladeeayo/open-matchday/master/data/ENG_1_premier-league/fixtures_2627.csv
- https://raw.githubusercontent.com/oladeeayo/open-matchday/master/data/GER_1_bundesliga/results_2627.csv
- https://raw.githubusercontent.com/oladeeayo/open-matchday/master/data/GER_1_bundesliga/fixtures_2627.csv

The reproducible SHA-256 values are computed from the archived bytes by the V1.7.5 runner and written to outputs/multileague_v175_source_hashes.csv. This includes the raw input snapshots, alias table, 2025-26 training snapshots, and the cleaned historical training dataset. The upstream Git blob SHAs above identify the exact upstream source objects.

## Completed-match audit through cutoff

- EPL: 150 completed matches, Matchdays 1-15 each contain exactly 10 matches; all have valid FT scores. Twenty distinct teams are present. Last result date: 2026-12-14.
- Bundesliga: 117 primary results, Matchdays 1-13 each contain exactly 9 matches, plus one Matchday 14 fixture on 2026-12-18. The supplement is Bayern Munich 2-0 Werder Bremen. Total 118 completed matches, 18 distinct teams.
- The 2026-12-19 and later fixtures are excluded.
- The EPL upcoming-fixture CSV begins at Matchday 16 (all dates after cutoff). The Bundesliga upcoming-fixture CSV begins at Matchday 14 and includes the 2026-12-18 Bayern-Werder fixture plus later 19-20 Dec fixtures; the one on-cutoff fixture is exactly the independently corroborated supplement. These CSVs are schedule context, not the historical played-match ledger. The completed-results CSVs and explicit matchday counts form the primary played-match ledger.

## Independent league-level cross-checks

- EPL: 150 completed matches through 2026-12-14, 419 goals, 63 home wins, 45 draws, and 42 away wins. These aggregates match the independent 2026/27 season summary, which also states 150 matches after Matchday 15 and Matchday 16 beginning on 2026-12-19:
  - https://www.footballtransfers.com/en/leagues-cups/national/uk/premier-league/matches
  - https://gidstats.com/football/premier-league/results/
  - https://footypulse.org/leagues/england/premier-league/results
- Bundesliga: the 2026-12-18 result Bayern Munich 2-0 Werder Bremen is independently listed by:
  - https://footballedgelab.com/bundesliga/seasons/2026-27 (updated 2026-12-18 22:22 UTC; reports 118 completed matches and 411 goals)
  - https://www.footballwebpages.co.uk/german-bundesliga/german-bundesliga/fixtures-results/archives (December 2026 archive, 18 Dec FT row)

After adding the supplement, the 118-match Bundesliga totals are 411 goals, 58 home wins, 25 draws, and 35 away wins. The corresponding percentages (49.2%, 21.2%, 29.7%) match the independent season page.

## Team normalization

Additional aliases added for this source:
- EPL: Coventry -> Coventry City; Hull -> Hull City; Man Utd -> Manchester United; Ipswich -> Ipswich Town; Nott'm Forest -> Nottingham Forest; Leeds -> Leeds United; Spurs -> Tottenham Hotspur; Brighton -> Brighton & Hove Albion; Man City -> Manchester City; Newcastle -> Newcastle United.
- Bundesliga: TSG Hoffenheim -> 1899 Hoffenheim; SV 07 Elversberg -> Elversberg.

Coventry City and Elversberg have no training history through 2025-26. They are initialized neutrally at Elo 1500 with zero attack/defence offsets; no subjective rating is supplied.
