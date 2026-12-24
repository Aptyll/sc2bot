"""Nydus worms: how many units it takes to kill one before it opens."""

import math

from sc2.ids.unit_typeid import UnitTypeId as U

from bot.worm import DPS, OPENS_AFTER, PROBE, dealt, dies_in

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
