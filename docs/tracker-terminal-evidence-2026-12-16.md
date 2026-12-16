# Recent terminal evidence capture (proposed)

After the existing settlement and heartbeat, capture only verified terminal
facts for still-unresolved forecasts. No DDL, no forecast UPDATE, no zero
actuals, no changes to model arithmetic or customer UI. Both sidecar tables
must have been separately authorized; absent/unreadable/unwritable schema is
reported, never created by the scheduled worker.

- Recent window: 48 hours; at most 24 distinct latest final events per cycle.
- DNP: fresh exact ESPN summary, complete team coverage and explicit
  didNotPlay, matching athlete/team/start; absence is not DNP. Existing genuine
  stats or contradictory identities override the exclusion.
- Overtime: fresh exact ESPN summary and scoreboard, equal complete per-period
  values with correct final scores; regulation and previous OT periods tied.
  A matching archived team final is rechecked at insert time. No grading of
  overtime games by regulation-only quarter models.
- Append-only conflict-safe inserts. Any subsequent actuals remain authoritative.
- Corrupt/partial/stale evidence leaves unresolved records unchanged.
- Unavailable stage cannot undo already completed settlement or heartbeat.
- No catch-up outside the 48-hour window: manual separately authorized audit
  remains available for old unresolved history.

Validation: offline fixtures and disposable PostgreSQL (no production secrets).
