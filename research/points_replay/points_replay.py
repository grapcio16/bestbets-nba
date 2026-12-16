"""Offline sensitivity checks on archived V7.6 player projections."""
import json
import sys
import numpy as np
from datetime import datetime, timezone

CUTOFF = datetime(2026, 12, 1, tzinfo=timezone.utc).timestamp()


def candidates(points, minutes):
    """Use only the pregame snapshot. No observed participation labels."""
    p, m = map(lambda x: np.asarray(x, dtype=float), (points, minutes))
    if (p.ndim != 1 or not p.size or p.shape != m.shape or
            not np.all((0 <= p) & (p <= 80)) or not np.all((0 < m) & (m <= 50))
            or p.sum() <= 0):
        raise ValueError('Invalid snapshot')
    # Up to 15% lower weight below 25 projected minutes.
    weights = p * (1 - .15 * np.clip((25 - m)/15, 0, 1))
    shifted = weights * (p.sum()/weights.sum())
    # Sensitivity only: hypothetical extra 3 points from untracked players.
    # Actual simulated reserve is unavailable in the archive.
    return {'base': p, 'shift': shifted, 'pool3': p + 3*p/p.sum(),
            'both': shifted + 3*shifted/p.sum()}


def replay(groups):
    seen = set()
    for group in groups:
        rows = group['v']
        if not rows or len({(r[1], r[2], r[9]) for r in rows}) != 1:
            raise ValueError('Mixed game or capture')
        if group['g'] in seen or len({r[0] for r in rows}) != len(rows):
            raise ValueError('Duplicate group or athlete')
        seen.add(group['g'])
        if rows[0][1] >= rows[0][2]:
            raise ValueError('Late forecast')
        forecasts = candidates([r[7] for r in rows], [r[3] for r in rows])
        for j, (player, f, tip, m, played, verified, dnp, pts, actual, game) in enumerate(rows):
            if actual is None:
                continue
            if dnp or not played or not verified or verified <= tip or not np.isfinite(actual) or actual < 0:
                raise ValueError('Conflicting grade')
            yield (game, f, m, actual, {k: v[j] for k, v in forecasts.items()})


def summary(rows):
    if not rows:
        raise ValueError('No graded players')
    games, inv = np.unique([r[0] for r in rows], return_inverse=True)
    print(len(games), 'games', len(rows), 'grades')
    errors = {k: np.array([r[4][k]-r[3] for r in rows]) for k in rows[0][4]}
    for k, e in errors.items():
        d = abs(e) - abs(errors['base'])
        # Cluster the paired MAE change by match, including both teams.
        sums = np.bincount(inv, weights=d-d.mean())
        se = np.linalg.norm(sums)*np.sqrt(len(games)/(len(games)-1))/len(d) if len(games)>1 else np.nan
        print(k, 'MAE %.4f bias %.4f delta %.4f SE %.4f' %
              (abs(e).mean(), e.mean(), d.mean(), se))


if __name__ == '__main__':
    with open(sys.argv[1], encoding='utf8') as src:
        data = list(replay(json.loads(line) for line in src))
    for label, rows in [('all',data),('early',[r for r in data if r[1]<CUTOFF]),
                        ('later',[r for r in data if r[1]>=CUTOFF])]:
        print(label)
        summary(rows)
    for lo, hi in [(0,20),(20,30),(30,51)]:
        print(lo, hi)
        summary([r for r in data if lo <= r[2] < hi])
