"""Overlords above our bases, enemy pylons beside our buildings: how many stalkers go, and where they stand to shoot."""

import math
from types import SimpleNamespace

import numpy as np
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.spies import Spies, cells_in_reach, team_size
from bot.split import WalkMap


def test_three_for_an_overlord_one_for_a_changeling():
    assert team_size(200.0) == 3
    assert team_size(78.0) == 2
    assert team_size(5.0) == 1
    assert team_size(400.0) == 3
    assert team_size(400.0, config.INTRUDER_TEAM) == 5
    assert team_size(30.0, config.INTRUDER_TEAM) == 1
    assert team_size(math.inf, config.INTRUDER_BASE_TEAM) == 10      # a base we only remember: its health reads as 0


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


class Things(list):
    def of_type(self, types):
        return Things(t for t in self if t.type_id in types)

    def closest_distance_to(self, where):
        return min(math.dist(t.position, where.position) for t in self)


def thing(tag, type_id, x, y=0.0, seen=True):
    return SimpleNamespace(tag=tag, type_id=type_id, position=Point2((x, y)), is_visible=seen, can_be_attacked=seen, is_structure=True)


def spies(*theirs, time=600.0, armed_near=()):
    """Our nexus at 0, a gateway at 20, their main at 150."""
    nexus = thing(1, U.NEXUS, 0.0)
    bot = SimpleNamespace(time=time, townhalls=Things([nexus]), structures=Things([nexus, thing(2, U.GATEWAY, 20.0)]),
                          enemy_structures=Things(theirs), enemy_units=Things(), enemy_start_locations=[Point2((150.0, 0.0))])
    s = Spies.__new__(Spies)
    s.bot, s._prey, s._building, s._searched = bot, {}, None, -99.0
    s.army = SimpleNamespace(_enemies_around=lambda where, radius: [f for f in armed_near if math.dist(f.position, where) < radius],
                             value=lambda units: 125.0 * len(units))
    return s


def test_a_pylon_beside_our_buildings_has_to_go():
    pylon = thing(10, U.PYLON, 28.0)
    assert spies(pylon)._targets() == [pylon]
    assert spies(pylon, time=config.CLEAR_UNTIL - 1)._targets() == []            # until then the whole army does it (bot/rush.py)
    assert spies(thing(10, U.PYLON, 40.0))._targets() == []                      # not beside our buildings
    assert spies(pylon, armed_near=[thing(20, U.MARINE, 30.0)])._targets() == [] # guarded: that is a fight for the army
    assert spies(pylon, armed_near=[thing(20, U.PROBE, 30.0)])._targets() == [pylon]
    assert spies(thing(10, U.PHOTONCANNON, 28.0))._targets() == []
    assert spies(pylon, thing(11, U.PHOTONCANNON, 33.0))._targets() == []        # a cannon covers it
    remembered = thing(12, U.GATEWAY, 25.0, seen=False)
    assert spies(remembered)._targets() == [remembered]
    burrowed = thing(13, U.CREEPTUMORBURROWED, 25.0)
    burrowed.can_be_attacked = False                                             # no detector there
    assert spies(burrowed)._targets() == []


def test_one_building_after_the_other():
    close, far = thing(10, U.PYLON, 22.0), thing(11, U.GATEWAY, 29.0)
    s = spies(far, close)
    assert s._targets() == [close]
    s._prey = {500: 11}
    assert s._targets() == [close]                                               # chosen again once a second
    s.bot.time += config.INTRUDER_SEARCH_EVERY
    assert s._targets() == [far]                                                 # five stalkers are on it already
    s.bot.enemy_structures = Things([close])                                     # dead: the next one at once
    assert s._targets() == [close]


def test_an_enemy_base_on_our_side_has_to_go():
    base, queen = thing(10, U.HATCHERY, 44.0), [thing(20, U.QUEEN, 46.0)]
    assert spies(base)._targets() == [base]
    assert spies(base, armed_near=queen)._targets() == [base]
    assert spies(base, armed_near=queen * 4)._targets() == []                    # that is a fight for the army
    assert spies(thing(10, U.HATCHERY, 50.0))._targets() == []                   # too far away
    assert spies(base, thing(11, U.HATCHERY, 85.0))._targets() == []             # closer to another base of theirs than to ours
    assert spies(thing(12, U.BARRACKS, 44.0))._targets() == []
