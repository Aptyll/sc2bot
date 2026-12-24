"""Disruptors (bot/nova.py)."""

import math
from types import SimpleNamespace as NS

import numpy as np
import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.units import Units

from bot import config
from bot.nova import Nova, best_spot, gains, worth

COST = {U.STALKER: (125, 50), U.IMMORTAL: (275, 100), U.ZEALOT: (100, 0), U.DISRUPTOR: (150, 150)}
HP = {U.STALKER: (80, 80), U.IMMORTAL: (200, 100), U.ZEALOT: (100, 50), U.DISRUPTOR: (100, 100), U.DISRUPTORPHASED: (1, 1)}


def rows(*places, value=175.0, radius=0.625):
    return np.array([(x, y, radius, value) for x, y in places], float).reshape(-1, 4)


class FakeUnit:
    def __init__(self, tag, kind, x, y, remain=0):
        self.tag, self.type_id, self.position, self.buff_duration_remain = tag, kind, Point2((x, y)), remain
        self.health, self.shield = HP[kind]
        self.health_max, self.shield_max = HP[kind]
        self.radius, self.is_flying, self.is_snapshot, self.is_hallucination, self.is_ready = 0.625, False, False, False, True
        self.moves, self.shots = [], []

    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))

    def move(self, spot):
        self.moves.append(spot)

    def __call__(self, ability, spot):
        self.shots.append(spot)


class Group(list):
    """Just enough of python-sc2's Units."""
    @property
    def ready(self):
        return self

    @property
    def center(self):
        return Point2.center([u.position for u in self])

    def closest_to(self, other):
        return min(self, key=lambda u: u.distance_to(other))

    def exclude_type(self, types):
        return Group(u for u in self if u.type_id not in types)

    def __call__(self, kind):
        return Group(u for u in self if u.type_id is kind)


def game(ours, enemies, time=500.0, walkable=lambda p: True):
    bot = NS(units=Group(ours), enemy_units=Group(enemies), time=time, time_formatted="", in_pathing_grid=walkable,
             calculate_unit_value=lambda t: NS(minerals=COST[t][0], vespene=COST[t][1]),
             army=NS(rally_point=lambda: Point2((0, 0))))
    return Nova(bot)


def clump(x, y, tag=100, n=5):
    return [FakeUnit(tag + i, U.STALKER, x + math.cos(i * 6.283 / n), y + math.sin(i * 6.283 / n)) for i in range(n)]


def test_a_unit_that_dies_counts_in_full_and_one_that_lives_for_less():
    assert worth(80, 80, 160, 175) == 175
    assert 0 < worth(200, 100, 300, 375) < 375 * 200 / 300
    assert worth(200, 0, 300, 375) < worth(200, 100, 300, 375)      # the extra damage is only against shields


def test_only_whoever_stands_in_the_blast_counts():
    spot = np.array([(10.0, 10.0)])
    inside, outside = rows((11.9, 10)), rows((12.3, 10))
    assert gains(spot, inside, rows(), 0.0)[0] == pytest.approx(175)
    assert gains(spot, outside, rows(), 0.0)[0] == 0
    assert 0 < gains(spot, outside, rows(), 2.0)[0] < 175           # there is time left to walk into it
    assert gains(spot, inside, rows((10, 11)), 0.0)[0] < 0          # one for one is a bad trade


def test_best_spot_is_between_them_and_not_on_our_own():
    foes = rows((10, 10), (12.5, 10), (30, 10))
    spot, gain = best_spot((5, 10), 11, foes, rows())
    assert gain == pytest.approx(350) and 10 < spot[0] < 12.5
    assert best_spot((5, 10), 3, foes, rows()) is None or best_spot((5, 10), 3, foes, rows())[1] == 0
    foes = rows((10, 10), (10, 11), (15, 10), (15, 11))
    spot, _ = best_spot((5, 10), 11, foes, rows((10.5, 10)))        # one of ours fights in the closer clump
    assert spot[0] > 14


