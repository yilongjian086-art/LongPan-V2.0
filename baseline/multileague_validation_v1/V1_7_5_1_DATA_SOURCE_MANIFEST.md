# V1.7.5.1 - 2026-27 prospective test source manifest

Retrieved: 2026-12-19
Evaluation cutoff: 2026-12-18 inclusive
Primary repository: https://github.com/oladeeayo/open-matchday
Upstream commit: 9e3b6654e343f8d41039a02fdbe2032e256a904d

## Archived source snapshots

| League | Type | Archived path | Upstream Git blob SHA | Raw SHA-256 | Rows/bytes |
|---|---|---|---|---|---:|
| EPL | results | data/epl_2026-27_results.csv | df1f16b3d1bc813030176a8b082eb34a979a9a44 | 760f8b10091ca9f4760951570942c7183d49d80a1b7972053a98884a9606ca6f | 150 rows / 15,352 bytes |
| EPL | upcoming fixtures | data/epl_2026-27_upcoming_fixtures.csv | 64dc9b47664a640327306ace19f830253669bb42 | 156e29a841bf7e5c982284c54c4d2fc3a1817804bab026e17be103419a4773b1 | 9,109 bytes |
| Bundesliga | results | data/bundesliga_2026-27_results.csv | 86c46bfcb5528b7a09ff9e631ee9d4ddf95c9156 | d216d3e7cbe5a5d7d986b877e0ae52124088c4ca51956cac9337421a84fe3a95 | 117 rows / 14,172 bytes |
| Bundesliga | upcoming fixtures | data/bundesliga_2026-27_upcoming_fixtures.csv | 580f72524052e230bbfe2a66f563365f10d68f19 | 6e0488875bd132c7e53aa2d99e2072e1ac25a8c39f58a4a9de6c7de1c4b3d548 | 10,041 bytes |
| Bundesliga | independently corroborated supplement | data/bundesliga_2026-12-18_supplement.csv | local archived snapshot | 9be2d1ab8626457daa991131dfddfc38db84e45b3986854beb926277f85d3849 | 1 row / 263 bytes |

Raw source URLs:
- https://raw.githubusercontent.com/oladeeayo/open-matchday/master/data/ENG_1_premier-league/results_2627.csv
- https://raw.githubusercontent.com/oladeeayo/open-matchday/master/data/ENG_1_premier-league/fixtures_2627.csv
- https://raw.githubusercontent.com/oladeeayo/open-matchday/master/data/GER_1_bundesliga/results_2627.csv
- https://raw.githubusercontent.com/oladeeayo/open-matchday/master/data/GER_1_bundesliga/fixtures_2627.csv

## Completed-match audit through cutoff

- EPL: 150 completed matches, Matchdays 1-15 each contain exactly 10 matches; all have valid FT scores. Twenty distinct teams are present. Last result date: 2026-12-14.
- Bundesliga: 117 primary results, Matchdays 1-13 each contain exactly 9 matches, plus one Matchday 14 fixture on 2026-12-18. The supplement is Bayern Munich 2-0 Werder Bremen. Total 118 completed matches, 18 distinct teams.
- The 2026-12-19 and later fixtures are excluded.
- The archived upcoming-fixture CSVs begin at Matchday 16; they are schedule context, not the historical played-match ledger. The completed-results CSVs and the explicit matchday counts form the primary played-match ledger.

## Independent Bundesliga supplement cross-check

The 2026-12-18 result Bayern Munich 2-0 Werder Bremen is independently listed by:
- https://footballedgelab.com/bundesliga/seasons/2026-27 (updated 2026-12-18 22:22 UTC; reports 118 completed matches and 411 goals)
- https://www.footballwebpages.co.uk/german-bundesliga/german-bundesliga/fixtures-results/archives (December 2026 archive, 18 Dec FT row)

After adding the supplement, the 118-match Bundesliga totals are 411 goals, 58 home wins, 25 draws, and 35 away wins. The corresponding percentages (49.2%, 21.2%, 29.7%) match the independent season page.

## Team normalization

Additional aliases added for this source:
- EPL: Coventry -> Coventry City; Hull -> Hull City; Man Utd -> Manchester United; Ipswich -> Ipswich Town; Nott'm Forest -> Nottingham Forest; Leeds -> Leeds United; Spurs -> Tottenham Hotspur; Brighton -> Brighton & Hove Albion; Man City -> Manchester City; Newcastle -> Newcastle United.
- Bundesliga: TSG Hoffenheim -> 1899 Hoffenheim; SV 07 Elversberg -> Elversberg.

Coventry City and Elversberg have no training history through 2025-26. They are initialized neutrally at Elo 1500 with zero attack/defence offsets; no subjective rating is supplied.
