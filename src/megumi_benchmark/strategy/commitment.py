"""R8-C commitment planner adapted from research/r8/strategy/game.py (bfcdac0)."""
from fractions import Fraction as F

def menu(q, b, c, fee, weak=False):
    q, b, c, fee = map(lambda v: F(str(v)), (q, b, c, fee))
    if not (0 <= q <= 1 and b >= 0 and 0 <= c < 1 and fee >= 0):
        raise ValueError("invalid commitment parameters")
    xs = {F(0), F(1)}
    if b > 1 - c:
        for r in (q, 1 - q):
            xs.add(r * (1 - c) / (r * (1 - c) + (1 - r) * (b + c - 1)))
    rows = []
    for x in sorted(xs):
        gain = -fee
        accept = []
        for r in (q, 1 - q):
            a, d = r * (1 - x), (1 - r) * x
            u = (a + d) * (1 - c) - d * b
            # left limit when reducing x can induce strict acceptance
            ok = u > 0 or (u == 0 and (not weak or r > 0))
            accept.append(ok)
            gain += ok * (a + 2 * d) / 10
        rows.append((float(x), 0.7 + float(gain), tuple(accept)))
    return rows + [(0.0, 0.7, None)]


def dp(h, k, rows, greedy=False):
    if type(h) is not int or h < 1 or type(k) is not int or k < 0:
        raise ValueError("invalid horizon or budget")
    v = [0.0] * (k + 1)
    actions = {}
    for t in range(1, h + 1):
        w = []
        for j in range(k + 1):

            def score(row):
                x, r, _ = row
                return r + v[j] + x * (v[j - 1] - v[j])

            a = max(
                (z for z in rows if j or not z[0]),
                key=(lambda z: z[1]) if greedy else score,
            )
            actions[t, j] = a
            w.append(score(a))
        v = w
    return v[k] / h, actions
