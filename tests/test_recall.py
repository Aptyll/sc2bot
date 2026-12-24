"""The recall of the Nexus: where to cast it and when it is worth it (bot/recall.py)."""

import math
from types import SimpleNamespace

from bot import config
from bot.recall import ENERGY, Recall, best_circle, saves_time


def test_the_circle_takes_the_bigger_clump():
    small = [(0.0, 0.0), (1.0, 0.0)]
    big = [(20.0 + x, float(y)) for x in range(3) for y in range(3)]
    spot, inside = best_circle(small + big, [3.0] * 11, [175.0] * 11)
    assert inside == list(range(2, 11))
    assert 20 <= spot[0] <= 22


def test_the_circle_may_lie_between_two_units():
    # 5 apart: no unit reaches the other, a point between them reaches both.
    _, inside = best_circle([(0.0, 0.0), (5.0, 0.0)], [3.0, 3.0], [1.0, 1.0])
    assert inside == [0, 1]


def test_units_in_the_fight_count_more():
    rear = [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0)]
    front = [(30.0, 0.0), (31.0, 0.0), (30.0, 1.0)]
    _, inside = best_circle(rear + front, [3.0] * 6, [175.0] * 3 + [262.0] * 3)
    assert inside == [3, 4, 5]


def test_only_when_it_is_clearly_faster_than_walking():
    assert saves_time(group_to_base=80.0, nexus_to_base=8.0)
    assert not saves_time(group_to_base=20.0, nexus_to_base=8.0)
    assert not saves_time(group_to_base=80.0, nexus_to_base=70.0)    # the only nexus with energy is far from where they are needed


class Halls(list):
    ready = property(lambda self: self)
    amount = property(len)

    def closest_to(self, p):
        return min(self, key=lambda n: abs(n.x - p))


def recall(now, energies, next_=0.0):
    r = Recall.__new__(Recall)
    halls = Halls(SimpleNamespace(tag=i, x=i, energy=e) for i, e in enumerate(energies))
    r.on, r._next = True, next_
    r.bot, r.army = SimpleNamespace(time=now, townhalls=halls), SimpleNamespace(rally_point=lambda: 1)
    return r


def test_nexuses_keep_energy_first_at_the_army_then_everywhere():
    late = config.RECALL_KEEP_FROM + 1
    assert recall(late, [60, 60, 60]).reserve() == {1}
    assert recall(config.RECALL_KEEP_ALL_FROM, [60, 60, 60]).reserve() == {0, 1, 2}
    assert recall(config.RECALL_KEEP_FROM - 1, [60, 60, 60]).reserve() == set()       # chrono for probes first
    assert recall(late, [60]).reserve() == set()
    assert recall(late, [60, 60], next_=late + 100).reserve() == set()     # used a moment ago: there is time to regain it


class Group(list):
    """Like the Units of python-sc2: the closest one of nobody is an error."""
    amount = property(len)

    def filter(self, f):
        return Group(u for u in self if f(u))

    def closest_distance_to(self, e):
        assert self, "Units object is empty"
        return min(abs(u.position[0] - e.position[0]) for u in self)


def test_a_chased_group_that_is_nearly_home_just_walks_on():
    # 2026-12-24, a full game: nobody was far enough from home to be worth it, and asking for the enemies near
    # nobody stopped the control of the whole army.
    unit = lambda x: SimpleNamespace(position=(x, 0.0), distance_to=lambda base: abs(x - base))
    r = recall(config.RECALL_KEEP_FROM + 1, [60, 60, 60])
    r._away, r._bunch = set(), {}
    r._nexus = lambda base: SimpleNamespace(distance_to=lambda p: 0.0)
    r.army = SimpleNamespace(enemy_fighters=lambda: [SimpleNamespace(position=(12.0, 0.0), type_id=None)], value=len)
    assert r.bring("strike", Group(unit(10.0) for _ in range(12)), where=0.0, called=True) == set()


def big_strike(now):
    """40 units 80 away from home in two clumps, nobody near them. Each is worth 1. Returns (recall, group, casts)."""
    def unit(i):
        x, y = 80.0 + 12 * (i % 2), 0.2 * i
        return SimpleNamespace(tag=i, position=(x, y), radius=0.6, distance_to=lambda where: math.hypot(x, y), move=lambda p: None)
    group = Group(unit(i) for i in range(40))
    r, casts = recall(now, [60, 60, 60]), []
    r._away, r._bunch = set(), {}
    r._nexus = lambda where: SimpleNamespace(distance_to=lambda p: 0.0)
    r.army = SimpleNamespace(enemy_fighters=lambda: Group(), value=len)
    r._weights = lambda units: [1.0] * len(units)
    r._do = lambda name, nexus, spot, units, of: casts.append(len(units))
    return r, group, casts


def test_a_big_strike_sends_as_many_home_as_are_needed_there():
    r, group, casts = big_strike(config.RECALL_KEEP_FROM + 1)
    r.bring("strike", group, where=None, called=True, need=10)
    assert len(casts) == 1 and 10 <= casts[0] <= 20
    # What fits into one cast is not enough for home to hold: they walk, all together.
    r, group, casts = big_strike(config.RECALL_KEEP_FROM + 1)
    r._bunch = {"strike": (r.bot.time - 10, r.bot.time)}
    assert r.bring("strike", group, where=None, called=True, need=30) == set() and not casts
    # Nobody needs them and nobody follows them.
    assert r.bring("strike", group, where=None, called=False, need=0) == set() and not casts


def test_a_part_of_the_group_walks_clear_of_the_others_before_the_cast():
    def unit(tag, x, y):
        return SimpleNamespace(tag=tag, position=(x, y), radius=0.6, distance_to=lambda where: math.hypot(x, y), move=lambda p: None)
    others = Group(unit(100 + i, 80.0 + i % 5, 0.8 * (i // 5)) for i in range(25))
    for gap, cast in ((0.0, []), (9.0, [8])):       # in the middle of them, and 9 cells on the way home
        r, _, casts = big_strike(config.RECALL_KEEP_FROM + 1)
        guard = Group(unit(i, 81.0 - gap + i % 3, 1.0 + 0.8 * (i // 3)) for i in range(8))
        assert r.bring("homeguard", guard, where=None, called=True, need=7, least=5, stay=others) == set()
        assert casts == cast


def test_ready_needs_energy_and_the_cooldown():
    assert recall(600.0, [ENERGY, 0]).ready()
    assert not recall(600.0, [ENERGY - 1, 0]).ready()
    assert not recall(600.0, [ENERGY, 0], next_=601.0).ready()
