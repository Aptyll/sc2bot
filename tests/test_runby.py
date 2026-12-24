"""Zealot raids at full supply: when they leave, where they go, what they hit."""

import math
from types import SimpleNamespace as NS

import numpy as np
import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId as Up
from sc2.position import Point2
from sc2.units import Units

from bot import config
from bot.army import Army, Mode
from bot.runby import ROLE, Runby, base_score, crowds
from bot.scouting import Sighting
from bot.split import Ground

HOME, NATURAL, FAR = Point2((20, 100)), Point2((120, 150)), Point2((180, 40))
VALUE = {U.ZEALOT: 100.0, U.SCV: 50.0, U.COMMANDCENTER: 400.0, U.MARAUDER: 125.0, U.MARINE: 50.0}
GROUND = Ground(np.ones((200, 200), dtype=bool), HOME, (190, 190))


class Fake:
    is_flying, is_visible, can_be_attacked, is_ready = False, True, True, True
    health, shield, health_percentage, radius = 100, 0, 1.0, 0.5

    def __init__(self, tag, kind, at):
        self.tag, self.type_id, self.position, self.orders = tag, kind, Point2(at), []

    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))

    def move(self, where):
        self.orders.append(("move", where))

    def attack(self, what):
        self.orders.append(("attack", what))


def an_army(zealots=10, minerals=3000, supply=200, theirs=(), upgrades=(Up.CHARGE,)):
    """Full supply at home. theirs: (kind, where) of their fighters, seen just now. They have two bases."""
    army = Army.__new__(Army)
    halls = {i: NS(type_id=U.COMMANDCENTER, position=p) for i, p in enumerate((NATURAL, FAR))}
    units = {100 + i: Sighting(kind, Point2(at), 700.0, VALUE[kind]) for i, (kind, at) in enumerate(theirs)}
    army.bot = NS(time=700.0, time_formatted="11:40", supply_used=supply, minerals=minerals, enemy_units=[], enemy_structures=[],
                  state=NS(upgrades=set(upgrades), dead_units=set()),
                  calculate_unit_value=lambda kind: NS(minerals=VALUE[kind], vespene=0),
                  scouting=NS(units=units, structures=halls, enemy_main_guess=Point2((190, 190)), army_located=lambda seconds: True))
    ours = Units([Fake(i, U.ZEALOT, HOME) for i in range(zealots)], army.bot)
    army.units, army.rally_point = lambda: ours, lambda: HOME
    army.value = lambda group: sum(VALUE[u.type_id] for u in group)
    army._enemies_around = lambda where, radius, memory=None: [
        NS(type_id=s.type_id) for s in units.values() if s.position.distance_to(where) < radius]
    army.detached, army.mode, army.strike, army.posts = {}, Mode.DEFEND, NS(outnumbered=True), NS(ground=GROUND)
    army.held_supply = army.immortal_supply = lambda: 0
    army.runby = Runby(army)
    return army


def play(army, seconds, calm=True, every=0.5):
    for _ in range(round(seconds / every)):
        army.runby.step(calm)
        army.bot.time += every


def orders(army):
    return [u.orders[-1] for u in army.units()]


# ------------------------------------------------------------------ pure --
def test_single_units_are_no_crowd():
    seen = [((10, 10), 500), ((12, 10), 500), ((50, 50), 900)]
    assert crowds(seen, 950) == [(10.0, 10.0), (12.0, 10.0)]
    assert crowds([], 100) == []


def test_which_base_is_worth_a_raid():
    assert base_score(20.0, 100.0, 0.0, 0, False) is None               # their army stands next to it
    assert base_score(60.0, math.inf, 0.0, 0, False) is None            # no way around their army
    best = base_score(70.0, 100.0, 0.0, 0, False)
    assert best > base_score(40.0, 100.0, 0.0, 0, False)
    assert best > base_score(70.0, 100.0, 1.0, 0, False)                # a few units guard it
    assert best > base_score(70.0, 100.0, 0.0, 2, False)                # bunkers
    assert best > base_score(70.0, 100.0, 0.0, 0, True)                 # their main
    assert base_score(None, 100.0, 0.0, 0, False) is not None           # we don't know where they are: go anyway


def test_the_way_leads_around_their_army():
    army_at = (100.0, 100.0)
    ground = GROUND.without([(army_at, 13.0)])
    way = ground.walk_between((20, 100), (180, 100))
    assert way and min(math.dist(p, army_at) for p in way) >= 12.5
    assert min(math.dist(p, army_at) for p in GROUND.walk_between((20, 100), (180, 100))) < 2
    assert GROUND.walk[100, 100]                                        # the usual ground is untouched


# ------------------------------------------------------------- when they go --
@pytest.mark.parametrize("change", [
    dict(minerals=1000), dict(supply=170), dict(upgrades=()), dict(zealots=5)])
