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

## Phase 2A — bounded settlement candidate (disabled by default)
- Separate additive sidecar tables: hoopzaro_player_settlement_retry_v1 and hoopzaro_player_dnp_evidence_v1. They are initialized only by the explicitly enabled worker, not by normal app reads.
- Maximum 12 final game requests per cycle; two lanes prioritize recent fixtures and oldest overdue work. Retry after 2, 6, 24 and 72 hours; unresolved games after five attempts become REVIEW_REQUIRED. Review is not a DNP judgment.
- DNP requires matching final ESPN event ID, teams, scores, explicit didNotPlay=true, exact athlete/team identity and no conflicting played evidence. DNP rows retain NULL actuals; no false zeros or change to forecast records.
- Missing player rows are DATA_UNAVAILABLE; transport/unverified final data are RETRY_REQUIRED. The existing actual-stat settlement remains authoritative for played appearances.
- The opt-in flag HOOPZARO_PLAYER_RETRY_ENABLED is NOT enabled in the workflow. Test with an isolated database and mock ESPN, then review the migration and permissions before enabling. Existing raw pending counts remain unchanged until a status-aware admin report is added.
- Operator review: inspect sidecar states with read-only queries; only verified evidence may justify a manual requeue. No automatic deletion or rewriting of historical records.
- Run python -m unittest -v test_tracker_player_retry test_player_simulation_tracker test_tracker_v720 in a clean checkout. Full CI and DB integration must be verified before merge. Durable boxscore cache, independent workers and T24/T6/T1 are separate follow-up work.

## Phase 2B — durable final player boxscore cache candidate
- Opt-in HOOPZARO_FINAL_CACHE_ENABLED, disabled in the existing workflow. Shared by the scheduled V7.5 availability feed and V7.4/V7.6 player forecast history. Public UI and V8 unchanged.
- Separate additive JSONB table hoopzaro_final_player_cache_v1; stores normalized player fields, source and final fixture identity, not raw ESPN payload or credentials. Verify the source header via final_player_evidence and require complete team scoring and unique played IDs before persisting.
- Recheck identity, final scores, timestamps, schema version and row completeness on every read. TTL 14 days; reject future or expired cache evidence. No historical replay, no live injuries or schedules in cache. Partial source data is not persisted; existing sample/coverage checks still apply.
- A bounded per-worker LRU (128 complete games) avoids redundant Neon connections and ESPN requests inside a cycle; copies protect cached evidence from mutation by downstream models. Memory and DB hit counts are reported separately.
- Cache storage failures fall back to fresh verified ESPN evidence; log aggregate cache hit/miss/source/error/store counts. DNP retries still refresh source rather than replay old DNP evidence. No claim of complete league coverage or speedup before measurement.
- QA: python -m unittest -v test_tracker_final_cache test_tracker_player_retry test_tracker_injury_v75 test_player_simulation_tracker test_espn_matchup_latency test_tracker_v720. Test isolated PostgreSQL permissions, cache hit consistency, latency and quota; review data provider retention rights before enabling persistent cache. Do not enable either experimental flag in production without approval.

Cache validation also requires complete team minute totals (240 plus 25 per overtime, same overtime count for both teams, with up to 5 minutes rounding tolerance). The 14-day TTL controls reuse, not physical deletion; retention and quota policy remain release gates.

## Phase 3A — stage fault isolation candidate
- Opt-in HOOPZARO_ISOLATED_PIPELINE_ENABLED; the scheduled workflow remains unchanged and flag disabled. No additional job or schedule.
- Forecast team/player/quarter before historical settlements; if team forecast fails, skip dependent quarter generation, but continue independent player forecast and all settlements. A missing/stale schedule blocks new forecasts but not settlement of verified final history. Unverified final history remains a hard stop.
- Preserve successful forecast counts even if subsequent settlement fails; stage status and exception type only, partial cycle exits nonzero after heartbeat attempt. Existing heartbeat schema is unchanged.
- This is exception isolation inside one process, NOT isolation against process death, hard timeout or OOM. Separate workers with durable parent snapshot handoff, bounded deadlines and independent scheduling remain future work. No changes to model weights, forecast identities or production DB.
- Seven offline orchestration unit tests passed against locally generated files; verify exact Git blob hashes and run integration tests on the real worker and isolated DB before activation.

