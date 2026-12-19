# V1.7.4 locked 2025-26 source manifest

Retrieved: 2026-12-19
Source repository: https://github.com/openfootball/football.json
License note: OpenFootball documents football.json as CC0; retain source attribution and re-check upstream terms when refreshing.

| League | Archived path | Upstream source URL | Upstream Git blob SHA | Raw SHA-256 | Rows | Complete FT |
|---|---|---|---|---|---:|---:|
| EPL | data/epl_2025-26_full.json | https://raw.githubusercontent.com/openfootball/football.json/master/2025-26/en.1-full.json | 0f7c699cba701a9714be4e88089c4024fdcfd701 | cbc433be6594afec7c495a80e034578245ddda8cb0e9826743297471f188ceae | 380 | 380 |
| Bundesliga | data/bundesliga_2025-26_full.json | https://raw.githubusercontent.com/openfootball/football.json/master/2025-26/de.1-full.json | 607f3468c78b28bfff0d6514e8dc13f32a5a7e7e | c812168182f7b8c5442b7de204ea0715cd3aa45ce07d0c6307b41d2f1b330322 | 306 | 306 |

## Strict pre-model audit

- EPL: 380 source rows, 380 complete integer FT scores, 20 distinct teams after explicit alias normalization, no invalid dates, invalid teams, invalid scores, or duplicate date/home/away fixtures.
- Bundesliga: 306 source rows, 306 complete integer FT scores, 18 distinct teams after explicit alias normalization, no invalid dates, invalid teams, invalid scores, or duplicate date/home/away fixtures.
- All 2025-26 canonical team names are present in the 2015-16 through 2024-25 training history after alias normalization. No unseen team fallback is needed for this holdout.
- The short-form upstream JSON files were not used because they contained incomplete FT scores (EPL 353/380; Bundesliga 294/306). The full-form source snapshots were used instead.
- Only date, team1, team2, and score.ft are used for model features/evaluation. Lineups, goalscorers, bookings, referees, and other post-match fields in the full source files are ignored.

## New explicit aliases for full-source naming variants

- EPL: Bournemouth -> AFC Bournemouth; Sunderland -> Sunderland AFC.
- Bundesliga: Borussia M'gladbach -> Borussia Mönchengladbach; Heidenheim -> 1. FC Heidenheim 1846; St. Pauli -> FC St. Pauli 1910; Union Berlin -> 1. FC Union Berlin; Wolfsburg -> VfL Wolfsburg.

These mappings are source-name normalization only; they do not encode team strength or outcomes.
