"""Zealots without Charge: give up on whoever they can't catch, and hit a building instead."""

from types import SimpleNamespace as NS

import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.chase import Chase, in_vain, worth_hitting


def _run(seconds, speed, closing, start=6.0, step=0.18):
    """A chase as Chase keeps it: a row per look, `speed` cells a second walked, the gap shrinking by `closing` a second."""
    n = round(seconds / step)
    return [(i * step, speed * step if i else 0.0, start - closing * i * step) for i in range(n + 1)]


def test_a_probe_that_keeps_running_is_given_up():
    assert in_vain(_run(2.2, 3.1, 0.0))
    assert in_vain(_run(2.2, 3.1, -0.8))


def test_whoever_stands_still_is_caught():
    assert not in_vain(_run(2.2, 3.1, 3.1, start=9.0))


def test_not_after_a_moment_and_not_in_a_queue():
    assert not in_vain(_run(1.0, 3.1, 0.0))
    assert not in_vain(_run(4.0, 0.4, 0.0))         # friends in the way: it stands, it does not run


def test_batteries_and_pylons_before_the_nexus_far_things_last():
    battery, pylon, nexus = worth_hitting(100, 300, 2), worth_hitting(100, 400, 2), worth_hitting(400, 2000, 2)
    assert battery > pylon > nexus
    assert worth_hitting(100, 400, 25) < nexus


class _Units(list):
    def closer_than(self, radius, where):
        return _Units(u for u in self if u.position.distance_to(where.position) < radius)

    def exclude_type(self, types):
        return _Units(u for u in self if u.type_id not in types)

    def closest_to(self, where):
        return min(self, key=lambda u: u.position.distance_to(where.position))


def _thing(kind, x, y, hp=150, radius=0.5):
    p = Point2((x, y))
    return NS(tag=(kind, x, y), type_id=kind, position=p, radius=radius, health=hp, shield=0, is_snapshot=False, is_flying=False,
              weapon_cooldown=0, distance_to=lambda o: p.distance_to(getattr(o, "position", o)))


def _battle(*buildings):
    bot = NS(time=330.0, state=NS(upgrades=set()), enemy_structures=_Units(buildings), get_terrain_z_height=lambda _: 10.0,
             calculate_unit_value=lambda kind: NS(minerals=100, vespene=0))
    return bot, Chase(bot)


def _zealot(x, y, orders):
    u = _thing(U.ZEALOT, x, y)
    u.tag = 1
    u.attack, u.move = lambda to: orders.append(("attack", to)), lambda to: orders.append(("move", to))
    return u


def _chase(bot, chase, goal, prey_at, seconds=3.0):
    """The zealot walks right at 3.1 cells a second, `prey_at` says where the enemy is at each moment."""
    orders, start = [], bot.time
    while bot.time < start + seconds:
        t = bot.time - start
        chase.order(_zealot(20 + 3.1 * t, 20, orders), _Units([prey_at(t)]), goal)
        bot.time += 0.18
    return orders


def test_runs_after_a_kiting_stalker_for_two_seconds_then_hits_the_pylon():
    pylon = _thing(U.PYLON, 30, 24, hp=400, radius=1.1)
    bot, chase = _battle(pylon)
    orders = _chase(bot, chase, Point2((60, 20)), lambda t: _thing(U.STALKER, 24 + 3.6 * t, 20, radius=0.6))
    assert orders[0][1].type_id is U.STALKER
    assert orders[-1] == ("attack", pylon)
    assert sum(1 for how, what in orders if getattr(what, "type_id", None) is U.STALKER) <= 13


def test_without_a_building_it_walks_on_to_the_goal():
    bot, chase = _battle()
    goal = Point2((60, 20))
    assert _chase(bot, chase, goal, lambda t: _thing(U.PROBE, 24 + 3.6 * t, 20))[-1] == ("move", goal)


def test_whoever_comes_within_reach_is_hit_soldiers_first():
    bot, chase = _battle(_thing(U.PYLON, 21, 22, hp=400))
    orders = []
    probe, stalker = _thing(U.PROBE, 21, 20, hp=20, radius=0.4), _thing(U.STALKER, 20, 21.4, hp=160, radius=0.6)
    chase._tired[1] = bot.time + 5
    chase.order(_zealot(20, 20, orders), _Units([probe, stalker]), Point2((60, 20)))
    assert orders == [("attack", stalker)]


def test_with_charge_nothing_changes():
    from sc2.ids.upgrade_id import UpgradeId as Up

    bot, chase = _battle()
    assert chase.on is config.CHASE
    bot.state.upgrades.add(Up.CHARGE)
    assert not chase.on


@pytest.mark.parametrize("snapshot, height", [(True, 10.0), (False, 14.0)])
def test_only_buildings_in_sight_on_the_same_level(snapshot, height):
    pylon = _thing(U.PYLON, 22, 20, hp=400)
    pylon.is_snapshot = snapshot
    bot, chase = _battle(pylon)
    bot.get_terrain_z_height = lambda what: height if what is pylon else 10.0
    assert chase._building(_zealot(20, 20, [])) is None
