# V1.8 Source Ingestion Operations

## Scope and current limitations

- The current adapter reads one pinned public source: `oladeeayo/open-matchday` at commit `9e3b6654e343f8d41039a02fdbe2032e256a904d`.
- Supported inputs are the EPL and Bundesliga 2026-27 results CSV files only.
- This is not yet multi-provider corroboration. Injury reports, confirmed lineups, player availability, and odds feeds are not connected.
- The manual workflow is a controlled ingestion path, not a scheduled refresh service. GitHub requires a workflow file to exist on the repository default branch before `workflow_dispatch` can be triggered.

## Immutable snapshot behavior

1. A fetched provider payload is archived before canonical output publication.
2. The archive manifest is append-only. Each record includes provider identity, UTC retrieval timestamp, canonical ISO cutoff, relative path, byte count, and SHA-256.
3. Retrieval timestamps must be timezone-aware and explicitly UTC (`+00:00`); non-UTC offsets and non-canonical cutoff dates are rejected. Manifest records are appended using one `O_APPEND` write and flushed with `fsync`. A short write fails closed; archived bytes and directory entries are fsynced before the manifest append. Malformed or duplicate manifest entries, duplicate paths, symlinks, and unmanifested files are rejected by archive verification.
4. Snapshot directories are created exclusively. Reusing a snapshot ID is rejected; use a new unique ID for every retry.
5. If canonical CSV or audit JSON publication fails after archival, the raw snapshot and manifest entry are intentionally retained as evidence. Do not delete or rewrite that evidence to make a retry pass.
6. Both derived outputs are staged first and published with no-overwrite hard links. If the second publication fails, the first is rolled back. The output filesystem must support hard links; there is deliberately no unsafe overwrite fallback.

## Validation requirements

- Run the complete V1.8 ingestion, archive-integrity, provider-contract, canonical-schema, and end-to-end tests.
- Verify the generated archive against every manifest row before accepting an audit result.
- Keep raw snapshots, canonical outputs, and audit JSON as separate workflow artifacts.
- A passing unit-test workflow does not prove that a live provider fetch has occurred or that multiple independent providers agree.
- Never promote ingestion outputs into the V1.6 production baseline without a separately reviewed data-quality and model-validation process.

## Failure handling

- Treat hash mismatch, missing archive file, unsafe or mismatched manifest path, malformed manifest, unmanifested archive file, duplicate snapshot ID, conflicting source scores, malformed CSV rows, and pre-existing output paths as hard failures.
- Preserve archived raw evidence when downstream normalization or publication fails.
- Investigate a failed run from its job logs. Do not rerun by reusing a snapshot ID or overwriting an existing canonical/audit artifact.
