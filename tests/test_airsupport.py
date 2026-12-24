"""How our Tempests fight other flyers: from the edge of their range, back while they reload, all at the big ship that is closest to its end."""

import math
from types import SimpleNamespace as NS

import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.airsupport import AirSupport

RADIUS = {U.TEMPEST: 1.125, U.BATTLECRUISER: 1.25, U.VIKINGFIGHTER: 0.75, U.MARINE: 0.375, U.OVERLORD: 1.0}
REACH_UP = {U.TEMPEST: 13.0, U.VIKINGFIGHTER: 9.0, U.MARINE: 5.0}      # the game lists no weapon for a Battlecruiser


class Thing:
    def __init__(self, tag, kind, x, y=50.0, health=500.0, cooldown=0.0):
        self.tag, self.type_id, self.position, self.health, self.shield, self.weapon_cooldown = tag, kind, Point2((x, y)), health, 0.0, cooldown
        self.radius, self.air_range = RADIUS[kind], REACH_UP.get(kind, 0.0)
        self.can_attack_air, self.is_flying, self.is_massive = self.air_range > 0, kind is not U.MARINE, kind in (U.TEMPEST, U.BATTLECRUISER)
        self.health_max, self.shield_max = 500.0, 0.0
        self.can_be_attacked, self.orders = True, []

    def distance_to(self, other):
        return math.dist(self.position, getattr(other, "position", other))

    def attack(self, target):
        self.orders.append(("attack", target.tag))

    def move(self, where):
        self.orders.append(("move", where))


@pytest.fixture
def order():
    def ask(u, *enemies):
        bot = NS(enemy_units=enemies, army=NS(rally_point=lambda: Point2((10, 50))), state=NS(game_loop=0),
                 game_info=NS(playable_area=NS(x=0, y=0, width=200, height=200)))
        return AirSupport(bot)._tempest(u), u.orders

    return ask


def test_a_tempest_shoots_a_ship_from_further_away_than_a_ship_shoots(order):
    assert order(Thing(1, U.TEMPEST, 50), Thing(9, U.BATTLECRUISER, 65)) == (True, [("attack", 9)])
    assert order(Thing(1, U.TEMPEST, 50), Thing(9, U.BATTLECRUISER, 69)) == (True, [("attack", 9)])      # a few steps closer
    assert order(Thing(1, U.TEMPEST, 50), Thing(9, U.BATTLECRUISER, 80)) == (False, [])                   # goes on with the army


def test_it_steps_back_while_it_reloads(order):
    done, orders = order(Thing(1, U.TEMPEST, 50, cooldown=30), Thing(9, U.BATTLECRUISER, 60))
    assert done and orders[0][0] == "move" and orders[0][1].x < 50
    assert order(Thing(1, U.TEMPEST, 50, cooldown=30), Thing(9, U.BATTLECRUISER, 65)) == (True, [("attack", 9)])      # far enough from it
    assert order(Thing(1, U.TEMPEST, 50), Thing(9, U.BATTLECRUISER, 60)) == (True, [("attack", 9)])                   # shoot first


def test_marines_below_the_ships_count_too_and_a_hurt_one_leaves(order):
    ship, marine = Thing(9, U.BATTLECRUISER, 65), Thing(8, U.MARINE, 60)
    assert order(Thing(1, U.TEMPEST, 50, cooldown=30), ship, marine)[1][0][0] == "move"
    assert order(Thing(1, U.TEMPEST, 50), ship, marine) == (True, [("attack", 9)])
    assert order(Thing(1, U.TEMPEST, 50, health=100), ship, marine)[1][0][0] == "move"
    assert order(Thing(1, U.TEMPEST, 50, health=100), ship) == (True, [("attack", 9)])      # nobody near who could hit it


def test_all_at_the_big_ship_that_is_closest_to_its_end(order):
    enemies = Thing(7, U.BATTLECRUISER, 62, health=550), Thing(8, U.BATTLECRUISER, 64, health=120), Thing(9, U.VIKINGFIGHTER, 60, health=20)
    assert order(Thing(1, U.TEMPEST, 50), *enemies) == (True, [("attack", 8)])
    assert order(Thing(1, U.TEMPEST, 50), enemies[2]) == (True, [("attack", 9)])


def test_what_does_not_fly_or_does_no_harm_is_left_to_the_old_rules(order):
    assert order(Thing(1, U.TEMPEST, 50), Thing(9, U.MARINE, 55), Thing(8, U.OVERLORD, 58)) == (False, [])
    assert order(Thing(1, U.TEMPEST, 50), Thing(9, U.VIKINGFIGHTER, 67)) == (False, [])                  # doesn't run after a Viking
    assert config.TEMPEST_STEP_UP > 0
