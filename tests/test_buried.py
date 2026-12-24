"""Burrowed lurkers: where they are, and who stays away from them (bot/buried.py)."""

from types import SimpleNamespace as NS

import numpy as np
import pytest
from sc2.ids.effect_id import EffectId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.army import Army
from bot.buried import Buried, follow, nests, origin, steps_out, way

# Spines of a lurker at (67.84, 93.70), in the order of the 4.10 client.
LINE = [(67.22 - 0.61 * i, 94.49 + 0.7925 * i) for i in range(9)]


class Few(list):
    amount = property(len)

    def of_type(self, types):
        return Few(u for u in self if u.type_id in types)

    def filter(self, f):
        return Few(u for u in self if f(u))

    def closer_than(self, r, u):
        return Few(e for e in self if e.position.distance_to(u.position) < r)

    def closest_to(self, p):
        return min(self, key=lambda e: e.position.distance_to(getattr(p, "position", p)))

    def closest_distance_to(self, p):
        return min(e.position.distance_to(p) for e in self)


def unit(kind, x, y, tag=1, **more):
    u = NS(type_id=kind, position=Point2((x, y)), tag=tag, radius=0.6, is_flying=False, is_hallucination=False, is_revealed=False,
           orders=[], can_be_attacked=True, health=80, shield=80, **{"ground_range": 9.0, "range": 6.0, **more})
    u.distance_to = lambda p: u.position.distance_to(getattr(p, "position", p))
    u.move = u.orders.append
    u.attack = lambda e: u.orders.append(e)
    u.hold_position = lambda: u.orders.append("hold")
    u.target_in_range = lambda e, bonus=0: u.distance_to(e) <= u.range + bonus + u.radius + e.radius
    return u


def spines(line=LINE):
    return NS(id=EffectId.LURKERMP, is_mine=False, _proto=NS(pos=[NS(x=x, y=y) for x, y in line]))


def world(time=600.0, enemies=(), ours=(), effects=()):
    bot = NS(time=time, time_formatted="10:00", enemy_units=Few(enemies), units=Few(ours), state=NS(effects=list(effects)),
             start_location=Point2((20, 100)), game_info=NS(pathing_grid=NS(data_numpy=np.ones((200, 200)))))
    bot.townhalls = NS(empty=False, closest_to=lambda p: NS(position=bot.start_location))
    bot.main_base_ramp = NS(top_center=bot.start_location)
    bot.army = NS(units=lambda: Few(u for u in bot.units if u.type_id is not U.OBSERVER), detached={}, _dps=lambda e, u: e.dps,
                  enemy_fighters=lambda: bot.enemy_units, rally_point=lambda: Point2((0, 0)))
    return bot


def test_the_lurker_sits_one_cell_before_its_first_spine():
    assert origin(LINE) == pytest.approx((67.84, 93.70), abs=0.02)


def test_remembers_one_that_burrowed_in_sight():
    bot = world(enemies=[unit(U.LURKERMPBURROWED, 60, 60, tag=7)])
    b = Buried(bot)
    b.update()
    assert b.hidden()                     # still on the list, but it is digging
    bot.enemy_units[0].is_revealed = True
    b.update()
    assert not b.hidden()                 # an observer shows it
    bot.enemy_units, bot.time = Few(), 602.0
    b.update()
    assert [s.position for s in b.hidden()] == [Point2((60, 60))]
    bot.time += config.BURIED_SECONDS
    b.update()
    assert not b.spots


def test_spines_of_one_lurker_are_one_place():
    bot = world(effects=[spines(), spines([(p[0] + 0.1, p[1]) for p in LINE])])
    b = Buried(bot)
    b.update()
    assert len(b.hidden()) == 1 and b.hidden()[0].reach == 9


def test_forgets_a_place_an_observer_looks_at():
    bot = world(effects=[spines()])
    b = Buried(bot)
    b.update()
    bot.state.effects, bot.time = [], 610.0
    bot.units = Few([unit(U.OBSERVER, 70, 99)])
    b.update()
    assert not b.spots


def test_one_that_walks_again_is_no_longer_there():
    bot = world(effects=[spines()])
    b = Buried(bot)
    b.update()
    bot.state.effects, bot.enemy_units = [], Few([unit(U.LURKERMP, 67.5, 93.5, tag=9)])
    b.update()
    assert not b.spots


@pytest.mark.parametrize("dps,leaves", [(0, True), (config.BURIED_DPS + 1, False)])
def test_who_stands_in_its_reach_steps_out_unless_the_others_hurt_more(dps, leaves):
    ours = unit(U.STALKER, 62, 100, tag=2)
    bot = world(ours=[ours], enemies=[unit(U.HYDRALISK, 61, 97, tag=3, dps=dps)], effects=[spines()])
    b = Buried(bot)
    b.update()
    b.step()
    assert bool(ours.orders) == leaves
    if leaves:
        lurker = Point2((67.84, 93.70))
        assert ours.orders[0].distance_to(lurker) > ours.position.distance_to(lurker) + 2


