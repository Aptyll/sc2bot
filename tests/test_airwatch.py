"""Mutalisks that raid our bases: how many Stalkers wait for them, where, which base they step up to, and when everybody is needed elsewhere."""

import math
from types import SimpleNamespace

import numpy as np
import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import airwatch, config
from bot.airwatch import ROLE, AirWatch, middle_of, next_line, team
from bot.split import WalkMap


def fields(walk, *lines):
    ground = WalkMap(walk)
    return [np.array(ground.distance(p)) for p in lines]


def test_the_place_has_the_shortest_longest_way():
    walk = np.ones((40, 60), dtype=bool)
    x, y = middle_of(fields(walk, (10.5, 20.5), (50.5, 20.5)))
    assert abs(x - 30) <= 1 and abs(y - 20) <= 1
    x, _ = middle_of(fields(walk, (10.5, 20.5), (30.5, 20.5), (50.5, 20.5)))
    assert abs(x - 30) <= 1


def test_the_way_counts_on_foot():
    # The left mineral line lies on high ground, its ramp is at the bottom.
    walk = np.ones((40, 60), dtype=bool)
    walk[:36, 25] = False
    x, y = middle_of(fields(walk, (15.5, 5.5), (35.5, 5.5)))
    assert y > 25 and abs(x - 25) < 8
    walk[:, 25] = False
    assert middle_of(fields(walk, (15.5, 5.5), (35.5, 5.5))) is None


def test_the_base_they_will_reach_first():
    lines = [(10, 10), (40, 10), (70, 10)]
    assert next_line(lines, (24, 10), (0, 0), None) == 0
    assert next_line(lines, (24, 10), (5.6, 0), None) == 1       # on their way to the next one
    assert next_line(lines, (26, 10), (0, 0), 0) == 0            # not clearly closer to another one: stay
    assert next_line(lines, (30, 10), (0, 0), 0) == 1


def test_as_many_as_the_flock_is_worth():
    stalkers = [175.0] * 30
    assert team(stalkers, 11 * 200.0, 10_000.0) == 13
    assert team(stalkers, 5 * 200.0, 10_000.0) == 6
    assert team(stalkers, 20 * 200.0, 5_000.0) == 13             # never half of who is at home
    assert team(stalkers[:5], 11 * 200.0, 10_000.0) == 5
    assert team(stalkers[:1], 5 * 200.0, 10_000.0) == 0          # one alone would only be fed to them
    assert team([], 11 * 200.0, 10_000.0) == 0


# --------------------------------------------------------------- the watch --
class Things(list):
    @property
    def ready(self):
        return self

    @property
    def center(self):
        return Point2.center([t.position for t in self])

    def of_type(self, kind):
        return Things(t for t in self if t.type_id is kind)

    def filter(self, keep):
        return Things(filter(keep, self))

    def tags_not_in(self, tags):
        return Things(t for t in self if t.tag not in tags)

    def closer_than(self, d, where):
        return Things(t for t in self if t.distance_to(where) < d)

    def closest_distance_to(self, where):
        return min(t.distance_to(where) for t in self)

    def closest_to(self, where):
        return min(self, key=lambda t: t.distance_to(where))


class Thing:
    def __init__(self, tag, type_id, x, y):
        self.tag, self.type_id, self.position = tag, type_id, Point2((x, y))
        self.is_flying, self.is_hallucination, self.orders = type_id is U.MUTALISK, False, []

    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))

    def attack(self, where):
        self.orders.append(where)


VALUE = {U.STALKER: 175.0, U.MUTALISK: 200.0, U.HYDRALISK: 150.0}


@pytest.fixture(autouse=True)
def plain_lists(monkeypatch):
    monkeypatch.setattr(airwatch, "Units", lambda units, bot: Things(units))


def watch(stalkers=24, flock=(), ground=(), known=None):
    """Main at (20, 20), natural at (60, 20), the army at the two outer bases (60, 60) and (100, 20)."""
    halls = Things(Thing(i, U.NEXUS, *p) for i, p in enumerate([(20, 20), (60, 20), (60, 60), (100, 20)], start=1))
    minerals = Things(Thing(50 + i, U.MINERALFIELD, h.position.x, h.position.y - 7) for i, h in enumerate(halls))
    ours = Things(Thing(100 + i, U.STALKER, 60 + i % 5, 58) for i in range(stalkers))
    mutas = Things(Thing(300 + i, U.MUTALISK, x, y) for i, (x, y) in enumerate(flock))
    bot = SimpleNamespace(
        time=600.0, time_formatted="10:00", townhalls=halls, mineral_field=minerals, enemy_units=mutas,
        scouting=SimpleNamespace(army_book={i: SimpleNamespace(type_id=U.MUTALISK, value=200.0) for i in range(known or len(mutas))}),
        already_pending_upgrade=lambda upgrade: 0,
    )
    threats = Things([*mutas, *(Thing(400 + i, U.HYDRALISK, x, y) for i, (x, y) in enumerate(ground))])
    close, careful = [], []      # who steps in and who fights with the army's usual care: (tag, target)
    army = SimpleNamespace(
        bot=bot, detached={}, _seen={}, units=lambda: ours, value=lambda us: sum(VALUE[u.type_id] for u in us),
        posts=SimpleNamespace(outer=lambda: halls[2:], ground=SimpleNamespace(map=WalkMap(np.ones((80, 120), dtype=bool)))),
        _micro=lambda team, target, rally, name: careful.extend((u.tag, target) for u in team),
        _stalker=lambda u, near, target, rally, blink, close_in: close.append((u.tag, target)),
        _each=lambda team, control, target: [control(u) for u in team],
        enemy_fighters=lambda: threats, engage=SimpleNamespace(dive=lambda *a: None),
    )
    return AirWatch(army), army, threats, (close, careful)


