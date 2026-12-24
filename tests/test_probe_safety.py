"""Probes leave a mineral line under attack: when they go, where to, and what the economy then orders."""

import math
from collections import Counter
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
from sc2.data import Attribute, TargetType
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId
from sc2.position import Point2

from bot import config
from bot.buried import Spot
from bot.drops import Landing
from bot.economy import Economy
from bot.probe_safety import (
    GAME_SPEED,
    PROBE_HP,
    Line,
    ProbeSafety,
    Raider,
    bases_to_close,
    crowding,
    falls_in,
    kill_rate,
    leave_cost,
    seconds_to_win,
    shelter_seconds,
    stand_cost,
    stand_fight,
    stay_away_cost,
    stay_cost,
    swarm_fight,
    walks_to,
    weapon_dps,
)
from bot.safe_way import Way
from bot.split import walk_distance
from tests.stand_ins import NO_DROPS, NO_NEST, OPEN_GATE

MAIN, NATURAL, THIRD = 1, 2, 3
WALK = 10.0
FULL = 0.6                       # share of their mining that probes lose at a base that is nearly full


def weapon(damage, speed, bonus=0.0, attacks=1, target=TargetType.Ground, attribute=Attribute.Light):
    """speed: seconds between attacks as Liquipedia gives them; the game data counts in slower seconds."""
    bonuses = [SimpleNamespace(attribute=attribute.value, bonus=bonus)] if bonus else []
    return SimpleNamespace(type=target.value, damage=damage, speed=speed * GAME_SPEED, attacks=attacks, damage_bonus=bonuses)


def theory(dps):
    """Minerals per second if a raider's weapon did nothing but kill probes."""
    return dps * config.PROBE_WORTH / PROBE_HP


BANSHEE = theory(weapon_dps([weapon(12, 0.89, attacks=2)]))
REAPER = theory(weapon_dps([weapon(4, 0.79, attacks=2)]))
MARINE = theory(weapon_dps([weapon(6, 0.61)]))
HELLION = theory(20)


def test_weapon_dps_counts_the_bonus_against_light_units():
    assert math.isclose(weapon_dps([weapon(10, 1.61, bonus=12)]), 22 / 1.61)                       # adept
    assert math.isclose(weapon_dps([weapon(10, 1.07, bonus=10, attribute=Attribute.Armored)]), 10 / 1.07)   # marauder
    assert weapon_dps([weapon(10, 1.0, target=TargetType.Air)]) == 0
    assert weapon_dps([]) == 0


def leaves(raiders, killed=0, watched=1.0, crew=20, seconds=config.RAID_SECONDS, fast=0.0, follow=config.FOLLOW_OTHERS):
    rate = kill_rate(raiders, killed, watched)
    return stay_cost(crew, rate, seconds) > leave_cost(crew, rate, fast, seconds, WALK, FULL, follow) + config.LEAVE_MARGIN


STALKER = (13 / 1.34, 160.0)      # dps against light units, hp


def stalkers(n, arrives):
    return [(arrives, *STALKER)] * n


def test_raiders_kill_less_than_their_weapons_could_and_more_when_we_saw_it():
    assert 40 < kill_rate(8 * MARINE, 0, 0) < 0.5 * 8 * MARINE
    assert kill_rate(8 * MARINE, 0, 6) < kill_rate(8 * MARINE, 0, 0) < kill_rate(8 * MARINE, 6, 6)
    assert kill_rate(5.0, 0, 0) == 5.0             # never more than the weapons can do


def test_a_banshee_nobody_can_see_empties_the_line_when_it_starts_killing():
    # The game this was built for: 28 probes in 52 s, with eight stalkers standing next to it.
    hidden = dict(crew=22, seconds=config.HIDDEN_SECONDS, fast=1.0)
    assert not leaves(BANSHEE, follow=config.FOLLOW_HUNTERS, **hidden)
    assert leaves(BANSHEE, killed=2, watched=4.0, follow=config.FOLLOW_HUNTERS, **hidden)


def test_from_raiders_that_follow_and_are_as_fast_they_do_not_run():
    # Two cloaked banshees flew after the probes from base to base: as many died as if they had stayed, and none mined.
    assert not leaves(2 * BANSHEE, killed=4, watched=6.0, seconds=config.HIDDEN_SECONDS, fast=1.0, follow=1.0)


def test_a_banshee_our_stalkers_can_shoot_does_not():
    seconds = config.FIGHT_DRAGS_ON * seconds_to_win(stalkers(8, 1.0), 27, 140)
    assert not leaves(BANSHEE, killed=1, crew=16, seconds=seconds)


def test_a_drop_nobody_stops_empties_the_line_at_once():
    assert leaves(8 * MARINE)


def test_marines_that_only_shoot_at_something_else_do_not():
    assert not leaves(4 * MARINE, killed=0, watched=6.0)
    assert leaves(4 * MARINE, killed=3, watched=6.0)


def test_from_hellions_next_to_our_army_they_do_not_run():
    # Four hellions killed 16 probes that ran away from our stalkers in a staged raid, and 3 that stayed.
    seconds = config.FIGHT_DRAGS_ON * seconds_to_win(stalkers(8, 2.0), 4 * 5.0, 4 * 90)
    assert seconds < 10
    assert not leaves(4 * HELLION, killed=1, crew=18, seconds=seconds, fast=1.0)


def test_one_reaper_is_below_the_bar_for_stopping_a_base():
    assert REAPER < config.RAID_MIN_RATE < 2 * REAPER


def test_the_raid_lasts_until_enough_of_our_units_have_arrived():
    enemy = (8 * 9.8, 8 * 45)
    assert seconds_to_win(stalkers(2, 1.0), *enemy) == math.inf              # two stalkers lose to eight marines
    late = seconds_to_win(stalkers(2, 1.0) + stalkers(6, 8.0), *enemy)
    assert 8 < late < 12
    assert seconds_to_win(stalkers(8, 1.0), *enemy) < late
    assert seconds_to_win([], *enemy) == math.inf


