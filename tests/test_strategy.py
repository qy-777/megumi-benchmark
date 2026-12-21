import json
from itertools import product
from random import Random

import numpy as np
import pytest

from megumi_benchmark.strategy import bind, deviation, policy, solve
from megumi_benchmark.strategy.commitment import dp, menu


def test_signaling():
    # Uniform binary state, common reward for correct decoding.
    plans = list(product(range(2), repeat=2))
    a = np.array([[sum(r[s[t]] == t for t in range(2)) / 2
                   for r in plans] for s in plans])
    np.testing.assert_array_equal(a, [[.5]*4, [.5, 1, 0, .5],
                                      [.5, 0, 1, .5], [.5]*4])
    honest, inverse, pool = np.eye(4)[[1, 2, 0]]
    assert deviation(a, a, honest, honest) == (0, 0)
    assert deviation(a, a, honest, inverse) == (1, 1)
    assert deviation(a, a, pool, pool) == (0, 0)
    pytest.importorskip("nashpy")
    x, y = solve(a, a)
    assert max(deviation(a, a, x, y)) <= 1e-8


def test_private_plan():
    spec = policy([{"0": ["a"], "1": ["b"]}, {"0": ["b"], "1": ["a"]}], [.5, .5])
    act = bind(json.loads(json.dumps(spec)), Random(42))
    legal = (("a",), ("b",))
    assert act("0", legal) == act("0", legal) != act("1", legal)
    with pytest.raises(KeyError):
        act("secret", legal)
    with pytest.raises(ValueError):
        act("0", (act("1", legal),))


def test_planning():
    rows = menu(.5, 1, .5, 0)
    value, actions = dp(2, 1, rows)
    assert value == pytest.approx(.8375)
    assert actions[1, 0][0] == 0
    assert actions[2, 1][0] == .5


def test_guards():
    with pytest.raises(ValueError):
        solve([[1]], [[1]], "lp")
    with pytest.raises(ValueError):
        deviation([[1]], [[1]], [float("nan")], [1])


def test_lp():
    pytest.importorskip("nashpy")
    a = np.array([[1, -1], [-1, 1]])
    np.testing.assert_allclose(solve(a, -a, "lp"), [[.5, .5]]*2)


@pytest.mark.parametrize("q,b,c", [(.5, 0, 1), (1, 1, 1), (-1, 1, .5), (.5, -1, .5)])
def test_commitment_domain(q, b, c):
    with pytest.raises(ValueError):
        menu(q, b, c, 0, weak=True)
    with pytest.raises(ValueError):
        dp(0, 1, [])
