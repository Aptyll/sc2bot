"""Small fights before the judge is on: the whole group fights, or the whole group steps back (no game needed)."""

from types import SimpleNamespace as NS

import numpy as np
import pytest
from sc2.data import Race
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.units import Units

from bot import config
from bot.combat import Side
from bot.skirmish import Skirmish, decide, in_front_alone, in_reach, in_the_way

PLACE, MAIN, TOP = Point2((50, 50)), Point2((10, 50)), Point2((20, 50))


def test_the_first_of_three_waits_for_the_others():
    gaps = np.array([4.0, 8.0, 9.0])
    assert in_front_alone(4.0, gaps)
    assert not in_front_alone(8.0, gaps)


def test_nobody_is_alone_in_a_line_or_without_one():
    assert not in_front_alone(5.0, np.array([5.0, 5.8, 6.2]))
    assert not in_front_alone(3.0, np.array([3.0]))


def test_a_fight_that_began_goes_on_a_little_longer():
    assert decide(False, 1.1, 1.1, pressed=False)
    assert not decide(False, 0.95, 1.5, pressed=False)
    assert decide(True, 0.95, 0.95, pressed=False)
    assert not decide(True, 0.8, 0.9, pressed=False)
    assert decide(True, 0.8, 1.5, pressed=False)            # the others are a moment away


def test_at_our_nexus_an_even_fight_is_good_enough():
    assert decide(False, 0.85, 0.85, pressed=True)
    assert not decide(False, 0.6, 0.6, pressed=True)


def test_nobody_runs_after_them():
    assert in_reach(False, 8.0, 40.0)                       # close to our place
    assert in_reach(False, 30.0, 6.0)                       # beside a building of ours
    assert not in_reach(False, 11.0, 12.0)
    assert in_reach(True, 11.0, 12.0)                       # already fighting: a few steps more
    assert not in_reach(True, 16.0, 17.0)


def test_who_would_walk_through_them():
    ours = np.array([[40.0, 50.0], [62.0, 50.0], [55.0, 60.0]])
    theirs, reach = np.array([[45.0, 50.5]]), np.array([4.0])
    assert in_the_way(ours, np.array([50.0, 50.0]), theirs, reach).tolist() == [True, False, False]
    assert in_the_way(np.array([[44.0, 50.0]]), np.array([20.0, 50.0]), theirs, reach).tolist() == [False]      # only leaves it


class _Unit(NS):
    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))

    def target_in_range(self, e):
        return self.distance_to(e) - self.radius - e.radius <= self.ground_range

    def attack(self, target):
        self.did = "attack", getattr(target, "position", target)

    def move(self, target):
        self.did = "move", target

    def hold_position(self):
        self.did = "hold", None

    stop = hold_position

    def __hash__(self):
        return self.tag


def _unit(tag, x, y, type_id=U.STALKER, health=80, shield=80, cooldown=0.0):
    return _Unit(tag=tag, type_id=type_id, position=Point2((x, y)), radius=0.6, health=health, shield=shield, health_max=80, shield_max=80,
                 weapon_cooldown=cooldown, ground_range=0.1 if type_id is U.ZEALOT else 6.0, can_attack=True, ground_dps=10.0,
                 is_flying=False, is_armored=type_id is not U.ZEALOT, did=None)


class _Fight:
    """The part of the army that a skirmish asks. Everybody is worth the same and as strong as its health."""

    def __init__(self, ours, theirs):
        nexus = [_Unit(position=PLACE.offset((-7, 0)), radius=2.75), _Unit(position=MAIN, radius=2.75)]
        bot = self.bot = NS(time=240.0, time_formatted="04:00", in_map_bounds=lambda p: True, in_pathing_grid=lambda p: True,
                            _distance_units_to_pos=lambda units, pos: [u.distance_to(pos) for u in units])
        bot.townhalls = bot.structures = Units(nexus, bot)
        bot.macro = NS(enemy_race=lambda: Race.Protoss, two_gates=NS(above=False))
        bot.start_location, bot.main_base_ramp = MAIN, NS(top_center=TOP.offset((config.SKIRMISH_TOP, 0)))
        self.army = NS(bot=bot, judge=NS(on=False), _seen={}, value=lambda units: 100.0 * len(units), blink_ready=lambda u: False,
                       _side=lambda units, targets: Side(10.0 * len(units), sum(u.health + u.shield for u in units)),
                       _met=lambda units, foes: None, _stalker_target=lambda u, targets: targets.closest_to(u.position), _sentry=lambda *a: None,
                       _each=lambda units, control, target: [control(u) for u in units])
        self.ours, self.theirs = Units(ours, bot), Units(theirs, bot)
        self.skirmish = Skirmish(self.army)

    def look(self, seconds=0.0):
        self.bot.time += seconds
        self.rest = self.skirmish.order(self.ours, self.theirs, PLACE, blink=False)
        return self.skirmish.fighting