def test_a_raid_cannot_cost_more_than_the_probes_that_are_there():
    assert stay_cost(10, 5000, 20) == 10 * config.PROBE_WORTH


def test_a_dangerous_base_closes_and_the_quiet_one_stays_open():
    leave = {MAIN: 500.0, NATURAL: 400.0}
    assert bases_to_close({MAIN: 1000.0, NATURAL: 0.0}, leave, set()) == {MAIN}
    assert bases_to_close({MAIN: 400.0, NATURAL: 0.0}, leave, set()) == set()


def test_with_one_base_there_is_nowhere_to_go():
    assert bases_to_close({MAIN: 5000.0}, {MAIN: 500.0}, set()) == set()


def test_when_every_base_is_hit_the_cheapest_one_takes_the_probes():
    stay = {MAIN: 3000.0, NATURAL: 800.0, THIRD: 2000.0}
    assert bases_to_close(stay, dict.fromkeys(stay, 500.0), set()) == {MAIN, THIRD}


def test_raiders_that_follow_send_the_probes_back_to_the_first_base():
    # The main closed, the raiders went after the probes to the natural. The main is still marked closed.
    assert bases_to_close({MAIN: 0.0, NATURAL: 1000.0}, {MAIN: 500.0, NATURAL: 700.0}, {MAIN}) == {NATURAL}


def test_a_base_closes_and_opens_only_for_a_clear_gain():
    price = {MAIN: 300.0, NATURAL: 300.0}
    assert bases_to_close({MAIN: 350.0, NATURAL: 0.0}, price, set()) == set()
    assert bases_to_close({MAIN: 450.0, NATURAL: 0.0}, price, set()) == {MAIN}
    assert bases_to_close({MAIN: 250.0, NATURAL: 0.0}, price, {MAIN}) == {MAIN}
    assert bases_to_close({MAIN: 150.0, NATURAL: 0.0}, price, {MAIN}) == set()


def test_they_turn_back_when_the_raid_will_be_over_by_the_time_they_arrive():
    rate, crew = kill_rate(8 * MARINE, 2, 6.0), 20

    def back(seconds, on_the_way):
        now = stay_cost(crew, rate, seconds - on_the_way)
        return bases_to_close({MAIN: now, NATURAL: 0.0}, {MAIN: stay_away_cost(crew, seconds, FULL), NATURAL: 0.0}, {MAIN}) == set()

    assert not back(config.RAID_SECONDS, on_the_way=8.0)
    assert not back(6.0, on_the_way=1.0)
    assert back(6.0, on_the_way=6.0)


def test_a_falling_nexus():
    assert falls_in([(100.0, 2000.0), (101.0, 1600.0)]) == 4.0
    assert falls_in([(100.0, 2000.0), (101.0, 2000.0)]) == math.inf
    assert falls_in([(100.0, 1500.0), (101.0, 1510.0)]) == math.inf    # shields coming back
    assert falls_in([(100.0, 2000.0)]) == falls_in([]) == math.inf


def test_a_killed_probe_counts_where_it_died():
    # A probe that is shot ducks to the next base. Its death used to be counted there, so the others never left.
    safety = ProbeSafety(SimpleNamespace(time=100.0))
    safety.lines = {MAIN: Line(nexus=(0.0, 0.0)), NATURAL: Line(nexus=(40.0, 0.0))}
    safety._home = {7: NATURAL}
    safety._probes = {7: (5.0, Point2((-4, 2)))}
    safety.on_probe_lost(7)
    assert safety.lines[MAIN].deaths == [100.0]
    assert safety.lines[NATURAL].deaths == []


def test_enough_probes_beat_a_lone_raider_and_lose_few():
    adept = Raider(140.0, 22 / 1.61, config.STAND_KILLS, config.STAND_TAKES)
    lost, seconds = stand_fight(10, 16, 4.0, [adept], config.STAND_GAP)
    assert lost < 3 and seconds < 8
    assert stand_fight(2, 2, 4.0, [adept], config.STAND_GAP)[0] == math.inf
    # One adept that nobody stopped killed 14 probes in 33 seconds.
    assert stand_cost(10, lost, seconds) + config.STAND_MARGIN < stay_cost(16, 14 / 33 * config.PROBE_WORTH, config.RAID_SECONDS)


def test_probes_do_not_win_against_a_drop():
    marine = Raider(55.0, 9.8, config.STAND_KILLS, config.STAND_TAKES)
    assert stand_fight(16, 16, 4.67, [marine] * 8, config.STAND_GAP)[0] == math.inf


def test_the_fight_model_knows_what_we_measured():
    # Practice fights in the 4.10 client, 16 probes at the base and 10 of them fighting: seconds and probes lost.
    def fight(hp, armor, dps, kills, count):
        return stand_fight(10, 16, (5 - armor) / 1.07, [Raider(hp, dps, *kills)] * count, config.STAND_GAP)

    gun, melee = (config.STAND_KILLS, config.STAND_TAKES), (config.STAND_KILLS_MELEE, config.STAND_TAKES_MELEE)
    for raid, lost, seconds in ((fight(140, 1, 13.7, gun, 2), 5.0, 12.1), (fight(145, 1, 11.2, gun, 2), 3.0, 10.5),
                                (fight(45, 0, 9.8, gun, 3), 2.7, 5.9), (fight(35, 0, 10.1, melee, 5), 1.3, 8.4),
                                (fight(150, 1, 18.7, melee, 2), 0.0, 12.1), (fight(35, 0, 10.1, melee, 8), 2.0, 11.4)):
        assert abs(raid[0] - lost) < 1.6 and abs(raid[1] - seconds) < 2.5
    assert fight(150, 1, 18.7, melee, 4)[0] == math.inf       # 4 Zealots won all six of those fights


