"""Nydus worms: how many units it takes to kill one before it opens."""

import math
from types import SimpleNamespace

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot.worm import DPS, OPENS_AFTER, PROBE, Worms, dealt, dies_in

HEALTH = 300.0


def stalkers(n: int, there: float) -> list:
    return [(there, *DPS[U.STALKER])] * n


def test_ten_probes_take_as_long_as_measured():
    # Sent at 4 s they stood around it from about 9 s on. It died after 20 s, five seconds after it had opened.
    assert 17 < dies_in([(8.5, *PROBE)] * 10, HEALTH, OPENS_AFTER) < 21


def test_five_stalkers_that_arrive_in_time_are_enough():
    assert dies_in(stalkers(5, 8.0), HEALTH, OPENS_AFTER) < OPENS_AFTER
    assert dies_in(stalkers(3, 8.0), HEALTH, OPENS_AFTER) > OPENS_AFTER


def test_who_arrives_later_does_nothing_until_then():
    assert dealt(stalkers(4, 10.0), OPENS_AFTER, 9.0) == 0
    assert dealt(stalkers(4, 10.0), OPENS_AFTER, 11.0) == 4 * DPS[U.STALKER][0]


def test_an_open_worm_has_less_armor():
    assert dealt(stalkers(1, 0.0), 0.0, 1.0) == DPS[U.STALKER][1]
    assert dies_in(stalkers(10, 0.0), HEALTH, -5.0) < 2.6


def test_nobody_near_means_it_lives():
    assert dies_in([], HEALTH, OPENS_AFTER) == math.inf
    assert dies_in([(math.inf, *DPS[U.STALKER])], HEALTH, OPENS_AFTER) == math.inf


# ------------------------------------------------------ walking up to it --
class Stalker:
    ground_range, radius, is_flying = 6.0, 0.625, False

    def __init__(self, tag: int, x: float, cooldown: float = 0.0) -> None:
        self.tag, self.position, self.weapon_cooldown, self.order = tag, Point2((x, 0.0)), cooldown, None

    def distance_to(self, other) -> float:
        return self.position.distance_to(other.position)

    def attack(self, target) -> None:
        self.order = "attack"

    def move(self, target) -> None:
        self.order = "move"


class Group(list):
    def tags_in(self, tags) -> "Group":
        return Group(u for u in self if u.tag in tags)


def shoot(*stalkers: Stalker) -> list:
    worm = SimpleNamespace(tag=99, position=Point2((0.0, 0.0)), radius=1.125, is_visible=True)
    worms = Worms.__new__(Worms)
    worms.army = SimpleNamespace(units=lambda: Group(stalkers))
    worms._team = {99: {u.tag for u in stalkers}}
    worms._shoot(list(stalkers), worm)
    return [u.order for u in stalkers]


def test_the_front_one_walks_on_between_shots_while_others_are_behind():
    assert shoot(Stalker(1, 7.5, cooldown=25), Stalker(2, 10.0)) == ["move", "attack"]
    assert shoot(Stalker(1, 7.5, cooldown=0), Stalker(2, 10.0)) == ["attack", "attack"]


def test_nobody_behind_means_it_stays_where_it_is():
    assert shoot(Stalker(1, 7.5, cooldown=25), Stalker(2, 7.0, cooldown=25)) == ["attack", "attack"]
    assert shoot(Stalker(1, 7.5, cooldown=25), Stalker(2, 40.0)) == ["attack", "attack"]


def test_it_stops_next_to_the_worm():
    assert shoot(Stalker(1, 2.5, cooldown=25), Stalker(2, 10.0)) == ["attack", "attack"]
