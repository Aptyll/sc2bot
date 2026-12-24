"""Ways around raiders: probes go round them, wait out of sight where there is no way round, and don't run in circles."""

import math

import numpy as np

from bot import config
from bot.safe_way import SafeWays

HOME, SAFE, FAR = (10, 20), 1, 2
STRONG, WEAK = 400.0, 5.0         # minerals of probes killed per second


def field(width=100, height=60):
    return np.ones((height, width), dtype=bool)


def closest(way, gun):
    return min(math.dist(c, gun) for c in way.cells)


def test_without_raiders_the_shortest_way_to_the_nearest_base():
    way = SafeWays(field()).plan([], {SAFE: ((50, 20), 5.0), FAR: ((90, 20), 5.0)}, 12).way(HOME)
    assert way.goal == SAFE and way.shot == 0
    assert math.isclose(way.seconds, 40 / 3.94, rel_tol=0.05)


def test_strong_raiders_on_the_road_are_walked_around():
    gun = (30, 20, 8.0, STRONG)
    way = SafeWays(field()).plan([gun], {SAFE: ((60, 20), 5.0)}, 12).way(HOME)
    assert way.goal == SAFE and closest(way, gun[:2]) > 8 and way.shot < 50
    assert 50 / 3.94 < way.seconds < 80 / 3.94


def test_a_weak_one_is_not_worth_a_long_way_round():
    gun = (30, 20, 8.0, WEAK)
    way = SafeWays(field()).plan([gun], {SAFE: ((60, 20), 5.0)}, 12).way(HOME)
    assert way.seconds < 55 / 3.94


def corridor():
    """A room on the left, a corridor to the right with a side room, and a base at its end."""
    walk = np.zeros((60, 140), dtype=bool)
    walk[5:55, 2:50] = True          # where the probes are, with room to step back
    walk[27:33, 50:110] = True       # the only way out
    walk[5:55, 110:138] = True       # the other base
    return walk


def test_with_raiders_in_the_only_way_out_they_wait_where_it_is_quiet():
    gun = (56, 30, 8.0, STRONG)
    plan = SafeWays(corridor()).plan([gun], {SAFE: ((124, 30), 5.0)}, 12)
    way = plan.way((44, 30))
    assert way.goal is None and way.shot < 30
    end = way.cells[-1]
    assert math.dist(end, gun[:2]) >= 8 + config.HIDE_GAP - 4
    there = plan.way((end[0] - 3, end[1]))
    assert there.goal is None and len(there.cells) == 1          # and from there they don't move any more


def test_in_a_dead_end_they_stay_as_far_back_as_they_can():
    """They ran past five Marauders to a spot that was further away from them, and seven of them died."""
    walk = np.zeros((60, 140), dtype=bool)
    walk[20:40, 44:50] = True        # a pocket that ends 14 from the raiders
    walk[27:33, 50:138] = True
    way = SafeWays(walk).plan([(58, 30, 8.0, STRONG)], {}, 12).way((49, 30))
    assert way.goal is None and way.cells[-1][0] < 46


def test_they_wait_on_our_side_not_where_the_next_enemies_come_from():
    walk = np.zeros((60, 140), dtype=bool)
    walk[27:33, 2:138] = True        # home is on the left
    walk[33:58, 56:64] = True        # and raiders come out of a side room in the middle
    ways = SafeWays(walk, home=(4, 30))
    guns, at = [(60, 38, 8.0, STRONG)], (61, 30)
    assert ways.plan(guns, {}, 12).way(at).cells[-1][0] > 61                                     # a step closer
    assert ways.plan(guns, {}, 12, outermost=ways.seconds_home((60, 30))).way(at).cells[-1][0] < 60


def test_when_the_raiders_have_gone_they_go_to_work_again():
    way = SafeWays(corridor()).plan([], {SAFE: ((124, 30), 5.0)}, 12).way((44, 30))
    assert way.goal == SAFE


def test_a_packed_base_is_worth_a_longer_walk_to_an_empty_one():
    ways = SafeWays(field())
    near, far = (30, 20), (50, 20)
    assert ways.plan([], {SAFE: (near, 5.0), FAR: (far, 5.0)}, 12).way(HOME).goal == SAFE
    assert ways.plan([], {SAFE: (near, 17.0), FAR: (far, 5.0)}, 12).way(HOME).goal == FAR


def test_the_next_stop_is_ahead_and_no_more_dangerous_than_the_way():
    gun = (30, 20, 8.0, STRONG)
    plan = SafeWays(field()).plan([gun], {SAFE: ((60, 20), 5.0)}, 12)
    at, walked = (10.0, 20.0), 0.0
    for _ in range(40):              # walk it stop by stop
        way = plan.way(at)
        if len(way.cells) < 3:
            break
        stop = plan.next_stop(way)
        steps = max(1, round(math.dist(at, stop)))
        for k in range(1, steps + 1):
            assert math.dist((at[0] + (stop[0] - at[0]) * k / steps, at[1] + (stop[1] - at[1]) * k / steps), gun[:2]) > 7
        walked, at = walked + math.dist(at, stop), stop
    assert math.dist(at, (60, 20)) < 3 and walked < 75


def test_cut_off_ground():
    walk = field()
    walk[:, 40] = False
    plan = SafeWays(walk).plan([(20, 20, 8.0, STRONG)], {SAFE: ((60, 20), 5.0)}, 12)
    assert plan.way((20, 22)).goal is None       # out of there, to a quiet corner of this side
    assert plan.way((-50, -50)) is None