def test_shoots_a_clump_but_not_a_lone_stalker():
    d = FakeUnit(1, U.DISRUPTOR, 10, 10)
    game([d], clump(19, 10)).step()
    assert d.shots and d.shots[0].distance_to(Point2((19, 10))) < 1
    d = FakeUnit(1, U.DISRUPTOR, 10, 10)
    game([d], clump(19, 10, n=1)).step()
    assert not d.shots


def test_no_shot_across_a_cliff_or_at_flyers():
    d = FakeUnit(1, U.DISRUPTOR, 10, 10)
    game([d], clump(19, 10), walkable=lambda p: not 13 < p.x < 15).step()
    flyers = clump(19, 10)
    for u in flyers:
        u.is_flying = True
    game([d], flyers).step()
    assert not d.shots


def test_reloads_from_the_moment_its_ball_shows_up():
    d = FakeUnit(1, U.DISRUPTOR, 10, 10)
    nova = game([d], clump(19, 10))
    nova.step()
    nova.bot.time += 0.1
    nova.step()
    assert len(d.shots) == 1                    # the order is on its way
    nova.bot.time += config.NOVA_ORDER_SECONDS
    nova.step()
    assert len(d.shots) == 2                    # no ball: it got lost
    nova.bot.units.append(FakeUnit(2, U.DISRUPTORPHASED, 10, 10, remain=46))
    nova.bot.time += 0.1
    nova.step()
    nova.bot.time += 10
    nova.bot.units.pop()
    nova.step()
    assert len(d.shots) == 2 and not nova.loaded(d)
    nova.bot.time += config.NOVA_COOLDOWN
    nova.step()
    assert len(d.shots) == 3


def test_the_ball_follows_them_and_two_balls_split_up():
    a, b = FakeUnit(2, U.DISRUPTORPHASED, 14, 10, remain=30), FakeUnit(3, U.DISRUPTORPHASED, 14, 10, remain=35)
    game([a, b], clump(17, 8, tag=100) + clump(17, 15, tag=200, n=4)).step()
    assert a.moves[0].distance_to(Point2((17, 8))) < 1.5
    assert b.moves[0].distance_to(Point2((17, 15))) < 1.5


def test_a_ball_with_nobody_left_to_hit_leaves_our_own_alone():
    ball, zealot = FakeUnit(2, U.DISRUPTORPHASED, 14, 10, remain=10), FakeUnit(3, U.ZEALOT, 15, 10)
    game([ball, zealot], []).step()
    assert ball.moves[0].x < 14


def test_stands_behind_the_front_and_further_back_while_it_reloads():
    d, front = FakeUnit(1, U.DISRUPTOR, 10, 10), FakeUnit(2, U.IMMORTAL, 14, 10)
    foes = Group(clump(20, 10))
    nova = game([d, front], foes)
    army = Group([d, front])
    nova.walk(d, army, foes, Point2((20, 10)))
    assert d.moves[-1].x == pytest.approx(14 - config.NOVA_BEHIND, abs=0.1)
    nova._next[1] = nova.bot.time + 15
    nova.walk(d, army, foes, Point2((20, 10)))
    assert d.moves[-1].x == pytest.approx(14 - config.NOVA_BEHIND_EMPTY, abs=0.1)
    n = len(d.moves)
    nova._still[1] = nova.bot.time + 1
    nova.walk(d, army, foes, Point2((20, 10)))
    assert len(d.moves) == n                    # it can't walk while its ball rolls


def test_marches_with_the_army_not_ahead_of_it():
    d, front, back = FakeUnit(1, U.DISRUPTOR, 10, 10), FakeUnit(2, U.IMMORTAL, 20, 10), FakeUnit(3, U.STALKER, 18, 10)
    game([d], []).walk(d, Group([d, front, back]), Group(), Point2((60, 10)))
    assert 17 < d.moves[0].x < 23


def test_units_of_python_sc2_have_what_we_use():
    for name in ("closest_to", "exclude_type", "center", "ready"):
        assert hasattr(Units, name)
