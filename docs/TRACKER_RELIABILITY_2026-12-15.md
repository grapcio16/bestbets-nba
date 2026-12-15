# Hoopzaro Tracker Reliability — Phase 1 / 2.0 roadmap

Status: isolated candidate, not deployed. Based on main 9b148caf38fa8e7459cd7d3b8427529b9bb98f9c.

## Evidence (2026-12-15)
- Repeated cancellations around the configured 10-minute timeout; specific stage was not logged.
- Against verified V8 boxscores available in the audited time window, V7.5 and V7.6 each missed 34 games. This is not a full NBA schedule denominator.
- 868 unresolved player/model rows across 113 games, each with some other settled rows. Missing player rows are not evidence of DNP.
- Existing settlement fetched all pending games and attempted updates for every valid athlete, including athletes already graded.

## Phase 1: bounded mitigation
- Increase job ceiling to 20 minutes, retain schedule and concurrency group. This may consume more Actions minutes; do not assume the account quota is unlimited.
- Unbuffered, credential-free JSON stage timing to stderr, preserving the existing final stdout summary.
- Save player and quarter forecasts before their corresponding historical settlement, preserving actual capture time and append-only keys.
- Match only unresolved (game_id, player_id, team) identities before issuing settlement SQL. No new columns, no automatic DNP assignment, no changes to model weights or public UI.
- Existing forecast records and model IDs remain immutable. No historical forecast fabrication.

## Phase 2: measure and classify
- After approval, validate with offline regression suite and isolated DB before any merge.
- Compare stage timings, timeout rate, forecast coverage and API request counts over at least seven days; inspect Actions billing/usage separately.
- Store confirmed DNP vs missing data vs retryable error as separate statuses in a versioned, additive migration. Confirm DNP only from explicit final evidence. Add retry backoff, fair queue and terminal review state.
- Persist only verified public final boxscore payloads, with provenance, schema validation and expiry; isolate live injuries/schedules and never cache credentials.
- Consider a separate settlement job with bounded batches and fair scheduling after measuring network vs DB cost. Preserve pregame cutoff on every write.
- Implement comparable append-only T24/T6/T1 snapshots in a separate schema and evaluation view. Record actual issue time, data cutoffs, model version, missing windows and source availability. Never rewrite historical snapshots.
- Proposed gates: no late writes, no altered forecast rows, no fabricated DNP, equal results for matched verified rows, no regression in existing public models, improved coverage measured against independent verified schedule. Rollback by reverting the isolated patch (no migration in phase 1).

## Validation
Run offline unit tests for tracker, player and quarter settlement; run existing CI as appropriate. Do not execute live collector from a test branch with production secrets. No production deployment until owner approval.

## Stabilization-only candidate
Branch fix/tracker-stabilization-2026-12-15 deliberately contains phase 1 only plus finite-minute validation and fixture-only QA. No retry sidecars, durable cache, isolated pipeline, Model Battle, model weight changes, or production schema changes. The existing BestBets MVP quality checks workflow selects a focused manual job on this branch, with a disposable PostgreSQL 16 service and no production credentials. Test execution and explicit owner approval remain required before merging. Existing 10-minute production timeout is not changed by creating this branch; after release, check successful run heartbeat, V7.5/V7.6 pregame coverage and stage timing. Revert the candidate if a regression is detected. Do not mix the entire research branch into the immediate stabilization release.