def test_the_fight_model_knows_what_we_measured_against_swarms():
    # Practice fights with fast zerglings, half of them hunting single probes: (probes, zerglings, probes lost on average).
    for probes, zerglings, lost in ((12, 7, 2.5), (12, 9, 7.5), (16, 7, 2.1), (16, 10, 5.9), (16, 13, 12.0),
                                    (22, 7, 1.2), (22, 10, 3.2), (22, 13, 5.8), (22, 16, 10.0)):
        assert abs(swarm_fight(probes, zerglings) - lost) < 2
    assert swarm_fight(16, 16) == 16                          # they lose, and all die


def zerglings(n, first=900, **more):
    plain = dict(type_id=UnitTypeId.ZERGLING, health=35.0, shield=0.0, armor=0.0, ground_range=0.1, movement_speed=2.95,
                 attack_upgrade_level=0, armor_upgrade_level=0, _weapons=[weapon(5, 0.497)])
    return [SimpleNamespace(tag=first + i, **plain | more) for i in range(n)]


def test_against_a_swarm_nearly_everyone_fights_or_nobody():
    safety = Scripted({MAIN: 16, NATURAL: 16})
    assert safety._stand_plan(zerglings(10), 16, config.STAND_GAP)[0] == 16
    assert safety._stand_plan(zerglings(5), 16, config.STAND_GAP)[0] == 13
    assert safety._stand_plan(zerglings(14), 16, config.STAND_GAP)[0] == 0
    # The same with the switch off: as few as the numbers for small raids ask for.
    config.STAND_SWARM = False
    try:
        assert 0 < safety._stand_plan(zerglings(10), 16, config.STAND_GAP)[0] < 16
    finally:
        config.STAND_SWARM = True


def test_zerglings_with_upgrades_count_more():
    safety = Scripted({MAIN: 16})
    assert math.isclose(safety._zerglings(zerglings(10)), 10)
    assert 11 < safety._zerglings(zerglings(10, armor_upgrade_level=1)) < 12
    assert 12 < safety._zerglings(zerglings(10, armor_upgrade_level=1, attack_upgrade_level=1)) < 13
    assert safety._stand_plan(zerglings(11, armor_upgrade_level=2, attack_upgrade_level=1), 16, config.STAND_GAP)[0] == 0


def test_probes_meet_before_a_swarm_arrives():
    safety = Scripted({MAIN: 16, NATURAL: 16})
    coming = {MAIN: zerglings(8)}
    safety._coming = lambda line, nexus: coming.get(nexus.tag, [])
    safety._beatable = lambda close: close
    safety.go_on(1.0)
    assert safety.stand.base == MAIN and safety.stand.waits and safety.stand.probes == 16
    safety.raid, safety._in_reach = {MAIN: (0.0, 0.0)}, lambda line, near, margin: coming[MAIN] if line.nexus[0] == 0 else []
    safety.go_on(3.5)                                         # the time they waited does not count
    assert safety.stand is not None and not safety.stand.waits and safety.stood == 1
    safety._in_reach = lambda line, near, margin: []          # they dance around us
    safety.go_on(config.SWARM_WAIT - 1)
    assert safety.stand.waits
    safety.go_on(2.0)
    assert safety.stand is None and safety.stood == 1


def test_probes_do_not_wait_for_a_swarm_that_walks_past_or_is_too_big():
    safety = Scripted({MAIN: 16, NATURAL: 16})
    coming = {MAIN: zerglings(8)}
    safety._coming = lambda line, nexus: coming.get(nexus.tag, [])
    safety._beatable = lambda close: close
    safety.go_on(config.SWARM_WAIT + 1)
    assert safety.stand is None and safety.stood == 1
    safety.go_on(config.STAND_PAUSE - 2)
    assert safety.stand is None and safety.stood == 1
    safety = Scripted({MAIN: 16, NATURAL: 16})
    coming[MAIN] = zerglings(12)
    safety._coming, safety._beatable = lambda line, nexus: coming.get(nexus.tag, []), lambda close: close
    safety.go_on(1.0)
    assert safety.stand is None


def test_who_walks_our_way():
    there = Point2((30, 10))
    assert walks_to(Thing(1, 10, 10, facing=0.3), there) and walks_to(Thing(1, 10, 10, facing=2 * math.pi - 0.3), there)
    assert not walks_to(Thing(1, 10, 10, facing=math.pi), there) and not walks_to(Thing(1, 10, 10, facing=1.6), there)


def test_a_fight_against_a_swarm_goes_on_to_the_end():
    safety = Scripted({MAIN: 22, NATURAL: 16})
    foes = zerglings(10)
    safety.raid, safety.alone = {MAIN: (80.0, 20.0)}, foes
    safety.go_on(1.0)
    assert safety.stand.base == MAIN and safety.stand.probes == 22
    safety.crews[MAIN] = 7                                    # it goes badly: 7 probes left against 6...
    for u in foes[6:]:
        u.health = 1.0
    safety.go_on(1.0)
    assert safety.stand is not None and safety.stand.probes == 7
    safety.go_on(25.0)                                        # ...until nobody hits anything any more
    assert safety.stand is None


def test_quiet_seconds_only_count_while_there_are_probes_to_kill():
    empty = Line(since=100.0, manned_since=109.9)
    busy = Line(since=100.0)
    assert ProbeSafety._evidence(empty, 110.0) == (0, 1.0)
    assert ProbeSafety._evidence(busy, 110.0) == (0, config.RAID_EVIDENCE_SECONDS)


