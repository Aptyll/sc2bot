"""The recall of the Nexus: where to cast it and when it is worth it (bot/recall.py)."""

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


def test_the_nexus_at_the_army_keeps_its_energy():
    late = config.RECALL_KEEP_FROM + 1
    assert recall(late, [60, 60, 60]).reserve() == 1
    assert recall(config.RECALL_KEEP_FROM - 1, [60, 60, 60]).reserve() is None       # chrono for probes first
    assert recall(late, [60]).reserve() is None
    assert recall(late, [60, 60], next_=late + 100).reserve() is None      # used a moment ago: there is time to regain it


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
    assert r.bring("strike", Group(unit(10.0) for _ in range(12)), base=0.0, called=True) == set()


def test_ready_needs_energy_and_the_cooldown():
    assert recall(600.0, [ENERGY, 0]).ready()
    assert not recall(600.0, [ENERGY - 1, 0]).ready()
    assert not recall(600.0, [ENERGY, 0], next_=601.0).ready()
