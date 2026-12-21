"""Small two-player games in complete plans. Payoffs indexed [row, column]."""
import numpy as np


def _game(a, b):
    a, b = (np.asarray(m, dtype=float) for m in (a, b))
    if a.ndim != 2 or not a.size or a.shape != b.shape or not np.isfinite([a, b]).all():
        raise ValueError("expected two finite matrices of identical nonempty shape")
    return a, b


def _mix(p, n):
    p = np.asarray(p, dtype=float)
    if (p.shape != (n,) or not np.isfinite(p).all() or (p < 0).any()
            or abs(p.sum() - 1) > 1e-9):
        raise ValueError("invalid plan distribution")
    return p / p.sum()


def deviation(a, b, x, y):
    """Maximum unilateral gains within the supplied menus, in payoff units."""
    a, b = _game(a, b)
    x, y = _mix(x, len(a)), _mix(y, len(a.T))
    row, col = a @ y, x @ b
    return float(row.max() - x @ row), float(col.max() - col @ y)


def solve(a, b, method="support"):
    """Return first independently checked numerical candidate."""
    a, b = _game(a, b)
    if method not in ("support", "lp") or (method == "lp" and not np.array_equal(a, -b)):
        raise ValueError("use support for general sum or lp for exact zero sum")
    import nashpy

    game = nashpy.Game(a, b)
    pairs = [game.linear_program()] if method == "lp" else game.support_enumeration()
    for x, y in pairs:
        try:
            x, y = _mix(x, len(a)), _mix(y, len(a.T))
        except ValueError:
            continue
        if np.all(np.asarray(deviation(a, b, x, y)) <= 1e-8):
            return x, y
    raise ArithmeticError("no verified candidate from this backend")


def policy(plans, weights):
    """Export one seat as plain JSON data. Each plan maps info IDs to action bundles."""
    if not plans or not plans[0] or any(set(p) != set(plans[0]) for p in plans):
        raise ValueError("plans must cover the same nonempty information partition")
    for plan in plans:
        for key, action in plan.items():
            if (type(key) is not str or type(action) not in (list, tuple)
                    or not all(type(i) is str for i in action)):
                raise ValueError("expected string information and action identifiers")
    return dict(version=1, weights=_mix(weights, len(plans)).tolist(),
                plans=[{k: list(v) for k, v in plan.items()} for plan in plans])


def bind(data, rng):
    """Draw once per game using a private random.Random instance."""
    if data["version"] != 1:
        raise ValueError("unsupported policy version")
    spec = policy(data["plans"], data["weights"])
    plan, = rng.choices(spec["plans"], weights=spec["weights"])

    def act(info_id, legal_actions):
        action = tuple(plan[info_id])
        if action not in legal_actions:
            raise ValueError("illegal action at this information set")
        return action

    return act