OVER_THE_MAIN = [(20 + i % 3, 14) for i in range(11)]


def test_some_go_for_them_and_nobody_else_has_to():
    air, army, threats, (close, careful) = watch(flock=OVER_THE_MAIN, ground=[(60, 66)] * 5)
    left = air.step(threats)
    assert [e.type_id for e in left] == [U.HYDRALISK] * 5
    assert len(air.prey) == 11
    assert {tag for tag, r in army.detached.items() if r == ROLE} == {tag for tag, _ in close}
    assert len(close) == 11 and not careful                      # 45% of 24
    assert math.dist(close[0][1], (20, 16)) < 4


def test_between_the_inner_bases_when_they_are_gone():
    air, army, threats, fights = watch(flock=OVER_THE_MAIN)
    air.step(threats)
    army.bot.enemy_units, army.bot.time = Things(), 610.0
    air.step(Things())
    team = [u for u in army.units() if army.detached.get(u.tag) == ROLE]
    assert team and all(math.dist(u.orders[-1], (40, 16)) < 3 for u in team)
    army.bot.time = 610.0 + config.AIRWATCH_STAY
    air.step(Things())
    assert not army.detached


def test_a_few_mutalisks_are_left_to_the_squads():
    air, army, threats, _ = watch(flock=OVER_THE_MAIN[:4])
    assert air.step(threats) == threats and not army.detached and not air.prey


def test_everybody_against_a_big_ground_army():
    air, army, threats, _ = watch(flock=OVER_THE_MAIN, ground=[(60 + i % 8, 66) for i in range(20)])
    assert air.step(threats) == threats and not army.detached and not air.prey


def test_a_flock_with_its_army_is_a_matter_for_the_army():
    air, army, threats, _ = watch(flock=[(60, 64)] * 11, ground=[(60, 66)] * 10)
    assert air.step(threats) == threats and not army.detached


def test_a_base_with_the_army_needs_no_watch():
    # They look at the base at (60, 60), where 13 Stalkers stay: the watch goes to the next one they could fly to.
    air, army, threats, (close, _) = watch(flock=OVER_THE_MAIN)
    air.step(threats)
    army.bot.time = 601.0
    army.bot.enemy_units = Things(Thing(300 + i, U.MUTALISK, 62, 52) for i in range(11))
    del close[:]
    air.step(army.bot.enemy_units)
    team = [u for u in army.units() if army.detached.get(u.tag) == ROLE]
    assert team and not close and all(math.dist(u.orders[-1], (60, 16)) < 1 for u in team)


def test_blink_only_where_it_saves_a_long_walk():
    air, army, _, _ = watch()
    army.bot.in_pathing_grid = army.bot.is_visible = lambda where: True
    walk = np.ones((80, 120), dtype=bool)
    walk[:70, 40] = False                       # a cliff from the top nearly to the bottom
    army.posts.ground = SimpleNamespace(map=WalkMap(walk), walk=walk)
    spot = air._shortcut(Point2((37.5, 20.5)), Point2((50.5, 20.5)))
    assert spot is not None and spot.x > 41
    assert air._shortcut(Point2((10.5, 20.5)), Point2((14.5, 20.5))) is None
    army.bot.is_visible = lambda where: False
    assert air._shortcut(Point2((37.5, 20.5)), Point2((50.5, 20.5))) is None


def test_too_few_stalkers_get_help():
    air, army, threats, (close, careful) = watch(stalkers=12, flock=OVER_THE_MAIN)
    assert air.step(threats) == threats and not air.prey
    assert len(careful) == 5 and not close


def test_off(monkeypatch):
    monkeypatch.setattr(config, "AIRWATCH", False)
    air, army, threats, _ = watch(flock=OVER_THE_MAIN)
    assert air.step(threats) == threats and not army.detached