def test_nobody_near_leaves_the_usual_rules_alone():
    fight = _Fight([_unit(1, 50, 50)], [_unit(2, 90, 50)])
    assert not fight.look() and fight.rest is None


def test_four_come_out_against_two_and_all_of_them_go():
    ours = [_unit(i, 48, 46 + 2 * i) for i in range(4)]
    fight = _Fight(ours, [_unit(10, 58, 50), _unit(11, 58, 52)])
    assert fight.look()
    assert all(u.did[0] == "attack" for u in ours)
    assert not fight.rest


def test_four_against_five_go_home_and_shoot_only_what_is_in_range():
    ours = [_unit(0, 62, 50), _unit(1, 70, 50), _unit(2, 60, 48), _unit(3, 60, 52)]
    fight = _Fight(ours, [_unit(10 + i, 77, 46 + 2 * i) for i in range(5)])
    assert not fight.look()
    assert ours[0].did == ("move", PLACE)                   # nobody in its range
    assert ours[1].did[0] == "attack"                       # a shot that is ready costs no time...
    ours[1].weapon_cooldown = 20
    fight.look(0.1)
    assert ours[1].did == ("move", PLACE)                   # ...but it doesn't stay for the next one


def test_far_weaker_everybody_goes_up_the_ramp_and_nobody_through_them():
    ours = [_unit(0, 29, 50), _unit(1, 70, 50, cooldown=20)]
    fight = _Fight(ours, [_unit(10 + i, 40, 46 + 2 * i) for i in range(5)])
    fight.look()
    fight.look(0.1)
    assert ours[0].did == ("move", TOP)
    assert ours[1].did[0] == "hold"                         # they stand between it and the ramp
    ours[1].position = Point2((49, 50))
    fight.look(0.1)
    assert ours[1].did[0] == "move" and ours[1].did[1].x > 49


def test_the_first_one_steps_back_while_it_reloads_when_the_others_are_not_there_yet():
    first = _unit(0, 52, 50, cooldown=20)
    ours = [first] + [_unit(i, 46, 46 + 2 * i) for i in range(1, 5)]
    fight = _Fight(ours, [_unit(10 + i, 58, 48 + 2 * i) for i in range(3)])
    assert fight.look()
    assert first.did[0] == "move" and first.did[1].x < 52


def test_hurt_ones_leave_only_while_the_others_are_strong_enough():
    hurt = _unit(0, 52, 50, health=20, shield=0, cooldown=20)
    strong = _Fight([hurt] + [_unit(i, 52, 44 + 2 * i) for i in range(1, 6)], [_unit(10, 58, 48), _unit(11, 58, 50)])
    strong.look()
    assert hurt.did[0] == "move" and hurt.did[1].x < 43     # behind our nexus
    hurt.shield, hurt.position = 60, Point2((38, 50))
    strong.look(20)
    assert hurt.tag not in strong.skirmish._hurt            # its shields are back
    few = _Fight([_unit(0, 52, 50, health=20, shield=0, cooldown=20), _unit(1, 52, 52)], [_unit(10, 58, 48), _unit(11, 58, 50)])
    few.look()
    assert not few.skirmish._may_rest


def test_whoever_stepped_out_of_sight_still_counts():
    ours = [_unit(i, 50, 46 + 2 * i) for i in range(3)]
    fight = _Fight(ours, [_unit(10, 58, 50)])
    fight.army._seen = {20 + i: (_unit(20 + i, 64, 48 + i), 236.0) for i in range(5)}
    assert not fight.look()


@pytest.mark.parametrize("switch, judge, race, on", [(True, False, Race.Protoss, True), (False, False, Race.Protoss, False),
                                                     (True, True, Race.Protoss, False), (True, False, Race.Zerg, False),
                                                     (True, False, Race.Random, False)])
def test_when_it_is_on(monkeypatch, switch, judge, race, on):
    monkeypatch.setattr(config, "SKIRMISH", switch)
    fight = _Fight([], [])
    fight.army.judge.on = judge
    fight.skirmish.bot.macro.enemy_race = lambda: race
    assert fight.skirmish.on() == on
    fight.skirmish.bot.macro.two_gates.above = True         # we wait on top of our ramp: bot/two_gates.py says when we go down
    assert not fight.skirmish.on()
