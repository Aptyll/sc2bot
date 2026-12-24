"""Overlords above our bases: how many stalkers go, and where they stand to shoot."""

import math

import numpy as np

from bot.spies import cells_in_reach, team_size
from bot.split import WalkMap


def test_three_for_an_overlord_one_for_a_changeling():
    assert team_size(200.0) == 3
    assert team_size(78.0) == 2
    assert team_size(5.0) == 1
    assert team_size(400.0) == 3


def test_only_walkable_cells_in_reach_count():
    walk = np.ones((30, 30), dtype=bool)
    walk[:, 15:] = False
    cells = cells_in_reach(walk, (17.0, 10.5), 7.0)
    assert cells and all(x < 15 for x, _ in cells)
    assert all(math.dist((x + 0.5, y + 0.5), (17.0, 10.5)) <= 7.0 for x, y in cells)
    assert not cells_in_reach(walk, (28.0, 10.5), 7.0)


def test_the_way_to_the_closest_spot_is_measured_on_foot():
    # A wall from top to bottom with one hole at the far end: what is five cells away is a long walk.
    walk = np.ones((40, 40), dtype=bool)
    walk[:38, 20] = False
    ground = WalkMap(walk)
    way, closest = ground.to_any([(18, 5), (30, 5)], limit=100.0)
    assert way[5, 10] == 8 and closest(10, 5) == (18, 5)
    assert way[5, 32] == 2 and closest(32, 5) == (30, 5)
    far, _ = ground.to_any([(18, 5)], limit=100.0)
    assert far[5, 22] > 60
    near, _ = ground.to_any([(18, 5)], limit=25.0)
    assert math.isinf(near[5, 22])


def test_no_goal_no_way():
    way, _ = WalkMap(np.ones((10, 10), dtype=bool)).to_any([], limit=10.0)
    assert np.isinf(way).all()
