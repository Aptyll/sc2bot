"""An enemy army on the other side of a cliff (bot/cliffs.py)."""

import math
from types import SimpleNamespace

import numpy as np
import pytest
from sc2.ids.unit_typeid import UnitTypeId
from sc2.position import Point2

from bot import config
from bot.cliffs import Cliffs, is_behind
from bot.split import Ground


def test_a_cliff_is_a_long_way_round_and_not_just_a_bend():
    assert is_behind(26, 43)            # Ley Lines, our 4th base against Terrans, 3 s before the army split
    assert is_behind(22, 35)            # the same place, a Protoss army
    assert not is_behind(20, 26)        # an ordinary road
    assert not is_behind(5, 18)         # they are here
    assert not is_behind(26, 36) and is_behind(26, 36, was=True)       # no going back and forth at the bar


def unit(tag, x, y, value=100.0, kind=UnitTypeId.MARINE, flying=False, reach=5.0):
    return SimpleNamespace(tag=tag, position=Point2((x, y)), value=value, type_id=kind, is_flying=flying, ground_range=reach)


def cliffs(theirs, bases, now=500.0, wall=slice(6, 54), walls=()):
    """A wall along y = 30 on a map of 60 x 60, with a way round at both ends. We stand south of it."""
    walk = np.ones((60, 60), dtype=bool)
    walk[30:32, wall] = False
    for rows, columns in walls:
        walk[rows, columns] = False
    bot = SimpleNamespace(time=now, time_formatted="08:20", townhalls=[SimpleNamespace(position=Point2(b)) for b in bases])
    army = SimpleNamespace(
        bot=bot, value=lambda units: sum(u.value for u in units), posts=SimpleNamespace(ground=Ground(walk, (30, 5), (30, 55))),
        _enemies_around=lambda where, radius, memory: [e for e in theirs if e.position.distance_to(where) < radius])
    return Cliffs(army)


OURS = [unit(i, 26 + i, 22) for i in range(8)]
THEIRS = [unit(100 + i, 26 + i, 40) for i in range(8)]


def test_the_army_waits_at_the_base_they_come_for_and_leaves_them_alone_until_then():
    here = unit(200, 30, 18, value=50)          # one that is already on our side
    c = cliffs(THEIRS + [here], bases=[(30, 6), (30, 20)])
    plan = c.look(OURS)
    assert plan.hold and plan.goal.distance_to((30, 20 + config.CLIFF_BEFORE_BASE)) < 1
    assert plan.behind == {e.tag for e in THEIRS}


def test_waiting_ends_and_then_everybody_goes_round_the_same_way():
    c = cliffs(THEIRS, bases=[(30, 20)])
    assert c.look(OURS).hold
    for _ in range(int(config.CLIFF_SECONDS)):
        c.bot.time += 1
        plan = c.look(OURS)
    assert not plan.hold and c.times == 1
    middle = Point2.center([u.position for u in OURS])
    assert 6 < plan.goal.distance_to(middle) <= config.CLIFF_STEP + 1 and plan.goal.y < 31
    # They take a step to the other side: still the same way.
    side = plan.goal.x > middle.x
    c.bot.time += 1
    moved = [unit(e.tag, e.position.x + (-3 if side else 3), 40) for e in THEIRS]
    c.army._enemies_around = lambda where, radius, memory: moved
    assert (c.look(OURS).goal.x > middle.x) == side


@pytest.mark.parametrize("bases, theirs", [
    ([(30, 45)], THEIRS),                                                                  # they are in the base
    ([(30, 20)], [unit(1, 30, 33, 700, UnitTypeId.SIEGETANKSIEGED, reach=13.0)]),           # they shell it over the cliff
])
def test_no_waiting_when_a_base_is_hit(bases, theirs):
    plan = cliffs(theirs, bases).look(OURS)
    assert plan is not None and not plan.hold


def test_only_the_way_of_our_units_counts_and_not_that_of_the_point_between_them():
    # Two columns pass a dead end on the left and on the right. The point between them is inside it (Ultralove 8:02).
    dead_end = [(slice(29, 31), slice(27, 34)), (slice(4, 31), slice(27, 28)), (slice(4, 31), slice(33, 34))]
    columns = [unit(i, 25.5 if i % 2 else 35.5, 24 + i // 2) for i in range(8)]
    c = cliffs(THEIRS, [(30, 2)], wall=slice(0, 0), walls=dead_end)
    between = Point2.center([u.position for u in columns])
    ground, there = c.army.posts.ground, Point2.center([e.position for e in THEIRS])
    assert is_behind(between.distance_to(there), ground._at(ground.map.distance(there), between))
    assert c.look(columns) is None


def test_no_waiting_once_a_part_of_the_army_is_through():
    through = [unit(10 + i, 29 + i, 34) for i in range(3)]
    assert cliffs(THEIRS, [(30, 20)]).look(OURS[:5] + through) is None


def test_nothing_to_do_without_a_cliff_or_without_an_army():
    assert cliffs(THEIRS, [(30, 20)], wall=slice(0, 0)).look(OURS) is None
    assert cliffs(THEIRS[:2], [(30, 20)]).look(OURS) is None                               # a few units: squads deal with them
    assert cliffs(THEIRS, [(30, 20)]).look(OURS[:4]) is None
    assert cliffs([unit(1, 30, 40, 2000, UnitTypeId.MUTALISK, flying=True)], [(30, 20)]).look(OURS) is None
    assert cliffs(THEIRS, [(30, 20)], now=100.0).look(OURS) is None
    c = cliffs(THEIRS, [(30, 20)])
    c.on = False
    assert c.look(OURS) is None


def test_the_map_is_searched_a_few_times_a_second_only():
    c = cliffs(THEIRS, [(30, 20)])
    searches, search = [], c.army.posts.ground.map.distance
    c.army.posts.ground.map.distance = lambda p: (searches.append(p), search(p))[1]
    for _ in range(4):
        c.look(OURS)
        c.bot.time += config.CLIFF_EVERY / 4
    assert len(searches) == 2 and all(math.isfinite(x) for x in searches[0])
