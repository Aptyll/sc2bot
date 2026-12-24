"""Lookouts that share the ways to our bases (bot/lookouts.py), and who stands where (no game needed)."""

from types import SimpleNamespace as NS

import numpy as np
import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.units import Units

from bot import config
from bot.army import Army
from bot.lookouts import WatchLine, watch_places, ways_in
from bot.split import Ground


def two_ways():
    """Our base at the left end, theirs at the right end, and a long wall between two roads: one at the bottom, one at the top."""
    walk = np.ones((61, 121), dtype=bool)
    walk[14:46, 20:100] = False
    return Ground(walk, (10.5, 30.5), (110.5, 30.5)), [(10.5, 30.5)]


def test_two_lookouts_stand_on_both_ways():
    ground, bases = two_ways()
    near, likely = ways_in(ground, bases)
    places, share = watch_places(near, likely, 2)
    assert len(places) == 2 and share > 0.95
    assert min(y for _, y in places) < 14 and max(y for _, y in places) > 46
    assert all(config.WATCH_DISTANCES[0] - 2 < near[int(y), int(x)] < config.WATCH_DISTANCES[-1] + 2 for x, y in places)
    assert watch_places(near, likely, 1)[1] == pytest.approx(0.5, abs=0.1)
    assert len(watch_places(near, likely, 3)[0]) == 2       # a third one has nothing left to see


def test_a_long_way_round_counts_little():
    ground, bases = two_ways()
    ground = Ground(ground.walk, (10.5, 6.5), (110.5, 6.5))
    near, likely = ways_in(ground, [(10.5, 6.5)])
    assert likely[6, 60] == pytest.approx(1.0) and likely[50, 60] == 0      # 50 cells more
    (x, y), = watch_places(near, likely, 2)[0]
    assert y < 14


def test_nobody_sees_up_a_cliff():
    ground = Ground(np.ones((41, 121), dtype=bool), (10.5, 20.5), (110.5, 20.5))
    near, likely = ways_in(ground, [(10.5, 20.5)])
    height = np.full((41, 121), 100, dtype=np.uint8)
    height[20:] = 140
    (_, y), = watch_places(near, likely, 1, height)[0]
    assert y > 20            # from up there it sees both
    assert watch_places(near, likely, 1)[1] >= watch_places(near, likely, 1, height)[1]


class Man:
    def __init__(self, tag, x, y):
        self.tag, self.position, self.type_id = tag, Point2((x, y)), U.STALKER

    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))


@pytest.fixture
def army():
    bot = NS(time=310.0, _distance_units_to_pos=lambda units, to: [u.distance_to(to) for u in units])
    army = Army.__new__(Army)
    men = Units([Man(i, 10 + i, 10) for i in range(12)], bot)
    army.bot, army.units = bot, lambda: men
    army.detached, army._picket_spot, army._picket_cooldown = {}, {}, {}
    return army


A, B, C = Point2((60, 10)), Point2((60, 60)), Point2((10, 80))


def where(army):
    return sorted((round(p.x), round(p.y)) for p in army._picket_spot.values())


def test_the_first_places_come_first(army):
    army.picket_spots = lambda: [A, B, C]
    army.detached[0] = "tower"          # a quarter of 12 may be away
    army._post_pickets(army.units())
    assert where(army) == [(60, 10), (60, 60)] and army.vision_room() == 0
    army.detached = {0: "tower", 1: "tower", 5: "picket"}
    army._picket_spot = {5: C}          # stands at the least important place when the others come up
    army._post_pickets(army.units())
    assert army._picket_spot == {5: B} or army._picket_spot == {5: A}


def test_a_lookout_goes_along_when_its_place_moves(army):
    """At 5:00 the place on the road moved by 6.4 cells, its lookout went home, and a watchtower took the last free seat."""
    army.detached, army._picket_spot = {5: "picket", 1: "tower", 2: "tower"}, {5: A}
    moved = Point2((55, 6))
    army.picket_spots = lambda: [moved]
    army._post_pickets(army.units())
    assert army._picket_spot == {5: moved} and army.detached[5] == "picket"


def test_a_place_nobody_needs_gives_its_lookout_back(army):
    army.detached, army._picket_spot = {5: "picket", 6: "picket"}, {5: A, 6: C}
    army.picket_spots = lambda: [A]
    army._post_pickets(army.units())
    assert army._picket_spot == {5: A} and army.detached == {5: "picket"}


def test_nobody_goes_where_a_lookout_just_had_to_flee(army):
    army._picket_cooldown = {(61, 12): army.bot.time + 5, (60, 60): army.bot.time - 5}
    army.picket_spots = lambda: [A, B]
    army._post_pickets(army.units())
    assert where(army) == [(60, 60)]


def test_the_army_keeps_enough_units(army):
    few = Units([Man(i, 10 + i, 10) for i in range(config.PICKET_MIN_ARMY + 1)], army.bot)
    army.units, army.picket_spots = lambda: few, lambda: [A, B, C]
    army._post_pickets(few)
    assert len(army._picket_spot) == 1


@pytest.mark.parametrize("units, push, home", [(12, A, True), (12, None, False), (config.FEW_UNITS, A, False)])
def test_a_small_army_calls_everyone_home_for_a_push(army, units, push, home):
    army.units = lambda: NS(amount=units)
    army.bot.scouting = NS(incoming=lambda: push)
    assert army._few_against_a_push() is home


def test_the_line_is_searched_again_when_our_bases_change():
    ground, _ = two_ways()

    class Halls(list):
        def filter(self, f):
            return Halls(n for n in self if f(n))

    main, natural = Man(1, 4, 30), Man(2, 12, 30)
    bot = NS(townhalls=Halls([main]), start_location=main.position,
             game_info=NS(terrain_height=NS(data_numpy=np.full(ground.walk.shape, 100, dtype=np.uint8))))
    line = WatchLine(NS(bot=bot, posts=NS(ground=ground)))
    alone = line.places(2)
    assert len(alone) == 2 and line.places(2) is alone
    bot.townhalls = Halls([main, natural])
    both = line.places(2)
    assert both is not alone and line.walk(natural.position) < 2
    assert min(p.x for p in both) > min(p.x for p in alone)      # as far from the natural as before from the main
    bot.townhalls = Halls()
    assert line.places(2) == [] and line.walk(natural.position) == float("inf")
