# V2.1 team identity and match audit

## Team registry
The registry is an explicit, human-reviewed mapping from stable `team_id` values to canonical names and known aliases. Unknown aliases are rejected for review. No fuzzy matching or automatic ID assignment is permitted.

## Match audit
The audit checks required fields, team resolution, same-team fixtures, paired full-time score fields, non-negative integer goals, and finished-match scores. It canonicalizes team names and adds stable home/away team IDs.

Duplicate candidates are reported by date, competition, and ordered home/away team IDs. They are not silently removed: downstream policy must decide whether records are repeated source rows, corrected results, or distinct events before deduplication.

## Data governance
Keep raw source data untouched. Store registry version, source checksum, ingestion timestamp, and audit report alongside each normalized snapshot. Never infer a team ID from a name string alone.
