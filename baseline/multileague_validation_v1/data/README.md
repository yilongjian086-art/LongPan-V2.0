# Cross-league raw data archive

Raw season JSON files are archived from the public OpenFootball `football.json` repository:
https://github.com/openfootball/football.json

Files:
- `epl_2015-16.json` through `epl_2020-21.json`: English Premier League (`en.1.json` upstream).
- `bundesliga_2015-16.json` through `bundesliga_2020-21.json`: German Bundesliga (`de.1.json` upstream).

Initial completeness audit performed before archiving:
- Premier League: 380 match records and 380 full-time scores in each of six seasons (2,280 total).
- Bundesliga: 306 match records and 306 full-time scores in each of six seasons (1,836 total).

These are source snapshots for reproducible experiments. They are not yet the cleaned modeling dataset. The strict pipeline must still validate dates, duplicate fixtures, score values, team-name variants, and season/competition integrity before fitting models.

OpenFootball states that its football.json data is released under CC0. Preserve this source attribution and re-check upstream terms and file changes when refreshing the archive.
