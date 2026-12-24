"""The gate (bot/gate.py): pylons that close our natural's entrance when a flood of zerglings is on its way."""

import math
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
import pytest
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.gate import ONE_CELL, TOO_WIDE, WAY_OUT, Gate, Stage, corners, ends, needed, plan_gate, plugs
from bot.openings import GroundMap
from bot.wall import _footprint, plan_gateway

DATA = sorted((Path(__file__).parent / "data" / "walls").glob("*.npz"))


def _load(path):
    z = np.load(path)
    blocked = {tuple(int(v) for v in c) for c in z["blocked"]}
    natural, main, enemy = (tuple(float(v) for v in z[k]) for k in ("natural", "main", "enemy"))
    wall = plan_gateway(z["walk"], z["place"], natural, main, enemy, blocked=blocked)
    return z["walk"], z["place"], natural, main, enemy, wall, blocked


def _check(path, stage, wall, count, least, most):
    """`stage` is `count` pylons where they may stand that leave gaps between `least` and `most` wide."""
    walk, place, natural, main, enemy, _, blocked = _load(path)
    assert len(stage.pylons) in count
    standing = {c for b in wall.buildings for c in _footprint(b, 3)} | set(_footprint(wall.pylon, 2)) | blocked
    for p in stage.pylons:
        foot = set(_footprint(p, 2))
        assert all(place[y, x] for x, y in foot) and not foot & standing
        standing |= foot
    grid = walk.copy()
    for x, y in standing:
        grid[y, x] = False
    ways = GroundMap(grid).openings([main, natural], enemy)
    assert len(ways) == len(stage.ways) and sum(o.width for o in ways) == pytest.approx(stage.width)
    assert least <= stage.width <= most
    assert not corners(standing - blocked, walk)       # zerglings slip through where two buildings touch only at a corner
    # Ours is what lies behind it.
    assert stage.ours[int(main[1]), int(main[0])] and not stage.ours[int(enemy[1]), int(enemy[0])]
    assert not any(stage.ours[y, x] for x, y in stage.cells)
    around = [(int(natural[0] + 4 * math.cos(a)), int(natural[1] + 4 * math.sin(a))) for a in np.linspace(0, 6, 12)]
    assert any(stage.ours[y, x] for x, y in around)


@pytest.mark.parametrize("path", DATA, ids=[p.stem for p in DATA])
def test_every_map(path):
    walk, place, natural, main, enemy, wall, blocked = _load(path)
    gate = plan_gate(walk, place, natural, main, enemy, wall, blocked)
    if path.stem.startswith("WorldofSleepers"):
        assert gate is None       # far too wide for pylons
        return
    # First one gap that two zealots close and every unit of ours gets through, then at most one cell.
    _check(path, gate.narrow, wall, (1, 2), WAY_OUT, TOO_WIDE)
    assert len(gate.narrow.ways) == 1 and needed(gate.narrow.ways[0]) <= 2
    _check(path, gate.shut, wall, (2, 3), 0, ONE_CELL)
    assert gate.shut.pylons[:-1] == gate.narrow.pylons
    assert all(needed(way) == 1 for way in gate.shut.ways)


def test_nothing_new_where_the_entrance_is_narrow_already():
    walk = np.zeros((80, 80), dtype=bool)
    walk[5:40, 5:75] = True       # our side
    walk[45:75, 5:75] = True      # theirs
    walk[40:45, 39:41] = True     # a way of two cells between them
    place = walk.copy()
    natural, main, enemy = (40.5, 30.5), (12.5, 12.5), (40.5, 70.5)
    wall = plan_gateway(walk, place, natural, main, enemy)
    assert plan_gate(walk, place, natural, main, enemy, wall, set()) is None


def test_how_many_zealots_a_gap_takes():
    row = [(10 + i, 20) for i in range(6)]
    assert [needed(row[:n]) for n in (1, 2, 3, 4, 5, 6)] == [1, 1, 2, 2, 3, 4]
    for n in range(1, 7):         # no hole of 0.75 for a zergling between them or beside them
        left, right = ends(row[:n])
        spots = [left[0], *(p[0] for p in plugs(row[:n], needed(row[:n]))), right[0]]
        holes = [spots[1] - spots[0] - 0.5, *(b - a - 1 for a, b in zip(spots[1:], spots[2:-1])), spots[-1] - spots[-2] - 0.5]
        if n > 1:
            assert max(holes) < 0.75


def test_two_zealots_side_by_side_fill_two_cells():
    assert plugs([(69, 137), (69, 138)], 2) == [(69.5, 138.5), (69.5, 137.5)] or plugs([(69, 137), (69, 138)], 2) == [(69.5, 137.5), (69.5, 138.5)]
    assert plugs([(69, 137), (69, 138)], 1) == [(69.5, 138.0)]
    assert plugs([(5, 5)], 1) == [(5.5, 5.5)]


