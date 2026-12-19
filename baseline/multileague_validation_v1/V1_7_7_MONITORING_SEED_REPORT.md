# LongPan V1.7.7 - Prospective monitoring seed report

## CI validation

- GitHub Actions run: https://github.com/yilongjian086-art/LongPan-V2.0/actions/runs/50436772828
- Result: success; all existing model tests, V1.7.7 append-only ledger tests, historical validation steps, and the seed-ledger initialization completed.
- Monitoring cutoff: 2026-12-18 inclusive.

## Immutable seed

- Fixtures: 268 (EPL 150, Bundesliga 118).
- Prediction rows: 804 (one row per fixture for Policy A, Policy B, and V1.6).
- Baseline predictions: outputs/multileague_v175_prospective_predictions.csv.
- Incremental ledger: outputs/multileague_v177_incremental_predictions.csv (header only; no later fixtures have been appended).
- Snapshot manifest: outputs/multileague_v177_snapshot_manifest.csv.
- Cumulative summary: outputs/multileague_v177_cumulative_summary.csv.

## Snapshot hashes

| Item | SHA-256 |
|---|---|
| Frozen source snapshot bundle | 302e11d64ab9fd576a2f9d75e2ce2442f8d196763000a37254e951ac45b8357b |
| V1.7.5 baseline predictions | 5835d690088b7550f514811c4fe20f3dda4d908ba76e79186a4bc082332b3674 |

The seed manifest records snapshot ID `2026-12-18-baseline`, cutoff `2026-12-18`, 268 matches added, and 268 cumulative matches.

## Cumulative seed metrics

| Model | League | Matches | W/D/L Log Loss | Score Log Loss |
|---|---|---:|---:|---:|
| Policy A | EPL | 150 | 1.077338 | 3.061658 |
| Policy B | EPL | 150 | 1.067929 | 3.047731 |
| V1.6 | EPL | 150 | 1.088896 | 3.077836 |
| Policy A | Bundesliga | 118 | 0.987856 | 3.369113 |
| Policy B | Bundesliga | 118 | 0.986238 | 3.365881 |
| V1.6 | Bundesliga | 118 | 0.990925 | 3.374780 |

The pooled seed metrics are unchanged from V1.7.5. Policy B remains an experimental candidate; V1.6 independent Poisson remains the production baseline.

## Operating boundary

The ledger has been initialized and validated, but no new matchday has been added. The current implementation does not download live data or generate predictions for uncompleted fixtures. Future updates must supply a complete A/B/V1.6 prediction triplet for each newly completed fixture, generated from information available before kickoff. Existing rows and snapshots are immutable.
