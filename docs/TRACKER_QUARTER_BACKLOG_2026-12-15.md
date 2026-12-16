# Tracker — quarter settlement batching and player backlog evidence

Status: candidate only; based on production merge 17d13a83bbd2d582d75fb553a684a38581293559; no deployment or schema change.

## Production baseline

The first production run after stabilization (#136, 2026-12-15) succeeded. It checked 448 finals and archived 28 team, 42 player, and 124 quarter forecasts; 8 team and 96 quarter rows were settled. No late forecast rows. Quarter settlement took 231.535 seconds (compared with 65.105 seconds for team settlement and 15.01 for player settlement). The prior implementation issues four SQL UPDATEs per verified regulation final, even for games already settled, across the remote database network. The number of old pending quarter rows dropped from 140 to 44, covering 4 games.

868 old pending player/model rows correspond to 444 distinct game/player/team identities in 113 games. Every game already contains other settled player rows. No pending records had nonnumeric player IDs, partially written points, or a settled same-game athlete identity (either same or opposite team) in the existing player forecast archive. An independent team-level V8 final exists for 818 pending rows; this is not player participation evidence. Real DNP status or missing boxscore/statistics still requires player-level evidence. Never convert unresolved records to zero or assume nonparticipation.

## Isolated optimization

- Use the existing complete four-quarter history validator, excluding overtime, incomplete or future evidence.
- Query only unresolved, pregame, past quarter keys; intersect them with verified results.
- Send at most 256 keys per parameter-bound PostgreSQL multi-array UPDATE FROM unnest batch. Update all matching model rows once, preserving existing forecast values and any partial or previously settled actuals. No new indexes, tables, writes to unrelated records, engine changes, or schedule changes.
- Unit fixture covering 448 historical games with only two pending verified keys demonstrates one SELECT and one UPDATE, excluding existing database initialization; it is a query-count check, not a measured live speedup.
- Real PostgreSQL local service integration covers multiple models, idempotency, invalid regulation totals, late/future forecasts, partial and already marked actuals.

## Player evidence audit

The standalone script audits the public finals window 20 Nov–13 Dec 2026 using the existing ESPN adapter. It checks matching event ID, completed status, both team codes and exact final score before looking at athlete rows. It emits only public identity/status metadata, not internal forecast values or database credentials. It does not import a database driver, change settlement, or persist DNP state. Confirmed explicit DNP, verified played, listed-but-unverified, missing identities, unavailable or partial boxscores must remain distinct. The entire public date window (not the private backlog list) is audited with a capped four-worker pool. No production secret is passed to the workflow. Compare the public evidence with private pending keys outside GitHub; if the source cannot be retrieved or the date window is incomplete, report that rather than guessing.

## Release gate

Run existing BestBets MVP quality checks manually on branch fix/tracker-quarter-backlog-audit-2026-12-15. It selects a fixture-only PostgreSQL job followed by a public-data diagnostic job. Local offline tests: 13 passed, one real PostgreSQL integration test deferred. Review the CI logs and reconcile the public evidence with current private pending identities. Approval is required before merging the quarter optimization, even if the audit passes. Any persistent DNP/retry sidecar or data migration remains separately scoped; do not activate the experimental research branch automatically.
