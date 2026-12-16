# Tracker phase 3 — verified DNP sidecar and admin counts

Phase 2 diagnosed 868 historical model rows: 416 with explicit DNP, 446 absent
from the matching boxscore and 6 listed but unverified. These were an audit,
not database updates. The phase 3 validator deliberately rejects additional
contradictory/invalid DNP stats, so a fresh preview may differ.

- No DNP is converted to 0 points, rebounds, assists, minutes, or 3PM.
- The standalone dry-run uses a PostgreSQL read-only transaction and never
  initializes a schema. Only complete, verified, fresh ESPN finals count.
- Candidate IDs, team, start, season, exact final score and pregame-only
  forecasts must agree. Missing players, mismatches and partial evidence
  stay ungraded. Any actual data on any model for the same identity wins.
- An explicit authorized apply with expected new identity count creates a
  separate evidence table and inserts rows atomically. No forecast updates,
  no deletion, no scheduled execution. Any count change or missing final
  evidence blocks/rolls back writes. Repeated apply is idempotent.
- Only aggregate counts go to stdout; no private forecasts, identities or DSNs.
- The QA workflow uses a disposable PostgreSQL 16 fixture, never the secret.

## Owner-controlled future execution

Preview (credentials must be configured privately as TRACKER_DATABASE_URL):
```bash
python tracker_player_dnp.py --season 2026-27 --first-date 2026-11-20 --last-date 2026-12-13
```

Only after fixture tests pass, independent review and approval of the fresh
preview, an explicit `--apply --expected-new-identities <approved-count>`
permits an insert. The strict historical window is at most 32 finished UTC
days. If the count changes, obtain a new approval.

## Deliberate limitations

Owner approved the historical migration on 2026-12-15. It was first applied
to a temporary Neon branch, predicted count asserted in the insert, then
applied to production and the temporary branch removed. 211 distinct ESPN
DNP facts (94 games, 416 model rows) were recorded. All 5207 original
forecast rows had identical before/after fingerprints; no actuals changed.

The admin-only monitor now distinguishes evaluated rows, verified DNP,
unresolved started records and upcoming records. Legacy `pending` remains
the total ungraded count for compatibility. Missing or unreadable evidence
does not silently become zero DNP when the sidecar exists. Actual corrections
take priority for every model. No public UI, backtest, cron or scheduled
settlement logic is changed. Future DNP evidence still requires a separate
controlled reconciliation; it is not automatically captured.
