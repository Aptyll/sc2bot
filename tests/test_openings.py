"""Openings and third base choice: a synthetic map, plus the natural of every stored map grid."""

from pathlib import Path

import numpy as np
import pytest

from bot.openings import GroundMap, rank_third_bases
from bot.wall import OPEN_ENOUGH, TARGET_GAP, _footprint, plan_gateway

DATA = sorted((Path(__file__).parent / "data" / "walls").glob("*.npz"))


def rooms():
    """Natural room with a 9-wide door east (x=30) and a 5-wide door north into a dead-end pocket room."""
    walk = np.zeros((90, 110), dtype=bool)
    walk[5:36, 5:31] = True      # natural
    walk[16:25, 30:105] = True   # door and the way to the enemy
    walk[36:40, 12:17] = True    # door to the pocket
    walk[40:62, 5:31] = True     # pocket room: only reachable through the natural
    walk[25:62, 45:75] = True    # open room on the enemy's path
    return walk


NATURAL, POCKET, OUTSIDE, ENEMY = (15.5, 20.5), (15.5, 51.5), (60.5, 45.5), (100.5, 20.5)


def test_width_is_a_real_length():
    ways = GroundMap(rooms()).openings([NATURAL], ENEMY)
    assert len(ways) == 1
    assert 8 <= ways[0].width <= 10
    assert 27 <= ways[0].center[0] <= 34


def test_pocket_base_beats_an_exposed_one():
    ranked = rank_third_bases(GroundMap(rooms()), NATURAL, NATURAL, ENEMY, [OUTSIDE, POCKET])
    assert ranked[0][1] == POCKET
    assert len(ranked[0][2]) == 1  # still just the natural's door


def test_base_without_a_path_is_not_offered():
    walk = rooms()
    walk[36:40, 12:17] = False  # e.g. a mineral wall across the pocket's door
    assert POCKET not in [r[1] for r in rank_third_bases(GroundMap(walk), NATURAL, NATURAL, ENEMY, [OUTSIDE, POCKET])]


@pytest.mark.parametrize("path", DATA, ids=[p.stem for p in DATA])
def test_gateway_narrows_every_natural(path):
    z = np.load(path)
    walk, place = z["walk"].astype(bool), z["place"].astype(bool)
    natural, main, enemy = (tuple(float(v) for v in z[k]) for k in ("natural", "main", "enemy"))
    plan = plan_gateway(walk, place, natural, main, enemy, blocked={tuple(int(v) for v in c) for c in z["blocked"]})
    before = GroundMap(walk).openings([main, natural], enemy)
    assert plan.battery is None
    if not plan.buildings:
        assert sum(o.width for o in before) <= OPEN_ENOUGH
        return
    for x, y in _footprint(plan.buildings[0], 3) + _footprint(plan.pylon, 2):
        walk[y, x] = False
    after = GroundMap(walk).openings([main, natural], enemy)
    assert len(after) <= len(before)
    assert sum(o.width for o in after) < 0.75 * sum(o.width for o in before)
    assert after[0].width >= TARGET_GAP