Added four mocked scheduled-worker wiring regressions and included the new tracker modules in the existing regression suite. These integration-wiring tests and the complete GitHub CI suite are pending execution; no new workflow or schedule was created.

## Phase 3B — Model Battle prospective protocol
- Separate opt-in HOOPZARO_MODEL_BATTLE_ENABLED, effective only with isolated pipeline enabled; both remain off. One atomic immutable batch per game/horizon/protocol with five model outputs or explicit missing reasons. Only verified final actuals may be appended later.
- T24 = (18,30] hours; T6 = (3,6] hours; T1 = (15,90] minutes. Both evidence cutoff and actual database issue time must be in the same window. No retroactive fill, no copying old forecasts. Actual lead times are retained.
- V7.2, V7.4, V7.5, V7.6 and V8 v0.2 use one decision cutoff; identical scoreboard history for V7 and distinct archived possession features for V8, only when collected before cutoff. Four-hour minimum from historical tipoff for both; early V7.5/6 use venue/rest without injury correction, not the existing full-context snapshot. Fresh injury evidence may be shared by V7.5/6 in later windows. Source coverage differs by design. Store code SHA, history digests, counts and injury context; no claims of replayable full input snapshot.
- Budget cap four games/cycle, earliest closing window first. Existing five daily runs cannot guarantee T1 or full coverage; do not activate or increase cadence until measured and approved. Deferred and missed windows reported; independent schedule denominator still needed. Complete-case paired metrics by horizon only, with explicit ties and partial cohorts excluded; selection bias/coverage must be audited.
- Seven offline protocol tests added to existing CI; not yet executed. PostgreSQL integration, real input adapter and runtime/coverage tests required. Public models and legacy archives untouched. No new schedules or production writes.

Cross-horizon evaluation can also restrict the sample to identical complete games with matching final results at T24, T6 and T1. A missed SQL insert is reported separately (duplicate/concurrent write or window closure). No inference of improvement from different game cohorts.

## Phase 4A — QA hardening (no production activation)
- Invalid identity/duplicate/score-overflow source rows fail closed instead of being returned as usable partial evidence. Valid but incomplete score/minute coverage remains eligible only for existing partial sample checks.
- Reject non-finite observed minutes in settlement (NaN must not become an actual appearance).
- Paired evaluation rejects duplicate cohorts even in matched-horizon mode and excludes fractional actual final scores. Wiring tests explicitly disable the Model Battle flag.
- Read-only schedule coverage audit on 110 observed V8 boxscores, 25 Nov–15 Dec 2026 UTC: current five cron opportunities per day cover 110/110 T24, 49/110 T6, 37/110 T1 in ideal on-time execution. Every two hours at :25 would offer 110/110 T24/T6 and 51/110 T1; hourly at :25 gives 110/110 each. These are potential windows only, ignoring runner delay, runtime, missing input, caps and provider coverage. No schedule change approved. Prioritize a stabilization-only release and a measured T6 pilot before broad Model Battle activation.

## Manual integration gate (not executed yet)
The existing BestBets MVP quality checks workflow now selects a focused, maximum 10-minute job when manually dispatched on fix/tracker-reliability-phase1-2026-12-15. It starts an ephemeral PostgreSQL 16 service with fixture-only credentials, no deployment secrets, no live collector. Tests exercise actual SQL for player settlement/DNP/retry, durable cache across worker instances, atomic battle issue/deadline and immutable settlement. Tests are skipped on ordinary local/PR discovery unless the explicit fixture flag is set. Default workflow behavior for all other refs and PRs remains unchanged. This is a manual test gate, not a new scheduled automation.
