# Rotation V7.8 offline experiment

Run the read-only export in rotation_input.sql against a permitted Tracker snapshot,
then run python research_rotation_v78.py local.jsonl and python -m unittest test_research_rotation_v78.
Only NumPy and Python are required for replay. Keep the export private.
The report changes as additional settlements arrive.

Each input line contains one team-game g and rows v with team-scoped athlete key,
forecast time, game start, V7.6 projected minutes, observed minutes or null,
evidence time or null, and verified DNP flag. Times are UTC seconds.
Unknowns have no scoring label. DNP only means zero minutes in the
unconditional minutes diagnostic. Never write these zeros to Tracker.

Independent participation draws are exploratory. Each team has 240 minutes
including an untracked pool. A draw does not reconstruct substitutions.
Participation frequencies combine prior settlements in three projected
minute bands with a player's last five known outcomes. The initial prior
is 4/5. This estimator is unreliable while DNP evidence arrives later than
played outcomes. Compare the first DNP verification date with the forecast
window before interpreting metrics. The always-plays comparator is a
diagnostic assumption, not a probability supplied by V7.6.

Decision: keep offline. Conditional minute error increased. Do not activate
or use the estimated probabilities in public projections. A future study
needs pregame roster snapshots and comparable coverage of both outcomes.