def test_they_stay_at_home(change):
    army = an_army(**change)
    play(army, 40)
    assert not army.detached and army.runby.times == 0


def test_they_stay_while_we_are_attacked_or_attack():
    for change in ({"calm": False}, {"mode": Mode.ATTACK}, {"outnumbered": False}):
        army = an_army()
        army.mode = change.get("mode", army.mode)
        army.strike.outnumbered = change.get("outnumbered", True)
        play(army, 40, change.get("calm", True))
        assert not army.detached


def test_full_and_rich_sends_them_all_to_the_base_far_from_their_army():
    army = an_army(theirs=[(U.MARAUDER, NATURAL)] * 20)
    play(army, config.RUNBY_WAIT - 1)
    assert not army.detached                                            # an attack of everyone gets the first chance
    play(army, 3)
    assert list(army.detached.values()) == [ROLE] * 10
    assert army.runby.goal == FAR and army.runby.times == 1
    assert all(kind == "move" for kind, _ in orders(army))


def test_places_kept_for_other_units_count_as_taken():
    army = an_army(supply=165)
    army.held_supply, army.immortal_supply = lambda: 10, lambda: 20
    play(army, config.RUNBY_WAIT + 2)
    assert army.runby.times == 1


def test_no_more_than_the_bank_replaces():
    army = an_army(zealots=20, minerals=1750)
    play(army, config.RUNBY_WAIT + 2)
    assert len(army.detached) == 14 - 2 == config.RUNBY_MOST
    army = an_army(zealots=20, minerals=1500)
    army.runby._start()
    assert len(army.detached) == config.RUNBY_MOST


def test_an_attack_on_us_calls_them_back_only_before_they_left():
    army = an_army()
    army.units()[0].position = Point2((60, 100))        # one is late: they wait for it
    army.units()[1].position = army.units()[2].position = Point2((60, 100))
    play(army, config.RUNBY_WAIT + 2)
    assert army.detached and not army.runby._left
    play(army, 1, calm=False)
    assert not army.detached and army.runby.goal is None

    army = an_army()
    play(army, config.RUNBY_WAIT + 2)
    assert army.runby._left
    play(army, 5, calm=False)
    assert army.detached


def test_nowhere_to_go():
    army = an_army(theirs=[(U.MARAUDER, NATURAL)] * 20 + [(U.MARAUDER, FAR)] * 20)
    play(army, 40)
    assert not army.detached and army.runby.times == 0


# --------------------------------------------------------------- what they do --
def at_their_base(theirs=()):
    army = an_army(theirs=[(U.MARAUDER, NATURAL)] * 20 + list(theirs))
    play(army, config.RUNBY_WAIT + 2)
    for u in army.units():
        u.position = Point2((FAR.x - 5, FAR.y))
    hall = Fake(900, U.COMMANDCENTER, FAR)
    army.bot.enemy_structures = [hall]
    return army, hall


def test_workers_first_then_the_townhall():
    army, hall = at_their_base()
    scvs = [Fake(500 + i, U.SCV, (FAR.x + 6, FAR.y + i)) for i in range(3)]
    army.bot.enemy_units = scvs
    army.runby.step(True)
    prey = [what for _, what in orders(army)]
    assert all(prey.count(w) == 2 for w in scvs) and prey.count(hall) == 4      # two for each, the others start with the townhall
    army.bot.enemy_units = [Fake(600, U.SCV, (FAR.x + 25, FAR.y))]              # they ran away: nobody chases them
    army.runby.step(True)
    assert all(what is hall for _, what in orders(army))


def test_who_blocks_them_is_hit_first():
    army, _ = at_their_base()
    marine = Fake(700, U.MARINE, army.units()[0].position)
    army.bot.enemy_units = [marine]
    army.runby.step(True)
    assert all(what is marine for _, what in orders(army))


def test_they_run_when_their_army_comes_unless_the_townhall_is_about_to_fall():
    third = Point2((60, 40))
    for health, goal in ((1.0, third), (0.2, FAR)):
        army, hall = at_their_base()
        army.bot.scouting.structures[7] = NS(type_id=U.COMMANDCENTER, position=third)
        hall.health_percentage = health
        for i in range(20):
            army.bot.scouting.units[800 + i] = Sighting(U.MARAUDER, FAR, army.bot.time, 125.0)
        army.bot.time += config.RUNBY_LOOK_EVERY
        army.runby.step(True)
        assert army.runby.goal == goal


