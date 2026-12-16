# Player points sensitivity study

Run the read-only export in points_input.sql against an authorized snapshot.
Keep local.jsonl private. From this directory use Python with NumPy:
    python -m unittest test_points_replay
    python points_replay.py local.jsonl

Fields per team-game: team-scoped athlete key, forecast time, tipoff,
projected and observed minutes, evidence time, verified DNP flag,
projected and observed points, game key. Times are UTC seconds.
IDs are export-local. Archive settlements may change over time.

The shift variant discounts projected minutes below 25 via a bounded
weight reduction and normalizes to the original tracked point total.
Pool3 assumes a hypothetical transfer of three points per team from
the untracked pool. The archive lacks actual pool sizes. This is a
sensitivity check on rounded player forecasts, not a simulator rerun.
The combined scenario applies both changes. All forecasts enter the
allocation before grading. Missing outcomes and DNP are not graded as zero.
The sample is conditional on graded participation. It cannot measure
the accuracy of omitted players or establish that a transfer is feasible.

The December 1 UTC split is descriptive. These games were previously
examined. Standard errors group both teams by game. Dependence across
games and selection of variants limit interpretation. Keep offline.