class _Group(list):
    amount = property(len)

    def of_type(self, kind):
        return _Group(u for u in self if u.type_id is kind)

    def filter(self, keep):
        return _Group(u for u in self if keep(u))

    def closer_than(self, reach, where):
        return _Group(u for u in self if u.position.distance_to(getattr(where, "position", where)) < reach)

    def closest_to(self, where):
        return min(self, key=lambda u: u.position.distance_to(where))

    def tags_not_in(self, tags):
        return _Group(u for u in self if u.tag not in tags)

    def find_by_tag(self, tag):
        return next((u for u in self if u.tag == tag), None)


class _Unit:
    def __init__(self, tag, kind, x, y, energy=0):
        self.tag, self.type_id, self.position, self.energy, self.casts = tag, kind, Point2((x, y)), energy, []

    def distance_to(self, where):
        return self.position.distance_to(where)

    def __call__(self, ability, where):
        assert ability is AbilityId.FORCEFIELD_FORCEFIELD and self.energy >= 50
        self.casts.append(where)
        self.energy -= 50


STAGE = Stage([(9.0, 11.0), (13.0, 11.0)], [[(10, 10), (11, 10)]], 1.41, np.ones((30, 30), dtype=bool))
MIDDLE = Point2((11.0, 10.5))


def _gate(time):
    gate = Gate(NS(time=time, time_formatted="3:46", state=NS(effects=[])))
    return gate, gate.bot


def test_one_force_field_after_the_other():
    gate, bot = _gate(226.0)
    ours = _Group([_Unit(1, U.SENTRY, 11, 5, 60), _Unit(2, U.SENTRY, 11, 3, 50), _Unit(3, U.ZEALOT, 11, 7)])
    zerglings = _Group(_Unit(10 + i, U.ZERGLING, 10 + i * 0.3, 16) for i in range(10))
    assert gate._fields(ours, zerglings, STAGE) and not ours[0].casts        # still 5 cells away: nobody has to stand in the gap
    for z in zerglings:
        z.position = Point2((z.position.x, 12.5))
    assert gate._fields(ours, zerglings, STAGE)
    assert ours[0].casts == [MIDDLE] and not ours[1].casts                   # the closest sentry
    bot.state.effects = [NS(id="FORCEFIELD", positions={MIDDLE})]
    for bot.time in (226.2, 227.5, 236.0):
        assert gate._fields(ours, zerglings, STAGE) and not ours[1].casts
    bot.time = 226.0 + config.FORCE_FIELD_SECONDS - 0.2
    assert gate._fields(ours, zerglings, STAGE) and ours[1].casts == [MIDDLE]
    # Nobody has the energy for a third: somebody walks into the gap just before the second ends.
    second = bot.time
    bot.time = second + 5
    assert gate._fields(ours, zerglings, STAGE)
    bot.time = second + config.FORCE_FIELD_SECONDS - 0.5
    assert not gate._fields(ours, zerglings, STAGE)


def test_no_force_field_against_a_few():
    gate, _ = _gate(330.0)
    ours = _Group([_Unit(1, U.SENTRY, 11, 5, 60), *(_Unit(2 + i, U.ZEALOT, 9 + i * 0.5, 7) for i in range(11))])
    five = _Group(_Unit(20 + i, U.ZERGLING, 10 + i * 0.3, 12.5) for i in range(5))
    assert gate._fields(ours, five, STAGE) and not ours[0].casts
    closed = Stage([*STAGE.pylons, (11.0, 11.0)], [], 0.0, STAGE.ours)
    assert not gate._fields(ours, five, closed)                             # nothing to close


def test_a_zealot_stands_in_the_gap_unless_only_a_stalker_gets_there_in_time():
    gate, _ = _gate(200.0)
    narrow = Stage(STAGE.pylons, [[(11, 10)]], 0.41, STAGE.ours)
    stalker, zealot = _Unit(1, U.STALKER, 11.5, 8), _Unit(2, U.ZEALOT, 11.5, 0)
    ours, nobody = _Group([stalker, zealot]), _Group()
    zerglings = _Group([_Unit(9, U.ZERGLING, 11.5, 25)])
    assert list(gate._man(ours, narrow, nobody).values()) == [zealot]
    gate, _ = _gate(226.0)
    assert list(gate._man(ours, narrow, zerglings).values()) == [stalker]
    zealot.position = Point2((11.5, 9))
    assert list(gate._man(ours, narrow, zerglings).values()) == [stalker]    # no changing places in a fight
    assert list(gate._man(ours, narrow, nobody).values()) == [zealot]        # but after it