def test_on_the_way_they_keep_their_goal_while_it_is_free():
    army, _ = at_their_base()
    left, right = Point2((100, 60)), Point2((100, 20))
    army.bot.scouting.structures = {i: NS(type_id=U.COMMANDCENTER, position=p) for i, p in enumerate((left, right))}
    runby = army.runby
    assert runby._choose(Point2((180, 40)), 1000)
    first = runby.goal
    other = right if first == left else left
    # Now their army is a little closer to the one they go for, but not at it.
    army.bot.scouting.units = {800 + i: Sighting(U.MARAUDER, first.towards(other, -30), army.bot.time, 125.0) for i in range(20)}
    assert runby._choose(Point2((150, 40)), 1000) and runby.goal == first
    army.bot.scouting.units = {800 + i: Sighting(U.MARAUDER, first.towards(other, -10), army.bot.time, 125.0) for i in range(20)}
    assert runby._choose(Point2((150, 40)), 1000) and runby.goal == other


def test_the_next_base_when_nothing_is_left():
    army, hall = at_their_base()
    army.bot.enemy_structures = []
    del army.bot.scouting.structures[1]
    army.bot.scouting.units.clear()
    for u in army.units():
        u.position = Point2((FAR.x - 9, FAR.y))         # they can't see that yet
    army.runby.step(True)
    assert army.runby.goal == FAR and orders(army)[0] == ("attack", FAR)
    for u in army.units():
        u.position = Point2((FAR.x - 4, FAR.y))
    army.runby.step(True)
    assert army.runby.goal == NATURAL


def test_a_bad_raid_makes_the_next_one_wait():
    for killed, pause in ((0, config.RUNBY_PAUSE_BAD), (2, config.RUNBY_PAUSE)):
        army, hall = at_their_base()
        army.bot.enemy_units = [Fake(500 + i, U.SCV, FAR) for i in range(12)]
        army.runby.step(True)
        army.bot.state.dead_units = {500 + i for i in range(5 * killed)}
        army.units().clear()
        army.runby.step(True)
        assert army.runby.goal is None and army.runby._killed == 250 * killed
        assert army.runby._next == pytest.approx(army.bot.time + pause)


def test_zealots_that_die_on_a_raid_are_counted_apart():
    army = an_army()
    army.detached = {0: ROLE, 1: ROLE, 2: ROLE, 3: "rover"}
    army.runby.count_losses({0: ROLE, 1: ROLE})             # one of the raid and the rover are dead
    assert army.runby.lost == 100.0
    army.detached = {0: ROLE, 1: ROLE}
    army.runby.count_losses(army.detached)
    assert army.runby.lost == 100.0


def test_they_wait_for_a_scout_while_we_dont_know_where_their_army_is():
    army = an_army()
    army.bot.scouting.army_located = lambda seconds: False
    play(army, config.RUNBY_WAIT + config.RUNBY_WAIT_UNSEEN - 2)
    assert not army.detached
    play(army, 4)
    assert army.detached                                                # it may be nowhere we look: then they go anyway


def on_the_road(theirs):
    """10 Zealots at (60, 100) on a straight way east, and 20 Marauders of theirs seen now."""
    army = an_army(theirs=[(U.MARAUDER, theirs)] * 20)
    run = army.runby
    army.bot.scouting.structures = {1: NS(type_id=U.COMMANDCENTER, position=Point2((180, 100)))}
    for u in army.units():
        u.position, army.detached[u.tag] = Point2((60, 100)), ROLE
    run.goal, run._left, run._since, run.times = Point2((180, 100)), True, army.bot.time, 1
    run._way = [(x + 0.5, 100.5) for x in range(60, 181)]
    return army


def test_a_new_way_when_their_army_steps_into_the_old_one():
    army = on_the_road((90, 100))
    play(army, 1)
    assert army.runby.goal == Point2((180, 100)) and all(role == ROLE for role in army.detached.values())
    assert min(math.dist(p, (90, 100)) for p in army.runby._way) >= config.RUNBY_AVOID - 1


def test_the_way_stays_when_their_army_is_beside_it_or_behind_us():
    for theirs in ((90, 130), (130, 100)):
        army = on_the_road(theirs)
        before = army.runby._way
        play(army, 1)
        assert army.runby._way is before


def test_beside_their_army_a_way_that_leads_away_is_good_enough():
    army = on_the_road((69, 100))           # 9 cells away already: no way keeps the full distance
    run, middle = army.runby, Point2((60, 100))
    play(army, 1)
    assert min(math.dist(p, (69, 100)) for p in run._way) > 5
    assert not run._in_the_way(middle, 1000.0)
    run._way = [(x + 0.5, 100.5) for x in range(60, 181)]
    assert run._in_the_way(middle, 1000.0)


def test_they_go_home_when_there_is_no_way_around():
    army = on_the_road((90, 100))
    army.posts = NS(ground=NS(without=lambda circles: NS(walks=lambda start, halls: [math.inf], walk_between=lambda a, b: [])))
    play(army, 1)
    assert not army.detached and army.runby.goal is None