class Scripted(ProbeSafety):
    """The real step() with made-up raids: raid[nexus] = (worth of the probes killed per second, how long it goes on)."""

    def __init__(self, crews):
        halls = Units([Thing(t, 40 * i, health=1000, shield=1000) for i, t in enumerate(crews)])
        eco = SimpleNamespace(closed=set(), raided=set(), refill_gas_until=0.0, patches_at=lambda tag: 8, patch_of={})
        eco.patches_open = lambda: {t * 10 + i: t for t in crews if t not in eco.closed for i in range(8)}
        army = SimpleNamespace(rush=SimpleNamespace(grouped=False, _base=None, nest=NO_NEST), worker_defenders=set(), drops=NO_DROPS)
        super().__init__(SimpleNamespace(townhalls=halls, economy=eco, army=army, gate=OPEN_GATE, time=0.0, time_formatted="", workers=[],
                                         enemy_units=[], state=SimpleNamespace(game_loop=0),
                                         client=SimpleNamespace(game_step=2)))
        self.crews, self.raid, self.alone = crews, {}, []

    def go_on(self, seconds):
        for _ in range(round(seconds * 10)):
            self.bot.time += 0.1
            self.step()
        return self.bot.economy

    def _new_line(self, nexus):
        return Line(nexus=tuple(nexus.position))

    def _find_homes(self, halls):
        self._home = {tag * 100 + i: tag for tag, n in self.crews.items() for i in range(n)}

    def _raiders_near(self, halls):
        return []

    def _in_reach(self, line, near, margin):
        tag = next(t for t, x in self.lines.items() if x is line)
        return [SimpleNamespace(tag=9, type_id=UnitTypeId.MARINE)] if tag in self.raid else []

    def _judge(self, line, close, is_closed):
        rate, seconds = next((self.raid[t] for t, x in self.lines.items() if x is line and t in self.raid), (0.0, 0.0))
        return rate, 0.0, 0.0, seconds

    def _way_out(self, tag, halls):
        return 7.0, False, 0.0, False

    def _beatable(self, close):
        return self.alone or None

    def _raid_lasts(self, line, close, probes_help=True):
        return config.RAID_SECONDS


def adept(hp=140.0):
    unit = SimpleNamespace(tag=9, type_id=UnitTypeId.ADEPT, health=hp / 2, shield=hp / 2, armor=1.0, ground_range=4.0, movement_speed=2.5)
    unit._weapons = [weapon(10, 1.61, bonus=12)]
    return unit


def test_probes_fight_a_lone_adept_together_until_it_is_dead():
    safety = Scripted({MAIN: 16, NATURAL: 16})
    safety.raid, safety.alone = {MAIN: (0.0, 0.0)}, [adept()]
    assert safety.go_on(0.1).closed == set()
    assert safety.stand.base == MAIN and 6 <= safety.stand.probes <= 14
    safety.raid.clear()
    safety.go_on(0.1)
    assert safety.stand is None and safety.stood == 1


def test_probes_that_fight_do_not_run_and_give_up_when_they_do_not_hit_it():
    safety = Scripted({MAIN: 16, NATURAL: 16})
    safety.raid, safety.alone = {MAIN: (0.0, 0.0)}, [adept()]
    safety.go_on(1.0)
    safety.raid = {MAIN: (60.0, 20.0)}          # it has killed the first ones: now running looks better, but they are at it
    assert safety.go_on(2.0).closed == set() and safety.stand is not None
    safety.raid = {MAIN: (0.0, 0.0)}
    safety.go_on(25.0)                          # it dances away: they stop, and do not start again right away
    assert safety.stand is None and safety.stood == 1


def test_probes_go_on_as_long_as_they_are_winning():
    safety = Scripted({MAIN: 16, NATURAL: 16})
    foe = adept()
    safety.raid, safety.alone = {MAIN: (0.0, 0.0)}, [foe]
    safety.go_on(4.0)                           # it takes a while to reach it: that time does not count
    for _ in range(15):                         # longer than it should take, but it is going down
        foe.health -= 8.0
        safety.go_on(1.0)
        assert safety.stand is not None
    safety.go_on(6.0)                           # now it is out of reach, with 20 hit points left
    assert safety.stand is None and safety.stood == 1


def test_only_a_dead_raider_counts_as_beaten():
    for died in (False, True):
        safety = Scripted({MAIN: 16, NATURAL: 16})
        gone, stays = adept(), adept()
        gone.tag, stays.tag = 901, 902
        safety.raid, safety.alone = {MAIN: (0.0, 0.0)}, [gone, stays]
        safety.go_on(2.0)
        stays.health -= 1
        safety.go_on(3.0)
        safety.alone = [stays]
        if died:
            safety.on_unit_destroyed(901)
        safety.go_on(1.5)
        assert (safety.stand is not None) == died


def test_three_probes_do_not_attack_an_adept():
    safety = Scripted({MAIN: 3, NATURAL: 16})
    safety.raid, safety.alone = {MAIN: (0.0, 0.0)}, [adept()]
    safety.go_on(0.1)
    assert safety.stand is None


def test_probes_leave_wait_until_it_has_been_safe_for_a_moment_and_come_back():
    safety = Scripted({MAIN: 16, NATURAL: 16})
    assert safety.go_on(1.0).closed == set()
    safety.raid[NATURAL] = (60.0, 20.0)
    assert safety.go_on(0.1).closed == {NATURAL}
    safety.raid.clear()
    assert safety.go_on(1.0).closed == {NATURAL}
    assert safety.go_on(config.QUIET_SECONDS + config.REOPEN_SECONDS).closed == set()


def test_a_leftover_marine_does_not_keep_a_base_empty():
    # In a staged raid one marine that had survived kept 16 probes away for 30 seconds.
    safety = Scripted({MAIN: 16, NATURAL: 0})
    safety.raid[NATURAL] = (0.0, 0.0)          # too weak to stop a base
    eco = safety.go_on(1.0)
    assert eco.closed == eco.raided == set()
    safety.raid[NATURAL] = (15.0, 5.0)         # enough to stay away from, not enough to run
    eco = safety.go_on(1.0)
    assert eco.closed == set() and eco.raided == {NATURAL}


def test_nobody_goes_to_an_empty_base_full_of_raiders():
    safety = Scripted({MAIN: 16, NATURAL: 0, THIRD: 16})
    safety.raid = {NATURAL: (60.0, 20.0), THIRD: (60.0, 20.0)}
    assert safety.go_on(1.0).closed == {NATURAL, THIRD}
    assert safety.left == 1                     # only one of them had probes to run


def test_probes_lose_less_where_there_is_room():
    assert crowding(16, others=0, patches=16) == 0                             # two new bases without probes
    assert crowding(16, others=16, patches=16) == 0                            # room for all of them
    assert math.isclose(crowding(16, others=16, patches=8), 1 - 8 * config.THIRD_PROBE_MINES / 16)     # a full base
    assert crowding(16, others=24, patches=8) == crowding(16, others=0, patches=0) == 1.0
    assert crowding(2, others=16, patches=8) < 0.7                             # a base with 2 probes counts as one with 8


