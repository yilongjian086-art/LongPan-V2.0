# V1.8 source normalization and cross-source audit - stage 3

## Pinned source

The reviewed source is `oladeeayo/open-matchday` at immutable commit
`9e3b6654e343f8d41039a02fdbe2032e256a904d`. Its EPL and Bundesliga result
files were inspected at that exact commit. The adapter profile accepts the
reviewed columns `gw,date,home,away,ft_home,ft_away,ft_result,source`.

## Delivered

- Normalize provider result CSV bytes into a stable canonical match record.
- Verify SHA-256 before parsing and preserve provider ID, upstream feed label,
  immutable snapshot ID, source URL, source digest, league, season, and cutoff.
- Reject missing columns, malformed dates, missing/negative scores, inconsistent
  H/D/A result labels, self-fixtures, duplicate fixture identities, and empty
  eligible result sets.
- Exclude every row after the caller's explicit cutoff and report the excluded
  count; no future-dated row is silently included.
- Compare overlapping records from two sources by league/date/home/away and
  fail closed when full-time scores disagree.
- Add seven offline regression tests. No test requires network access.

## Scope and limitations

The provider adapter retrieves pinned raw files, the normalizer maps the reviewed
open-matchday results schema, and the reconciler checks overlapping match results.
This does not yet provide a scheduled live refresh, authenticated commercial API,
lineup/injury/odds feeds, or automatic team alias adjudication. Different upstream
sources may have incomplete overlap; the reconciliation report therefore records
overlap and source-only counts rather than claiming complete independent coverage.

V1.6 remains the production baseline. This stage is ingestion and audit only.
