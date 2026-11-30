# V8.03 — pace and efficiency research candidate

27 November 2026. The previously settled nine-game sample motivated this
experiment, but is not an independent test of this model and is not used
to choose a fixed correction. No retrospective shadow forecasts.

- Fit three targets jointly: common estimated possessions, home points
  per 100 possessions, away points per 100 possessions.
- Use chronological pregame features, a 15-minute lead and a conservative
  four-hour final-result availability delay. Purge the validation boundary
  of labels unavailable at its first forecast time.
- Estimate paired residuals in all three dimensions and sample jointly.
  Reuse V8.02's explicit overtime approximation and representative joint
  score scenario; keep the mean separate.
- Report pace error, score error and signed total bias. No lineup/injury
  features yet; bounded bootstrap tails and overtime remain assumptions.
- Keep V8.01 and V8.02 archives untouched. The existing worker only adds
  V8.03 forecasts when HOOPZARO_V803_ENABLED=true. Default is OFF.
  Storage already distinguishes game_id + model_id; no schema change.
- Before enabling: pass offline CI and isolated worker/storage integration,
  review runtime, source rights and data cutoff. Do not change public UI.
- Evaluate frozen forecasts on a shared prospective game cohort, separately
  reporting mean/scenario MAE, total bias, winner accuracy, Brier score and
  interval coverage. Use a predeclared minimum of 100 shared settled games
  as an initial review checkpoint, not proof of superiority. Report sample
  size and uncertainty; preserve all outcomes, including failed forecasts.

No production deployment, database write, or live forecast is authorized
by this draft. Historical fixtures test invariants, not real-world accuracy.

## 27 November — evidence quality and persistence QA

Read-only Neon audit: 298 archived games, 59 before the official regular
season opening (20 Oct 2026, 19:00 UTC). Before/after opening: average
estimated pace 105.51/101.34; average total points 229.37/225.51.
This motivates the V8.03-only calendar gate; no forecast archive is rewritten.
Source: https://pr.nba.com/2026-27-nba-regular-season-schedule
The gate is deliberately conservative, excludes the Cup championship and
All-Star dates, and rejects unknown seasons. A calendar is not equivalent
to verified per-game season type; add provider phase metadata in a future
isolated ingestion change. No claim that this alone explains forecast bias.

The V8.02 collector writes its forecasts first; V8.03 uses the same frozen
evidence cutoff, rejects expired computations, and checks the database clock
during archive insertion. The dedicated PostgreSQL CI job uses a disposable
local service only. It verifies distinct version keys, immutable first
forecasts, expired archive rejection, and rejection of premature settlement.

V8.03 reads the recorded `collected_utc` from each archived boxscore. The
effective result availability is the later of collection and the four-hour
completion delay. This clock gates pregame features, labels fitted before
the holdout, and the final forecast input. Missing or invalid collection
times provide no evidence. Replaying old bulk imports can therefore yield
insufficient evidence even when the number of recorded games is large.

Use `v8_shadow.captured_backtest.replay_pair` for an offline comparison.
Declare one case per game with `fixture`, `captured_at`, and `asof`, then
provide the captured boxscores and an evaluation cutoff. Both engines receive
the same finished games available at each case's cutoff. The comparison scores
only paired forecasts joined to a matching final available at evaluation, with
per-case coverage reported separately. Replay output stays outside the
prospective archive. Verify capture provenance before interpreting the scores.
In this replay, V8.02 and V8.03 use the same collection-time rule for each
historical feature row and for labels in the holdout fit. The live V8.02
collector still uses its original four-hour availability estimate.

Initial isolated model QA: 41/41 tests passed on c64414d, including five
V8.03 tests (GitHub Actions run 46027343028). Subsequent changes require
fresh CI results. The opt-in flag remains OFF.