def test_everybody_beside_the_same_lurkers_does_the_same():
    # 4 lurkers, 6 hydralisks and 20 stalkers: those at the edge went in while the others stepped out, until all were dead.
    four = [unit(U.LURKERMPBURROWED, x, 60, tag=10 + x) for x in (60, 62, 64, 66)]
    edge, middle = unit(U.STALKER, 51, 60, tag=2), unit(U.STALKER, 56, 60, tag=3)
    hydras = [unit(U.HYDRALISK, 57, 58 + i, tag=20 + i, dps=20.0) for i in range(6)]
    bot = world(ours=[edge, middle], enemies=four + hydras)
    b = Buried(bot)
    b.update()
    bot.enemy_units, bot.time = Few(hydras), 602.0
    b.update()
    b.step()
    assert config.BURIED_DPS < 6 * 20.0 and edge.orders and middle.orders
    hydras += [unit(U.HYDRALISK, 58, 50 + i, tag=40 + i, dps=20.0) for i in range(20)]
    edge.orders.clear(), middle.orders.clear()
    bot.enemy_units = Few(hydras)
    b.step()
    assert not edge.orders and not middle.orders


def test_an_observer_looks_from_as_far_away_as_shows_them_all():
    lurkers = [unit(U.LURKERMPBURROWED, x, 60, tag=x, is_cloaked=True) for x in (60, 64)]
    templar = unit(U.DARKTEMPLAR, 90, 60, tag=5, is_cloaked=True)
    ours = [unit(U.STALKER, 50, 60, tag=1), unit(U.STALKER, 88, 60, tag=2)]
    bot = world(ours=ours, enemies=[*lurkers, templar])
    bot.structures, bot.buried = [], Buried(bot)
    bot.buried.update()
    army = Army.__new__(Army)
    army.bot, army.detached, army.enemy_fighters = bot, {}, lambda: bot.enemy_units
    army.units = lambda: Few(ours)
    assert army.blind_spots() == [(Point2((62, 60)), config.BURIED_SEEN - 2), (Point2((90, 60)), 0.0)]
    ours[0].position = Point2((20, 60))       # nobody of us is near the lurkers
    assert army.blind_spots() == [(Point2((90, 60)), 0.0)]


def test_lurkers_close_to_each_other_are_one_nest():
    assert nests([(0, 0), (30, 0), (9, 0), (18, 0), (39, 0)]) == [0, 1, 0, 0, 1]
    assert nests([]) == []


def test_the_way_out_goes_round_a_wall():
    walk = np.ones((40, 40), dtype=bool)
    walk[0:30, 20] = False                        # a cliff, open above y = 30
    zone = [(26.0, 10.0, 8.0)]
    steps, _ = steps_out(walk, zone, (5, 10))
    cell = (22, 10)                               # 2 cells from the cliff, our main is behind it
    for _ in range(40):
        cell = follow(steps, cell, 1)
    assert steps[cell[1], cell[0]] == 0 and np.hypot(cell[0] + 0.5 - 26, cell[1] + 0.5 - 10) >= 8


def test_everyone_leaves_to_our_side():
    walk = np.zeros((20, 60), dtype=bool)
    walk[8:12, :] = True                          # a corridor, our main on the left
    steps, _ = steps_out(walk, [(30.0, 10.0, 9.0)], (2, 10))
    assert follow(steps, (34, 10), 60)[0] < 30    # though the other end is closer
    assert (steps[8:12, 40:] >= 0).all()


def test_nobody_walks_past_the_lurkers_to_get_to_our_side():
    walk = np.ones((40, 80), dtype=bool)
    both = steps_out(walk, [(40.0, 20.0, 30.0)], (75, 20))      # as wide as the map: our main is on the right
    to = {x: follow(way(*both, (x, 20)), (x, 20), 3)[0] for x in (13, 38, 42, 66)}
    assert to == {13: 10, 38: 41, 42: 45, 66: 69}       # at the outer edge it goes left, in the middle to our side


@pytest.mark.parametrize("hydra,does", [
    (52.0, "shoots"),       # between the lurkers, but in range from here
    (57.0, "goes out"),     # further in: nobody goes after it
    (38.0, "goes for it"),  # it came out to us
])
def test_who_is_out_of_their_reach_does_not_walk_in(hydra, does):
    ours, foe = unit(U.STALKER, 48, 60, tag=2, ground_range=6.0), unit(U.HYDRALISK, hydra, 60, tag=3, dps=20.0, range=1.0)
    bot = world(ours=[ours], enemies=[unit(U.LURKERMPBURROWED, 60, 60, tag=7), foe])
    b = Buried(bot)
    b.update()
    bot.enemy_units, bot.time = Few([foe]), 602.0
    b.update()
    b.step()
    if does != "goes out":
        assert ours.orders == [foe]
        return
    assert ours.orders[0].x < 48            # some cells beyond their reach, so that those behind it get out too
    ours.position = Point2((45.5, 60.5))
    ours.orders.clear()
    b.step()
    assert ours.orders == ["hold"]
    foe.range = 20.0
    ours.orders.clear()
    b.step()
    assert ours.orders[0].x < 45            # it is shot at and can't shoot back


def test_a_strike_and_flyers_go_on():
    a, f = unit(U.STALKER, 62, 100, tag=2), unit(U.VOIDRAY, 62, 100, tag=4)
    f.is_flying = True
    bot = world(ours=[a, f], effects=[spines()])
    bot.army.detached = {2: "strike"}
    b = Buried(bot)
    b.update()
    b.step()
    assert not a.orders and not f.orders
