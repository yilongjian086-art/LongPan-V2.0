# V1.8 source provider adapters - stage 2

## Delivered

- A small provider-adapter contract returns raw bytes plus source identity, URL, media type, retrieval timestamp, and SHA-256.
- `LocalFileAdapter` supports deterministic fixture tests and previously retrieved files.
- `GitHubRawCommitAdapter` supports explicit HTTPS retrieval from `raw.githubusercontent.com`, pinned to a full 40-character commit SHA. Branch names and mutable refs are rejected.
- CSV/JSON payloads are structurally validated before they are passed to the immutable V1.8 snapshot archiver.
- Provider payload bytes are hashed before and after archival; the existing append-only manifest records the provider identity, source URL, retrieval time, cutoff, and digest.
- CI includes offline fixture tests. Tests do not call external networks.

## Safety and scope

This stage supplies an adapter interface and one pinned GitHub raw-file adapter. It does **not** claim that a live provider is currently scheduled, authenticated, or running automatically. It does not yet map provider-specific columns into the canonical match schema, reconcile fixtures/results across providers, or produce model predictions.

A source must be pinned to an immutable commit. CSV required columns must be explicitly supplied by the caller; no guessed column mapping is applied. Provider-specific mappings and multi-source corroboration are the next stage.

## Example

From `baseline/multileague_validation_v1`, instantiate `GitHubRawCommitAdapter(owner, repository, full_commit_sha, path)`, then call `fetch_validate_archive(..., format="csv", required_columns=(...))`. Use the actual provider's documented schema and a commit SHA verified independently before ingestion.
