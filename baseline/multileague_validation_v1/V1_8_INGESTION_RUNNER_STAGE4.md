# V1.8 pinned results ingestion runner - stage 4

## Delivered

- One executable command now connects the immutable GitHub raw-file adapter, strict CSV schema normalizer, source archive, and canonical output writer.
- Source owner/repository, full commit SHA, and league-specific results paths are pinned in code; callers cannot silently switch to a mutable branch.
- Each run requires league, the source-verified `2026-27` season, inclusive cutoff, unique snapshot ID, archive root, and canonical output path. Other season labels are rejected until a separately reviewed source path and commit are pinned.
- Rows after the cutoff are excluded. Accepted rows retain the exact source URL, SHA-256, provider ID, upstream feed label, and snapshot ID.
- The raw source is archived only after semantic normalization succeeds. The canonical CSV and audit JSON are created without overwriting existing files.
- The archive manifest remains append-only and snapshot IDs remain unique.
- Offline end-to-end tests exercise the ingestion path without a network dependency.

## Example

```bash
cd baseline/multileague_validation_v1
python ingest_open_matchday_v18.py \
  --league epl --season 2026-27 --cutoff 2026-12-18 \
  --snapshot-id epl-2026-12-18-openmatchday-r1 \
  --archive-root data/source_archive \
  --canonical-output data/canonical/epl_2026-27_2026-12-18.csv
```

Repeat for `--league bundesliga` with a distinct snapshot ID and output path.

## Boundary

This is a runnable pull-based ingestion path against one pinned public source. It is not a scheduled refresh service, and it does not yet ingest lineups, injuries, player events, odds, or market movement. A source update requires an explicit new reviewed commit SHA and new snapshot ID. V1.6 remains the production baseline.

## Manual workflow

The GitHub Actions workflow `.github/workflows/v18-manual-source-ingestion.yml` exposes EPL/Bundesliga/both, the pinned `2026-27` season, and a cutoff date. GitHub requires a `workflow_dispatch` workflow to exist on the repository's default branch before it can be manually dispatched; therefore the workflow is prepared in this PR but cannot be treated as a completed live-ingestion run before it is merged to the default branch. The workflow uploads raw snapshots, canonical CSV files, and audit JSON as run artifacts and does not commit them back into the repository.
