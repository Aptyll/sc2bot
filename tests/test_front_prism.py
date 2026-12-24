"""The warp prism that flies with our attacks (bot/front_prism.py): where it hovers, when it opens, whose units arrive (no game needed)."""

import asyncio
import math
from types import SimpleNamespace as NS

import numpy as np
import pytest
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.units import Units

from bot import config
from bot.front_prism import FIELD, FrontPrism, landing_grid, places_behind
from bot.strike import ROLE, Phase

HOME, BASE = Point2((20, 50)), Point2((100, 50))


class Thing:
    """A unit, ours or theirs."""
    radius, shield_percentage, is_ready, can_attack_air, health, shield = 0.6, 1.0, True, False, 80, 100

    def __init__(self, tag, at, type_id=U.STALKER, **more):
        self.tag, self.position, self.type_id, self.orders = tag, Point2(at), type_id, []
        self.__dict__.update(more)

    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))

    def move(self, where):
        self.orders.append(("move", Point2(where)))

    def __call__(self, ability):
        self.orders.append(ability)


OPEN, FOLD = AbilityId.MORPH_WARPPRISMPHASINGMODE, AbilityId.MORPH_WARPPRISMTRANSPORTMODE


@pytest.fixture
def game():
    """20 Stalkers attack a base 80 cells from home, 10 stay there. 10 gateways are ready and there is money for them."""
    bot = NS(time=600.0, time_formatted="10:00", minerals=2000, supply_left=20)
    bot._distance_units_to_pos = lambda units, to: [u.distance_to(to) for u in units]
    army = NS(detached={}, ours=[], foes=[], buildings=[], raid=0.0, attack_spot=BASE)
    army.out = [Thing(i, (88 + i % 5, 48 + i // 5)) for i in range(20)]
    army.ours = army.out + [Thing(100 + i, (20 + i, 50)) for i in range(10)]
    army.detached = {u.tag: ROLE for u in army.out}
    army.units = lambda: Units(army.ours, bot)
    army.enemy_fighters, army.forts = lambda: army.foes, lambda: army.buildings
    army._body = lambda units: list(units)
    army.rally_point = lambda: HOME
    army.attacking = lambda: False
    army.guarded = None
    army.regroup, army.flak = NS(active=False), NS(spot=lambda: None)
    bot.recon = NS(air_threats=lambda: [])
    army.packs = NS(tags=set(), add=lambda tags: army.packs.tags.update(tags))
    joined = []
    army.strike = NS(attacking=True, phase=Phase.ATTACK, target=BASE, pressing=False, raid_value=0.0, joined=joined,
                     units=lambda: Units([u for u in army.ours if army.detached.get(u.tag) == ROLE], bot),
                     join=lambda new: (joined.extend(new), army.detached.update({u.tag: ROLE for u in new})))
    y, x = np.mgrid[:100, :140]
    army.posts = NS(ground=NS(map=NS(distance=lambda p: np.hypot(x + 0.5 - p[0], y + 0.5 - p[1]))))
    bot.army, bot.scouting = army, NS(enemy_main_guess=Point2((130, 50)))
    gates = Units([Thing(200 + i, (15, 40 + i), U.WARPGATE) for i in range(10)], bot)
    bot.structures = lambda kind: NS(ready=gates)
    return bot


def fly(bot, at=(82, 50), kind=U.WARPPRISM, **more):
    front, prism = FrontPrism(bot), Thing(1000, at, kind, radius=0.9, **more)
    return front, prism


def test_straight_behind_the_attack_comes_first():
    places = places_behind((50, 50), (60, 50), (8.0, 6.0))
    assert places[0] == (42, 50) and places[1] == (44, 50)
    assert all(x <= 50.01 for x, _ in places)       # never between us and them


def test_new_units_have_room_and_the_first_ones_stand_closest_to_the_fight():
    grid = landing_grid((50, 50), (70, 50))
    assert len(grid) >= 12
    assert all(math.dist(p, (50, 50)) < FIELD for p in grid)
    assert min(math.dist(a, b) for a in grid for b in grid if a != b) >= 1.25       # a stalker is 1.25 wide
    assert grid[0][0] > grid[-1][0]


def test_without_an_attack_it_is_free_for_probes(game):
    game.army.strike.attacking = False
    front, prism = fly(game)
    assert not front.step(prism) and not prism.orders and not front.with_attack


def test_it_folds_when_the_attack_is_over(game):
    game.army.strike.attacking = False
    front, prism = fly(game, kind=U.WARPPRISMPHASING)
    assert front.step(prism) and prism.orders == [FOLD]


@pytest.fixture
def fight(game):
    """Two Roaches meet the attack."""
    game.army.foes = [Thing(300 + i, (97, 49 + 2 * i), U.ROACH) for i in range(2)]
    return game


def test_on_the_way_it_only_follows(game):
    game.army.strike.target = Point2((135, 50))
    front, prism = fly(game, at=(60, 50))
    assert front.step(prism)
    (order, where), = prism.orders
    assert order == "move" and where.distance_to(Point2((82, 50))) < 2
    assert not front.holding()          # units made at home now walk after them


def test_it_stays_shut_while_the_attack_gathers_at_home(game):
    game.army.strike.phase = Phase.GATHER
    for u in game.army.out:
        u.position = Point2((u.position.x - 66, u.position.y))
    front, prism = fly(game, at=(14, 50))
    for _ in range(3):
        assert front.step(prism) and OPEN not in prism.orders and not front.holding()
        game.time += 1.0


def test_it_opens_where_the_fight_is(fight):
    front, prism = fly(fight)
    front.step(prism)
    assert prism.orders == [OPEN]


def test_it_opens_at_a_base_nobody_defends_once_the_attack_stands_there(game):
    front, prism = fly(game)
    front.step(prism)
    assert OPEN not in prism.orders     # it would be left behind
    game.time += 1.0
    front.step(prism)
    assert prism.orders[-1] == OPEN


def test_the_gateways_wait_for_it_but_not_for_long(fight):
    front, prism = fly(fight, at=(75, 50))
    front.step(prism)
    assert OPEN not in prism.orders and front.holding()
    fight.time += config.FRONT_PRISM_WAIT + 0.1
    front.step(prism)
    assert not front.holding()
    prism.position = Point2((82, 50))
    front.step(prism)
    assert prism.orders[-1] == OPEN and front.holding()
    prism.type_id = U.WARPPRISMPHASING
    fight.time += 5.0
    front.step(prism)
    assert not front.holding()          # open: they get a place, or warp in at home


def test_they_wait_when_units_still_stand_in_the_field(fight):
    async def full(ability, places):
        return [False] * len(places)

    fight.client = NS(_query_building_placement_fast=full)
    front, prism = fly(fight, kind=U.WARPPRISMPHASING)
    for seconds, waits in ((0.0, True), (config.FRONT_PRISM_WAIT - 1, True), (1.1, False)):
        fight.time += seconds
        front.step(prism)
        assert asyncio.run(front.landing_spots()) == [] and front.holding() is waits


def test_nobody_waits_for_a_prism_that_is_far_away(fight):
    front, prism = fly(fight, at=(40, 50))
    front.step(prism)
    assert not front.holding() and prism.orders


def test_nothing_stops_it_while_it_opens(fight):
    # A move order did: in its first game it began to open 25 times in six seconds behind an attack that walked on.
    game = fight
    front, prism = fly(game)
    front.step(prism)
    for u in game.army.out:
        u.position = Point2((u.position.x + 6, u.position.y))
    game.time += 1.0
    assert front.step(prism) and prism.orders == [OPEN]
    game.army.foes = [Thing(300, (82, 53), U.VIKINGFIGHTER, can_attack_air=True, air_range=9.0)]
    front.step(prism)
    assert prism.orders[-1][0] == "move"        # but it doesn't stay to be shot


@pytest.mark.parametrize("change", [
    lambda bot: setattr(bot, "minerals", 250),
    lambda bot: setattr(bot, "structures", lambda kind: NS(ready=Units([], bot))),
    lambda bot: setattr(bot.army.strike, "raid_value", 500.0),                          # home needs them
    lambda bot: setattr(bot.army, "ours", bot.army.ours[:23]),                          # only three units at home
    lambda bot: setattr(bot.army.regroup, "active", True)])
def test_it_stays_shut_when_nobody_could_come(fight, change):
    change(fight)
    front, prism = fly(fight)
    front.step(prism)
    assert OPEN not in prism.orders and not front.holding()


def test_it_keeps_out_of_reach_of_what_shoots_up(game):
    game.army.foes = [Thing(300, (80, 50), U.VIKINGFIGHTER, can_attack_air=True, air_range=9.0)]
    front, prism = fly(game, at=(70, 50))
    front.step(prism)
    assert front._spot.distance_to(game.army.foes[0]) > 9.6 and OPEN not in prism.orders


def test_it_keeps_away_from_turrets(game):
    game.recon.air_threats = lambda: [(Point2((80, 50)), 8.0)]
    front, prism = fly(game, at=(70, 50))
    front.step(prism)
    assert front._spot.distance_to(Point2((80, 50))) > 8.0 and OPEN not in prism.orders


def test_hurt_it_goes_home_until_its_shield_is_back(fight):
    front, prism = fly(fight, shield_percentage=0.2)
    assert front.step(prism) and prism.orders == [("move", HOME)] and not front.holding()
    prism.shield_percentage = 0.6
    front.step(prism)
    assert prism.orders[-1] == ("move", HOME)
    prism.shield_percentage = 0.9
    front.step(prism)
    assert prism.orders[-1] == OPEN


def test_it_does_not_open_while_something_unseen_shoots_at_it(fight):
    front, prism = fly(fight, at=(78, 50))
    front.step(prism)
    prism.position, prism.shield = Point2((82, 50)), 80
    front.step(prism)
    assert OPEN not in prism.orders
    fight.time += 2.1
    front.step(prism)
    assert prism.orders[-1] == OPEN


def test_not_on_ground_without_a_way_to_the_fight(game):
    away = np.full((100, 140), np.inf)
    game.army.posts.ground.map.distance = lambda p: away
    front, prism = fly(game)
    front.step(prism)
    assert OPEN not in prism.orders


def test_new_units_belong_to_the_attack(game):
    new = Thing(500, (82, 51), is_ready=False)
    game.army.ours.append(new)
    front, prism = fly(game, kind=U.WARPPRISMPHASING)
    front.step(prism)
    assert game.army.strike.joined == [new] and front.brought == 1 and not prism.orders
    front.step(prism)
    assert front.brought == 1       # counted once


def test_new_units_follow_an_attack_of_everyone_at_once(game):
    army = game.army
    army.strike.attacking, army.attacking, army.detached = False, lambda: True, {}
    army.ours = [*army.out, Thing(500, (82, 51), is_ready=False)]
    front, prism = fly(game, kind=U.WARPPRISMPHASING)
    front.step(prism)
    assert 500 in army.packs.tags


@pytest.mark.parametrize("at, shield, coming, folds", [
    ((82, 50), 1.0, False, False),
    ((60, 50), 1.0, False, True),       # the attack has moved on
    ((60, 50), 1.0, True, False),       # but not while somebody arrives
    ((82, 50), 0.3, True, True)])       # they would be lost with it
def test_when_it_folds(game, at, shield, coming, folds):
    game.army.foes = [Thing(300, (84, 50), U.MARINE, can_attack_air=True, air_range=5.0)] if shield < 1 else []
    if coming:
        game.army.ours.append(Thing(500, (at[0], at[1] + 1), is_ready=False))
    front, prism = fly(game, at=at, kind=U.WARPPRISMPHASING, shield_percentage=shield)
    front.step(prism)
    assert (FOLD in prism.orders) is folds


def test_where_new_units_land(game):
    async def free(ability, places):
        return [p.x < 82 for p in places]

    game.client = NS(_query_building_placement_fast=free)
    front, prism = fly(game, kind=U.WARPPRISMPHASING)
    assert asyncio.run(front.landing_spots()) == []         # not open yet
    front.step(prism)
    spots = asyncio.run(front.landing_spots())
    assert spots and all(p.x < 82 for p in spots)


def test_it_can_be_switched_off(game, monkeypatch):
    monkeypatch.setattr(config, "FRONT_PRISM", False)
    front, prism = fly(game)
    assert not front.step(prism)
