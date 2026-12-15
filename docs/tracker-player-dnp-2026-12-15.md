# Tracker phase 3 — verified DNP sidecar (not deployed)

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

## Owner-controlled execution (not yet authorized for production)

Preview (credentials must be configured privately as TRACKER_DATABASE_URL):
```bash
python tracker_player_dnp.py --season 2026-27 --first-date 2026-11-20 --last-date 2026-12-13
```

Only after fixture tests pass, independent review and approval of the fresh
preview, an explicit `--apply --expected-new-identities <approved-count>`
permits an insert. The strict historical window is at most 32 finished UTC
days. If the count changes, obtain a new approval.

## Deliberate limitations

This change is a standalone candidate; no production table has been created.
It does not change player backtest logic, automatic settlement, admin/premium
UI, public model selection, or cron. The legacy pending count stays unchanged
until a separately tested admin status integration. Actual corrections can
still settle normally and take precedence over a historical DNP fact.
Further work: admin-only counts (played, DNP, unresolved), controlled future
DNP evidence capture and corrections audit, after the historical dry-run.
