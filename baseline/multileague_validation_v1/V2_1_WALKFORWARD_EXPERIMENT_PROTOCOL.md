# V2.1 chronological walk-forward experiment protocol

Status: protocol / implementation design only. This document does not claim a completed backtest or model improvement.

## Objective

Build a reproducible expanding-window comparison that evaluates candidate historical features only on strictly later fixtures, while preserving V1.6 as the production baseline until evidence meets the promotion gate.

## Data contract

Each fixture must have:
- stable `fixture_id`, canonical `competition_id`, `season`, ISO calendar `date`
- canonical `home_team` and `away_team`
- final 90-minute score as `ft_score: [home_goals, away_goals]` (unless a competition-specific target contract explicitly says otherwise)
- source snapshot identifiers and hashes, source URL/provider, retrieval time, and any available source-observation time
- audit status and missingness flags

Never infer missing results as 0-0. Quarantine incomplete or conflicting rows. Team aliases must resolve through the reviewed registry; reject ambiguous or unknown identities.

## Fold protocol

1. Sort fixtures by date and stable ID; validate unique IDs and chronological boundaries.
2. Use expanding training windows and later test windows. Keep boundary dates purged when kickoff order/timezone is unknown.
3. For each test fixture, reconstruct all state (Elo, form, any learned parameters) using training/prior-date results only. Never let a target, same-day or future result enter pre-match features.
4. Any parameter fitting, feature selection, or calibration must happen inside the training window or an inner chronological validation window. No tuning on outer test results.
5. Store a frozen prediction record before its target match begins. Require timezone-aware kickoff/capture timestamps when claiming prospective point-in-time validity.
6. Evaluate only after results are final and link the immutable forecast to the result/review record.

## Required candidate comparison

- V1.6 frozen production Poisson baseline
- Date-safe historical-form feature candidate
- Date-safe Elo feature candidate
- Combined form + Elo candidate, only after separate candidates pass checks

All candidate score probabilities must be emitted as one normalized scoreline matrix. Derive H/D/A probabilities by summing that same matrix; never combine a standalone Elo H/D/A vector with a separate score model.

## Metrics and reporting

Report by overall sample, league, season, and fold:
- H/D/A Log Loss and 3-class Brier
- exact-score Log Loss and score-matrix Brier
- accuracy as secondary descriptive metric
- reliability bins and classwise/top-label ECE, with fixed bins chosen before outer test
- paired differences versus V1.6 and season/date-block bootstrap intervals
- sample counts, coverage, missing-feature rate, data audit errors, and all excluded/purged rows

Use proper scoring rules as primary evidence. Do not select a model based on accuracy alone or aggregate gains that hide a league-level regression.

## Promotion gate

A candidate remains experimental unless:
- strict data and leakage audits pass for every fold
- all required fixtures have reproducible frozen forecasts and provenance
- improvements are consistent across EPL and Bundesliga, not driven by one league
- paired uncertainty intervals support gains on predeclared primary metrics
- no material degradation in exact-score quality, calibration, or data coverage
- independent locked time-out validation confirms the result
- the score matrix still defines H/D/A probabilities and existing production outputs remain reproducible

If evidence is inconclusive, keep V1.6 in production and report the candidate as inconclusive.

## Known limitations

The current OpenFootball archive provides date and final score but does not establish historical source-observation timestamps, verified kickoff timezone, historical odds, lineup/injury snapshots, tactical state, or detailed player statistics. Calendar-safe retrospective features must not be described as verified live snapshots. Do not fabricate these missing fields.

## Implementation milestones

1. Validate source archives and canonical identity before fold creation.
2. Produce fold manifests with train/test/purge counts and source hashes.
3. Generate immutable baseline and candidate score matrices for each test fixture.
4. Run strict review metrics and calibration diagnostics.
5. Generate per-league/per-season comparisons and block-bootstrap uncertainty.
6. Publish machine-readable outputs plus a report; preserve all earlier baseline outputs.
7. Only after independent review, propose a separate production-promotion decision.

## Reproducibility

Record the code commit, data source commit/hash, fold boundaries, model/config versions, feature schema, parameter values, random seed (if any), metrics definition, and excluded fixture IDs. The runner must fail closed on malformed dates, duplicate IDs, unresolved teams, invalid scores, missing prediction matrices, or probability normalization failures.
