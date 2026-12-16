# Tracker phase 4 — bounded team score settlement (candidate only)

Production cycle #138 on 16 December completed successfully. Team settlement
used 70.534 s while iterating over 448 historical finals and settled zero rows.
A later read-only database check found just 2 started, pending games (8 model
records). This is an opportunity to avoid network round trips; those counts
are observations from different moments, not comparable performance tests.

## Scope

- No model, projection, UI, cron, schema, player DNP, or quarter changes.
- Load only eligible pending game IDs with one SELECT. Intersect with verified
  final IDs and bind score arrays in chunks of at most 256 games.
- Existing actuals, partial scores, existing settlement timestamps, late
  forecasts and unstarted forecasts cannot be overwritten.
- Reject invalid/nonintegral/tied scores and conflicting duplicate final
  scores. Repeated settlement is idempotent.
- The 448-game/2-pending fixture requires 1 SELECT + 1 UPDATE (excluding the
  existing schema/legacy initialization). It is a query-count check, not a
  claim of measured production latency.

## Evidence and gate

Five offline tests pass locally; an explicit disposable PostgreSQL 16 job
checks multi-model settlement, immutable existing records, cutoff, conflict
handling and idempotence. The draft PR runs normal regression as well.
After successful tests, obtain owner approval before any production merge.
After deployment, execute the usual Tracker job and compare measured stages
with workload caveats; do not promise a specific live speedup.