def test_probes_stay_where_the_army_fights_a_rush_together_with_them():
    safety = Scripted({MAIN: 16, NATURAL: 16})
    safety.bot.army.rush = SimpleNamespace(grouped=True, _base=NATURAL, nest=NO_NEST)
    safety.raid[NATURAL] = (60.0, 20.0)
    assert safety.go_on(1.0).closed == set()
    safety.bot.army.rush.grouped = False
    assert safety.go_on(0.2).closed == {NATURAL}


def test_shelter_is_the_near_base_unless_it_is_packed_or_raiders_are_on_the_road():
    near, far = shelter_seconds(40, 2.0, False), shelter_seconds(90, 1.0, False)
    assert near < far
    assert shelter_seconds(40, 6.0, False) > far
    assert shelter_seconds(40, 2.0, True) > far
    assert shelter_seconds(60, 2.0, False, guarded=True) < shelter_seconds(50, 2.0, False)


class Road:
    """A road from the main (x=10) over the natural (50) to a third base (90), and one probe that walks where it is told.
    packed: so many probes at the first two bases that nobody wants to go there."""

    def __init__(self, probe_at, goal, ground=None, order=AbilityId.HARVEST_GATHER, target=0, packed=False):
        walk = np.ones((61, 120), dtype=bool) if ground is None else ground
        self.halls = Units([Thing(t, 40 * i + 10, 30, health=1000, shield=1000) for i, t in enumerate((MAIN, NATURAL, THIRD))])
        self.probe = Worker(700, 0, order=order, target=target)
        self.probe.position = Point2(probe_at)
        self.eco = SimpleNamespace(closed=set(), raided=set(), refill_gas_until=0.0, patches_at=lambda tag: 8, gas_of={},
                                   patch_of={700: goal * 10} if goal else {}, _base_of_patch={}, _minerals={},
                                   base_of=lambda patch: patch // 10)
        if packed:
            self.eco.patch_of |= {900 + n: t * 10 + n % 8 for t in (MAIN, NATURAL) for n in range(56 * t - 56, 56 * t)}
        self.eco.patches_open = lambda: {t * 10 + k: t for t in (MAIN, NATURAL, THIRD) if t not in self.eco.closed for k in range(8)}
        self.eco._patch_counts = lambda: Counter(self.eco.patch_of.values())
        self.eco._best_patch = lambda pos: 10 * MAIN
        self.eco.send = lambda w, patch: self.eco.patch_of.__setitem__(w.tag, patch)
        for h in self.halls:
            for k in range(8):
                self.eco._base_of_patch[h.tag * 10 + k] = h
                self.eco._minerals[h.tag * 10 + k] = Thing(h.tag * 10 + k, h.position.x, h.position.y)
        army = SimpleNamespace(rush=SimpleNamespace(grouped=False, _base=None, nest=NO_NEST), worker_defenders=set(), units=lambda: Units(),
                               drops=NO_DROPS)
        bot = SimpleNamespace(townhalls=self.halls, economy=self.eco, army=army, gate=OPEN_GATE, time=100.0, time_formatted="",
                              workers=[self.probe],
                              units=[], reserved_workers=set(), state=SimpleNamespace(game_loop=0), enemy_units=[],
                              start_location=Point2((10, 30)), is_visible=lambda pos: self.sight, expansion_locations_list=[],
                              client=SimpleNamespace(game_step=2))
        self.sight = True
        self.safety = ps = ProbeSafety(bot)
        ps._walk, self.guns = walk, []
        ps._new_line = lambda nexus: ps._fields.__setitem__(nexus.tag, walk_distance(walk, nexus.position)) or Line(nexus=tuple(nexus.position))
        ps._find_homes = lambda halls: setattr(ps, "_home", {t: p // 10 for t, p in self.eco.patch_of.items()})
        ps._hurt, ps._beatable = lambda: [], lambda close: None
        ps._raiders_near = lambda halls: self.guns
        ps._in_reach = lambda line, near, margin: [u for u, _, _ in near if math.dist(u.position, line.nexus) < 12]
        ps._judge = lambda line, close, is_closed: (300.0, 0.0, 0.0, 20.0) if close else (0.0, 0.0, 0.0, 0.0)

    def raiders(self, *spots, dps=60.0):
        self.guns = [(Thing(9 + i, *at, radius=0.75, ground_range=6, type_id=UnitTypeId.STALKER), 8.0, dps) for i, at in enumerate(spots)]
        self.safety.bot.enemy_units = [u for u, _, _ in self.guns]

    def go_on(self, seconds):
        """The probe walks to where its last order sends it. Returns how close it came to a raider."""
        closest = 99.0
        for _ in range(round(seconds * 5)):
            self.safety.step()
            self.safety.bot.time += 0.2
            if self.probe.sent and self.probe.sent[-1][0] == "move" and self.safety.steered:
                goal = Point2(self.probe.sent[-1][1])
                self.probe.position = self.probe.position.towards(goal, min(3.94 * 0.2, self.probe.position.distance_to(goal)))
            closest = min([closest, *(self.probe.distance_to(u) for u, _, _ in self.guns)])
        return closest


def test_a_probe_on_its_way_walks_around_raiders_that_stand_on_the_road():
    road = Road((52, 30), THIRD, packed=True)
    road.raiders((72, 30))
    road.go_on(0.4)
    assert 700 in road.safety.steered and road.probe.sent[0][0] == "move"
    assert road.go_on(16) > 8
    assert 700 not in road.safety.steered and road.probe.sent[-1] == ("gather", THIRD * 10)      # there, and back to work


def test_or_stays_at_the_base_it_is_leaving_if_there_is_room():
    road = Road((52, 30), THIRD)
    road.raiders((72, 30))
    road.go_on(0.4)
    assert not road.safety.steered and road.eco.patch_of[700] // 10 == NATURAL


def test_nobody_is_steered_without_need():
    for at, spot, dps in (((52, 30), (20, 30), 60.0), ((52, 30), (72, 30), 5.0), ((80, 30), (66, 30), 60.0)):
        road = Road(at, THIRD)                # raiders behind it, a single zergling, or it has arrived: the base decides
        road.raiders(spot, dps=dps)
        road.go_on(0.4)
        assert not road.safety.steered and not road.probe.sent


def test_a_builder_turns_round_when_raiders_stand_on_its_way_or_where_it_would_build():
    for where, spot, turns in (((90, 34), (72, 30), True), ((56, 34), (60, 30), True), ((90, 34), (30, 30), False)):
        road = Road((52, 30), NATURAL, order=AbilityId.PROTOSSBUILD_PYLON, target=Point2(where))
        road.raiders(spot)
        road.go_on(0.4)
        assert bool(road.probe.sent) == turns
        assert not turns or road.probe.sent[-1][0] == "gather"
    road = Road((52, 30), NATURAL, order=AbilityId.PROTOSSBUILD_PYLON, target=Point2((90, 34)))
    road.raiders((72, 30), dps=20.0)          # two zerglings don't stop a building
    road.go_on(0.4)
    assert not road.probe.sent


def test_with_no_way_past_them_it_waits_and_goes_back_to_work_when_they_are_gone():
    ground = np.zeros((61, 120), dtype=bool)
    ground[5:56, 70:118] = True               # the third base, with room behind it
    ground[27:34, 2:70] = True                # the only road to it
    road = Road((88, 30), THIRD, ground)
    road.raiders((74, 30), (75, 28), (75, 32))
    road.eco.closed = {THIRD}
    road.safety.lines = {THIRD: Line(nexus=(90, 30), closed_at=100.0, closed_until=200.0, crew=16)}
    assert road.go_on(8) > 12
    waiting = road.safety.steered[700]
    assert waiting.goal is None and waiting.stop is None and 700 not in road.eco.patch_of and road.safety.hid == 1
    road.raiders()
    road.eco.closed = set()
    road.go_on(4)
    assert not road.safety.steered and road.probe.sent[-1][0] == "gather"


def test_it_walks_like_a_mining_probe_as_long_as_a_mineral_field_lies_that_way():
    """With move orders they got stuck between fighting units. Probes on their way to mine walk through them."""
    road = Road((52, 30), THIRD, packed=True)
    ps, bot = road.safety, road.safety.bot
    bot.expansion_locations_list = [Point2((110, 30)), Point2((10, 6)), Point2((60, 58))]
    bot.mineral_field = Units([Thing(801, 113, 30), Thing(802, 7, 6)])       # the last one is mined out
    road.go_on(0.8)
    assert len(ps._to_minerals) == 3
    road.raiders((38, 30))
    road.go_on(0.2)
    plan, way = ps._ways_now({h.tag: h for h in road.halls}), Way(None, [(x, 30) for x in range(52, 80)], 7.0, 0.0, 30.0)

    def beyond(*cells):
        found = ps._field_beyond(plan, Way(None, list(cells), 7.0, 0.0, 30.0))
        return None if found is None else found.tag

    assert beyond(*way.cells) == 801
    assert beyond(*[(52, y) for y in range(30, 55)]) is None                 # nothing there to mine
    assert beyond(*[(x, 30) for x in range(52, 30, -1)]) is None             # that one is not quite that way
    assert beyond(*[(52 - k, 30 - k // 2) for k in range(20)]) == 802
    assert beyond(*way.cells[:4]) is None                                    # nearly there
    road = Road((52, 30), THIRD, packed=True)
    road.safety._to_minerals, road.safety._ways, road.safety.bot.mineral_field = ps._to_minerals, ps._ways, bot.mineral_field
    ps = road.safety
    road.raiders((38, 30))
    road.safety.step()
    ps._ways_now = lambda halls, wait=True: SimpleNamespace(way=lambda pos: way, next_stop=lambda w: w.cells[-1],
                                                            same_way=lambda w, there: there[0] > 60)
    road.probe.sent.clear()
    ps.way_is_safe = lambda pos, to: False
    road.go_on(0.6)
    assert road.probe.sent[0] == ("gather", 801) and ps.steered[700].field == 801
    orders = len(road.probe.sent)
    road.go_on(0.6)
    assert len(road.probe.sent) == orders      # once is enough
    way.cells = way.cells[-4:]
    road.go_on(0.2)
    assert road.probe.sent[-1][0] == "move" and ps.steered[700].field is None


def test_raiders_at_a_fallen_nexus_count_though_nobody_sees_them():
    road = Road((52, 30), THIRD, packed=True)
    road.raiders((72, 30))
    road.go_on(0.4)
    road.guns, road.safety.bot.enemy_units, road.sight = [], [], False       # it fell, and with it our view
    road.go_on(1)
    assert 700 in road.safety.steered and not road.safety.way_is_safe(Point2((10, 30)), THIRD)
    road.sight = True                          # one of ours looks there: gone
    road.go_on(4)
    assert not road.safety.steered and road.safety.way_is_safe(Point2((10, 30)), THIRD)
    road = Road((52, 30), THIRD, packed=True)
    road.raiders((72, 30))
    road.go_on(0.4)
    road.guns, road.safety.bot.enemy_units, road.sight = [], [], False
    road.go_on(config.ROAD_MEMORY + 1)         # and nobody waits forever for what may be long gone
    assert road.safety.way_is_safe(Point2((10, 30)), THIRD)


def test_a_probe_whose_base_fell_does_not_walk_into_its_killers():
    road = Road((92, 30), None)
    road.halls.remove(road.halls[2])
    road.raiders((74, 30))
    road.eco.patch_of |= {900 + n: t * 10 + n % 8 for t in (MAIN, NATURAL) for n in range(56 * t - 56, 56 * t)}
    assert road.go_on(6) > 8 and 700 in road.safety.steered


def test_probes_that_are_needed_elsewhere_are_let_go():
    road = Road((52, 30), THIRD, packed=True)
    road.raiders((72, 30))
    road.go_on(0.4)
    road.safety.bot.reserved_workers.add(700)
    orders = len(road.probe.sent)
    road.go_on(1)
    assert not road.safety.steered and len(road.probe.sent) == orders


def test_a_way_is_safe_as_long_as_nobody_can_shoot_at_it():
    road = Road((10, 30), None)
    road.raiders((72, 30))
    road.safety.step()
    assert road.safety.way_is_safe(Point2((10, 30)), NATURAL) and not road.safety.way_is_safe(Point2((10, 30)), THIRD)
    road.raiders()
    road.go_on(0.4)
    assert road.safety.way_is_safe(Point2((10, 30)), THIRD)


# ------------------------------------------------------------------ the economy carries it out --
class Units(list):
    def tags_not_in(self, tags):
        return Units(u for u in self if u.tag not in tags)

    def tags_in(self, tags):
        return Units(u for u in self if u.tag in tags)

    def closest_to(self, other):
        return min(self, key=lambda u: u.distance_to(other))

    def sorted_by_distance_to(self, other):
        return Units(sorted(self, key=lambda u: u.distance_to(other)))

    def closest_distance_to(self, other):
        return min(u.distance_to(other) for u in self)

    def closer_than(self, d, other):
        return Units(u for u in self if u.distance_to(other) < d)

    def find_by_tag(self, tag):
        return next((u for u in self if u.tag == tag), None)

    def filter(self, f):
        return Units(u for u in self if f(u))

    @property
    def ready(self):
        return self

    @property
    def amount(self):
        return len(self)


class Thing:
    def __init__(self, tag, x, y=0.0, **more):
        self.tag, self.position = tag, Point2((x, y))
        self.__dict__.update(more)

    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))


class Worker(Thing):
    def __init__(self, tag, x, carrying=False, order=AbilityId.HARVEST_GATHER, target=0):
        super().__init__(tag, x, is_carrying_minerals=carrying, is_carrying_resource=carrying, is_carrying_vespene=False)
        self.orders = [SimpleNamespace(ability=SimpleNamespace(id=order), target=target)]
        self.order_target = target
        self.sent = []

    def gather(self, mineral):
        self.sent.append(("gather", mineral.tag))

    def return_resource(self):
        self.sent.append(("return",))

    def __call__(self, ability, target=None, queue=False):
        self.sent.append((ability, target.tag))

    def move(self, spot):
        self.sent.append(("move", spot))

    def stop(self):
        self.sent.append(("stop",))


def two_bases(workers, closed=(), blocked=(), detours=()):
    """A main at x=0 with patches 11-14 and a natural at x=40 with patches 21-24. blocked: raiders stand on the way there.
    detours: nexus tag -> how much longer the walk from there is than the straight line."""
    halls = Units([Thing(MAIN, 0), Thing(NATURAL, 40)])
    minerals = Units([Thing(10 + i, -6, i) for i in range(1, 5)] + [Thing(20 + i, 46, i) for i in range(1, 5)])
    bot = SimpleNamespace(townhalls=halls, mineral_field=minerals, gas_buildings=Units(), workers=Units(workers),
                          reserved_workers=set(), midgame_tech=False, pvz=None, time=300, minerals=0,
                          vespene=0)
    eco = Economy(bot)
    eco.closed = set(closed)
    eco.speed_mining = False

    def shelter(pos, leave=None):
        opened = [p for p, n in eco.patches_open().items() if n != leave]
        return min(opened, key=lambda p: (eco._patch_counts().get(p, 0), p)) if opened else None

    bot.safety = SimpleNamespace(shelter=shelter, way_is_safe=lambda pos, to: to not in blocked, steered={},
                                 detour=lambda where, nexus: dict(detours).get(nexus, 0.0),
                                 can_build=lambda start, where: NATURAL not in blocked or (start.x < 20) == (where.x < 20))
    return eco


def test_probes_of_a_closed_base_go_to_the_open_one():
    w = Worker(100, -4, target=11)
    eco = two_bases([w], closed={MAIN})
    eco.patch_of = {100: 11}
    eco.step()
    assert eco.patch_of[100] in (21, 22, 23, 24)
    assert w.sent == [("gather", eco.patch_of[100])]


def test_a_probe_with_minerals_brings_them_to_the_safe_nexus():
    w = Worker(100, -4, carrying=True, order=AbilityId.HARVEST_RETURN, target=MAIN)
    eco = two_bases([w], closed={MAIN})
    eco.patch_of = {100: 11}
    eco.step()
    assert w.sent == [(AbilityId.SMART, NATURAL)]


def test_a_probe_already_on_its_way_to_the_safe_nexus_is_left_alone():
    w = Worker(100, 20, carrying=True, order=AbilityId.HARVEST_RETURN, target=NATURAL)
    eco = two_bases([w], closed={MAIN})
    eco.patch_of = {100: 21}
    eco.step()
    assert w.sent == []


def test_nobody_new_is_sent_to_a_base_with_a_weak_raider():
    w = Worker(100, -4, order=None)
    w.orders = []
    eco = two_bases([w])
    eco.raided = {MAIN}
    eco.step()
    assert eco.patch_of[100] in (21, 22, 23, 24)


def crowded_main():
    """Nine probes on the four patches of the main, nobody at the natural."""
    return [Worker(100 + i, -4, target=11 + i % 4) for i in range(9)], {100 + i: 11 + i % 4 for i in range(9)}


def test_one_probe_too_many_goes_to_the_base_with_room():
    workers, patches = crowded_main()
    eco = two_bases(workers)
    eco.patch_of = dict(patches)
    eco.step()
    assert sum(1 for p in eco.patch_of.values() if p > 20) == 1


def test_but_not_past_raiders():
    workers, patches = crowded_main()
    eco = two_bases(workers, blocked={NATURAL})
    eco.patch_of = dict(patches)
    for _ in range(3):
        eco.step()
    assert eco.patch_of == patches and not any(w.sent for w in workers)


def test_a_new_probe_takes_a_full_base_rather_than_a_walk_past_raiders():
    workers, patches = crowded_main()
    new = Worker(200, 1, order=None)
    new.orders = []
    eco = two_bases([*workers[:8], new], blocked={NATURAL})
    eco.patch_of = {t: p for t, p in patches.items() if t < 108}
    eco.step()
    assert eco.patch_of[200] in (11, 12, 13, 14)


def test_builders_come_from_a_base_with_an_open_road():
    near, far = Worker(100, 36, target=21), Worker(101, -4, target=11)
    eco = two_bases([near, far])
    eco.patch_of = {100: 21, 101: 11}
    eco.step()
    assert eco.pick_worker(Point2((18, 0))) is near
    eco = two_bases([near, far], blocked={NATURAL})          # raiders between the two bases
    eco.patch_of = {100: 21, 101: 11}
    eco.step()
    assert eco.pick_worker(Point2((18, 0))) is far
    eco = two_bases([far], blocked={NATURAL})
    eco.patch_of = {101: 11}
    eco.step()
    assert eco.pick_worker(Point2((36, 0))) is None          # nobody gets there


def test_builders_do_not_come_from_below_the_cliff():
    """Incorporeal: six building places in the main are 15 from the third base and 20 from the main nexus, but those probes had
    to walk around the cliff. Every pylon and gateway there was begun 18 to 24 s after the order."""
    up, below = Worker(100, -4, target=11), Worker(101, 36, target=21)
    for detours, builder in (((), below), (((NATURAL, 60.0),), up)):
        eco = two_bases([up, below], detours=detours)
        eco.patch_of = {100: 11, 101: 21}
        eco.step()
        assert eco.pick_worker(Point2((18, 0))) is builder


def test_the_detour_around_a_cliff():
    cliff = np.ones((61, 120), dtype=bool)
    cliff[:50, 70] = False                       # open only at the top, between the natural (50, 30) and the third base (90, 30)
    road = Road((52, 30), THIRD, ground=cliff)
    road.safety.step()
    assert road.safety.detour(Point2((60, 30)), NATURAL) < 1
    assert 25 < road.safety.detour(Point2((68, 30)), THIRD) < 45
    assert road.safety.detour(Point2((68, 30)), 99) == 0.0       # a nexus we know nothing about


def test_reserved_probes_are_never_moved():
    w = Worker(100, -4, target=11)
    eco = two_bases([w], closed={MAIN})
    eco.bot.reserved_workers.add(100)
    eco.step()
    assert w.sent == [] and 100 not in eco.patch_of


def test_closed_bases_still_count_as_room_for_probes():
    eco = two_bases([], closed={MAIN})
    eco.step()
    assert eco.mineral_slots_free() == 4 * config.WORKERS_PER_PATCH + 8 * config.WORKERS_PER_PATCH


def mining(spots=(), units=()):
    """16 probes at the third base, and what is near it: burrowed lurkers nobody sees, or enemies we do see."""
    road = Road((52, 30), None)
    ps, bot = road.safety, road.safety.bot
    del ps._raiders_near, ps._in_reach, ps._judge
    new_line = ps._new_line
    ps._new_line = lambda nexus: replace(new_line(nexus), spots=[(nexus.position.x + 6, 30)], manned_since=0.0)
    road.eco.patch_of = {n: THIRD * 10 + n % 8 for n in range(16)}
    bot.buried = SimpleNamespace(hidden=lambda: [Spot(Point2(at), bot.time, 9.0) for at in spots])
    bot.enemy_units = list(units)
    bot.army._side = lambda units, others: SimpleNamespace(dps=0.0, hp=0.0)
    return road


def look(road, seconds, hit=False):
    for _ in range(round(seconds * 5)):
        if hit and road.safety.lines and THIRD not in road.eco.closed:
            road.safety.lines[THIRD].hit_at = road.safety.bot.time
        road.safety.step()
        road.safety.bot.time += 0.2
    return THIRD in road.eco.closed


def test_probes_stay_away_from_lurkers_nobody_sees():
    here = [(103, 28), (104, 30), (103, 32)]
    assert not look(mining(here), 2)                      # they are busy with something else
    road = mining(here)
    assert look(road, 2, hit=True)
    assert look(road, 30)                                 # still there: it used to open again after 6 s
    road.safety.bot.buried.hidden = lambda: []
    assert not look(road, 6)
    assert not look(mining([(120, 30)] * 3), 2, hit=True)     # out of reach


def test_probes_do_not_come_back_to_the_same_liberator():
    liberator = Thing(9, 105, 30, radius=0.75, ground_range=0, type_id=UnitTypeId.LIBERATORAG, is_flying=True, health=180,
                      movement_speed=3.4, can_be_attacked=True, is_hallucination=False, _proto=SimpleNamespace(display_type=1))
    road = mining(units=[liberator])
    assert look(road, 2, hit=True) and look(road, 30)
    road.safety.bot.enemy_units = []
    assert not look(road, 6)


def test_probes_leave_before_the_marines_are_out():
    transport = SimpleNamespace(tag=9, type_id=UnitTypeId.MEDIVAC)
    road = mining()
    bot = road.safety.bot
    here = Landing(Point2((96, 30)), transport, THIRD, 1.0)
    bot.army = SimpleNamespace(**vars(bot.army) | {"value": lambda units: 175.0 * len(units), "worker_defenders": set(),
                                                   "drops": SimpleNamespace(landings=lambda: [here])})
    assert look(road, 1)
    bot.army.drops.landings = lambda: []
    assert not look(road, 6)                                      # it flew on, or it is dead
    bot.army.drops.landings = lambda: [here]
    road.safety._defenders = lambda close, probes_help=True: [(None, 1.0)] * 3
    assert not look(road, 2)                                      # three stalkers wait there for one medivac
    bot.army.drops.landings = lambda: [here, Landing(Point2((97, 30)), transport, THIRD, 1.0)]
    assert look(road, 1)                                          # too few against two of them
