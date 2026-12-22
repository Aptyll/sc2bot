"""Wall planner tests: a synthetic natural, plus the real grids of 15 maps (both spawns where we have them).

The real-map grids come from tools/wall_preview.py (BULWARK_WALL_DUMP). Maps include ones the planner
was never tuned on (the 2026 AI Arena pool), which is the point: no per-map data.
"""

from pathlib import Path

import numpy as np
import pytest

from bot.wall import PYLON_POWER, _footprint, bfs, find_choke, plan_gateway

DATA = sorted((Path(__file__).parent / "data" / "walls").glob("*.npz"))


def synthetic():
    """A 60x60 map: natural room (x 5-30, y 5-35) with a 9-cell opening at x=30, y 18-26, into a corridor."""
    walk = np.zeros((60, 60), dtype=bool)
    walk[5:36, 5:31] = True          # natural room
    walk[18:27, 30:55] = True        # opening + corridor to the enemy
    walk[40:55, 5:20] = True         # main, joined by a ramp
    walk[35:41, 10:13] = True
    return walk, walk.copy()


def test_choke_is_the_opening():
    walk, _ = synthetic()
    k, line, inside = find_choke(walk, (15, 20), (12, 48), (54, 22))
    xs = {x for x, _ in line}
    ys = sorted(y for _, y in line)
    assert len(line) == 9                      # exactly the 9-cell opening
    assert min(xs) >= 28 and max(xs) <= 33
    assert ys[0] == 18 and ys[-1] == 26
    assert (15, 20) in inside


def test_synthetic_plan_keeps_a_gap_and_powers_everything():
    walk, place = synthetic()
    plan = plan_gateway(walk, place, (15.5, 20.5), (12, 48), (54, 22))
    assert plan is not None and plan.buildings and plan.pylon is not None
    assert len(plan.gap) >= 2
    for b in plan.buildings:
        assert np.hypot(b[0] - plan.pylon[0], b[1] - plan.pylon[1]) <= PYLON_POWER


def _check(plan, walk, place, natural, enemy):
    assert plan is not None
    assert plan.pylon is not None, "no pylon spot"
    taken = set()
    for b in plan.buildings:
        foot = _footprint(b, 3)
        assert all(place[y, x] for x, y in foot), f"building {b} on unplaceable ground"
        assert not taken & set(foot), "buildings overlap"
        taken |= set(foot)
        assert np.hypot(b[0] - plan.pylon[0], b[1] - plan.pylon[1]) <= PYLON_POWER, f"{b} unpowered"
    for spot in [plan.pylon] + ([plan.battery] if plan.battery else []):
        foot = _footprint(spot, 2)
        assert all(place[y, x] for x, y in foot)
        assert not taken & set(foot), "pylon/battery overlaps the wall"
        taken |= set(foot)
    # The wall must never seal the natural: the army still walks out.
    w = walk.copy()
    for x, y in taken:
        w[y, x] = False
    d = bfs(w, [(int(natural[0]), int(natural[1]))])
    ex, ey = int(enemy[0]), int(enemy[1])
    assert (d >= 0).any() and d.max() > 0
    from bot.wall import nearest_walkable
    e = nearest_walkable(w, (ex, ey))
    assert d[e[1], e[0]] >= 0, "wall seals the natural"


@pytest.mark.parametrize("path", DATA, ids=[p.stem for p in DATA])
def test_real_map(path):
    z = np.load(path)
    blocked = {tuple(int(v) for v in c) for c in z["blocked"]}
    natural, main, enemy = tuple(z["natural"]), tuple(z["main"]), tuple(z["enemy"])
    plan = plan_gateway(z["walk"], z["place"], natural, main, enemy, blocked=blocked)
    _check(plan, z["walk"], z["place"], natural, enemy)
    # The choke is a real narrowing near the natural, not the whole map.
    assert 3 <= plan.width <= 20
    nx, ny = natural
    for b in plan.buildings:
        assert 5 < np.hypot(b[0] - nx, b[1] - ny) < 20
