# V2.1 ingestion contracts

This directory contains strict, dependency-free source parsers and contract tests.

## Supported inputs

- OpenFootball JSON: a root object with a `matches` array, or a root array of match objects.
- Football.TXT tabular interchange: UTF-8 CSV-style text with a header containing
  `date,home_team,away_team,home_goals,away_goals`; optional `status`.

The TXT parser intentionally supports this explicit tabular contract, not every
historical Football.TXT dialect. A dialect-specific adapter must be added only
after a real source sample and its field semantics have been verified.

## Canonical output

Each row contains date, competition, season, home/away team names, full-time
goals, normalized status, source format, and source row. Scheduled fixtures retain
null goals. Finished matches without a full-time score are rejected. Half-time
and penalty shootout scores are never substituted for full-time goals.

## Important limitations

Parsing is not data acquisition, entity resolution, or historical completeness
verification. Team IDs, competition IDs, source checksums, postponement history,
extra-time/penalty shootout details, and provenance manifests remain separate
pipeline stages. Do not train or score production predictions from un-audited rows.
