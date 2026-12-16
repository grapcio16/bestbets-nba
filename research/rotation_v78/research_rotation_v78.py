"""Offline V7.8 rotation experiment. No production imports, writes or network."""
from collections import defaultdict
import json
import sys
import numpy as np


def probabilities(minutes, prior):
    """Shrink player-team participation toward observed minute-band rates."""
    bins = lambda m: int(m >= 20) + int(m >= 30)
    # Weak initial prior, explicitly independent of future outcomes.
    rates = [[4., 5.] for _ in range(3)]
    history = defaultdict(list)
    for player, m, played in prior:
        group = rates[bins(m)]
        group[0] += int(played)
        group[1] += 1
        history[player].append(int(played))
    out = []
    for player, m in minutes:
        wins, n = rates[bins(m)]
        recent = history[player][-5:]
        out.append((sum(recent) + 5 * wins / n) / (5 + len(recent)))
    return np.array(out)


def simulate(minutes, p, seed, draws=5000):
    """Return conditional minutes, unconditional minutes and untracked team minutes.

    Residual is an aggregate pool, never an invented athlete. Each draw
    describes regulation only. Do not treat this as a five-man lineup.
    """
    m = np.asarray(minutes, dtype=float)
    p = np.asarray(p, dtype=float)
    if (m.ndim != 1 or m.shape != p.shape or not len(m) or draws < 1
            or not np.all((m > 0) & (m <= 48)) or not np.all((p >= 0) & (p <= 1))):
        raise ValueError("Invalid rotation inputs")
    active = np.random.default_rng(seed).random((draws, len(m))) < p
    values = active * m
    values *= 240 / np.maximum(240, values.sum(axis=1, keepdims=True))
    other = np.maximum(0, 240 - values.sum(axis=1))
    counts = active.sum(axis=0)
    conditional = np.divide(values.sum(axis=0), counts, out=m.copy(), where=counts > 0)
    conditional[p == 0] = np.nan
    return conditional, values.mean(axis=0), other


def replay(groups):
    """One row per athlete. Player keys are team-specific. Timestamps are UTC seconds."""
    known = []
    seen = set()
    for group in groups:
        rows = group['v']
        if not rows or len({(r[1], r[2]) for r in rows}) != 1:
            raise ValueError("Expected one pregame snapshot per team")
        for player, f, t, m, y, s, dnp in rows:
            key = group['g'], player
            if key in seen or f >= t or (y is not None and (dnp or y <= 0)):
                raise ValueError("Duplicate, late or conflicting evidence")
            seen.add(key)
            if y is not None or dnp:
                if not s or s <= t:
                    raise ValueError("Invalid settlement time")
                known.append((t, s, player, m, y is not None))
    known.sort()
    for group in groups:
        rows = sorted(group['v'])
        stamp = rows[0][1]
        prior = [(i, m, played) for t, s, i, m, played in known if s < stamp]
        p = probabilities([(r[0], r[3]) for r in rows], prior)
        cond, expected, other = simulate([r[3] for r in rows], p, int(group['g']))
        if not np.isclose(expected.sum() + other.mean(), 240):
            raise ArithmeticError("Minute budget")
        for row, chance, projected, mean in zip(rows, p, cond, expected):
            player, f, t, m, y, s, dnp = row
            yield f, player, m, y, dnp, chance, projected, mean


def report(rows):
    played = [r for r in rows if r[3] is not None]
    verified = [r for r in rows if r[3] is not None or r[4]]
    if not played:
        raise ValueError("No graded appearances")
    for label, ix in [('V76', 2), ('V78', 6)]:
        print(label, 'played MAE', round(np.mean([abs(r[ix]-r[3]) for r in played]), 4))
    for label, fn in [('always plays', lambda r: 1.), ('V78', lambda r: r[5])]:
        print(label, 'Brier', round(np.mean([(fn(r)-int(not r[4]))**2 for r in verified]), 4))
    for label, ix in [('V76 unadjusted', 2), ('V78 expected', 7)]:
        print(label, 'verified MAE including DNP',
              round(np.mean([abs(r[ix]-(0 if r[4] else r[3])) for r in verified]), 4))
    print('played', len(played), 'verified', len(verified), 'unknown', len(rows)-len(verified))


if __name__ == '__main__':
    with open(sys.argv[1], encoding='utf8') as src:
        report(list(replay([json.loads(line) for line in src])))
