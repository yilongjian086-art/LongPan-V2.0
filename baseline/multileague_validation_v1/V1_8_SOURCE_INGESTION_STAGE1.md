# V1.8 source snapshot ingestion - stage 1

## Scope

This stage establishes a deterministic, local archive boundary for source files that
have already been retrieved. It does **not** connect to an external provider, scrape
fixtures, infer results, or generate model predictions.

## Contract

- Every snapshot has a unique, validated ID, league, season, inclusive ISO date cutoff,
  provider/source identity, retrieval timestamp, byte count, relative path, and SHA-256.
- Original bytes are copied into `data/source_archive/snapshots/<snapshot_id>/`.
- `snapshot_manifest.jsonl` is append-only. Existing IDs are rejected; prior rows are
  never silently edited or replaced.
- The copied bytes are re-hashed before the manifest is appended.
- Invalid dates, missing files, malformed manifests, and duplicate IDs fail closed.

## Usage

From `baseline/multileague_validation_v1`:

```bash
python source_snapshot_ingest_v18.py \
  --source data/provider_results.csv \
  --archive-root data/source_archive \
  --snapshot-id epl-2026-12-20-results-001 \
  --league epl --season 2026-27 --cutoff 2026-12-20 \
  --source-name "provider-name/results endpoint"
```

## Validation

The CI suite also exercises the V1.7.8 cross-model ledger integrity checks; regression fixtures are constructed so each negative case reaches the intended validation layer.



Run:

```bash
python -m unittest -v test_source_snapshot_ingest_v18.py
```

A provider adapter, schema-specific fixture validation, and prediction/ledger append
remain separate gated stages. V1.6 remains the production model until independent
validation authorizes a change.
