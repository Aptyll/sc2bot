"""A Bunker beside our natural (bot/bunker_watch.py): who stays and watches, and what the probes go for."""

from types import SimpleNamespace as NS

import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.army import Army
from bot.build_read import BuildRead, EnemySnapshot
from bot.bunker_watch import BunkerWatch, bunker_crew, stops_around
from bot.rush import RushDefense

NATURAL, MINERALS = Point2((50, 50)), Point2((57, 50))


class Things(list):
    def filter(self, keep):
        return Things(t for t in self if keep(t))

    def of_type(self, types):
        return self.filter(lambda t: t.type_id in (types if isinstance(types, set) else {types}))

    def exclude_type(self, types):
        return self.filter(lambda t: t.type_id not in types)

    def closer_than(self, distance, where):
        return self.filter(lambda t: t.distance_to(where) < distance)

    def closest_to(self, where):
        return min(self, key=lambda t: t.distance_to(where))

    def closest_distance_to(self, where):
        return min(t.distance_to(where) for t in self)

    def find_by_tag(self, tag):
        return next((t for t in self if t.tag == tag), None)

    def take(self, n):
        return Things(self[:n])

    @property
    def not_ready(self):
        return self.filter(lambda t: not t.is_ready)

    @property
    def amount(self):
        return len(self)

    @property
    def center(self):
        return Point2.center([t.position for t in self])


class Thing(NS):
    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))

    def move(self, where):
        self.sent = where

    def stop(self):
        self.sent = "stop"


def thing(tag, type_id, x, y, **more):
    return Thing(**(dict(tag=tag, type_id=type_id, position=Point2((x, y)), is_ready=True, orders=[], sent=None) | more))


def game(time=76.0, probes=((48, 50),), scvs=(), buildings=(), fighters=(), race="Terran", empty=True, guns=()):
    """Our nexus has just been placed, their minerals are to the east of it."""
    home = {U.COMMANDCENTER: 1, U.BARRACKS: 1} | ({} if empty else {U.REFINERY: 1})
    snapshot = EnemySnapshot(race=race, time=time, structures=home, bases=1, seen_main=True)
    enemies = Things([thing(200 + i, U.SCV, *at) for i, at in enumerate(scvs)] + [thing(300 + i, U.MARINE, *at) for i, at in enumerate(fighters)])
    bot = NS(time=time, time_formatted="", natural=NATURAL, reserved_workers=set(), enemy_units=enemies, state=NS(game_loop=0),
             workers=Things(thing(i, U.PROBE, *at) for i, at in enumerate(probes)), in_pathing_grid=lambda p: True,
             enemy_structures=Things(thing(100 + i, kind, x, y, is_ready=ready) for i, (kind, x, y, ready) in enumerate(buildings)),
             mineral_field=Things([thing(400, U.MINERALFIELD, *MINERALS)]), townhalls=Things([thing(1, U.NEXUS, 20, 50), thing(2, U.NEXUS, 50, 50)]),
             scouting=NS(snapshot=lambda: snapshot, seen_main=True, read=BuildRead()))
    rush = RushDefense.__new__(RushDefense)
    rush.bot, rush.army, rush._guns = bot, NS(enemy_fighters=lambda: enemies), [Point2(g) for g in guns]
    rush.bunkers = BunkerWatch(rush)
    return bot, rush


def test_the_probe_that_placed_the_nexus_stays_with_an_scv_that_waits_there():
    bot, rush = game(scvs=[(42, 46)], probes=[(48, 50), (22, 50)], empty=False)
    rush.bunkers.step()
    probe = bot.workers[0]
    assert bot.reserved_workers == {probe.tag}
    assert 1 < probe.sent.distance_to((42, 46)) < 4                 # close enough to see what it does
    bot.enemy_units, bot.time = Things(), bot.time + 2
    rush.bunkers.step()
    assert bot.reserved_workers                                     # out of sight for a moment
    bot.time += config.BUNKER_SCV_MEMORY + 1
    rush.bunkers.step()
    assert not bot.reserved_workers and probe.sent == "stop"


def test_it_looks_around_while_their_main_looks_empty():
    bot, rush = game()
    rush.bunkers.step()
    probe = bot.workers[0]
    seen = set()
    for _ in range(8):
        seen.add(probe.sent)
        probe.position = probe.sent
        bot.time += 1
        rush.bunkers.step()
    assert len(seen) == 3 and all(p.x < NATURAL.x + 3 for p in seen)      # not behind the minerals
    bot.time = config.BUNKER_LOOK_UNTIL + 1
    rush.bunkers.step()
    assert not bot.reserved_workers


@pytest.mark.parametrize("why", [dict(empty=False), dict(race="Protoss"), dict(time=config.BUNKER_FOLLOW_UNTIL + 1), dict(probes=[(22, 50)])])
def test_nobody_stays_without_a_reason(why):
    bot, rush = game(**why)
    rush.bunkers.step()
    assert not bot.reserved_workers


def test_no_look_without_our_nexus():
    bot, rush = game()
    bot.townhalls = Things([thing(1, U.NEXUS, 20, 50)])
    rush.bunkers.step()
    assert not bot.reserved_workers


def test_a_probe_on_its_way_to_place_the_nexus_is_left_alone():
    bot, rush = game(scvs=[(42, 46)])
    bot.workers[0].orders = [NS(ability=NS(id=NS(name="PROTOSSBUILD_NEXUS")))]
    rush.bunkers.step()
    assert not bot.reserved_workers


def test_four_probes_go_for_the_builder_and_nobody_for_the_bunker():
    bot, rush = game(scvs=[(43, 45), (60, 60)], buildings=[(U.BUNKER, 42, 44, False)])
    assert [(t.tag, n) for t, n in rush.building_jobs()] == [(200, config.PROBES_ON_BUNKER_BUILDER)]
    rush.bunkers.step()
    assert not bot.reserved_workers                                 # the one that watched is free to go for it first


def test_an_unfinished_bunker_without_its_builder_is_killed():
    _, rush = game(buildings=[(U.BUNKER, 42, 44, False)])
    assert [(t.tag, n) for t, n in rush.building_jobs()] == [(100, config.PROBES_ON_BUILDING)]


def test_no_probes_against_marines_or_a_finished_bunker():
    building = dict(scvs=[(43, 45)], buildings=[(U.BUNKER, 42, 44, False)])
    _, rush = game(fighters=[(41, 44), (41, 45)], **building)
    assert not rush.building_jobs()
    _, rush = game(guns=[(44, 48)], **building)
    assert not rush.building_jobs()
    _, rush = game(buildings=[(U.BUNKER, 42, 44, True)])
    assert not rush.building_jobs()


def test_the_place_of_our_natural_counts_before_the_nexus_stands():
    bot, rush = game(scvs=[(43, 45)], buildings=[(U.BUNKER, 42, 44, False)])
    bot.townhalls = Things([thing(1, U.NEXUS, 10, 50)])
    assert rush.building_jobs()


def test_one_barracks_fills_a_bunker_slowly():
    assert bunker_crew(120, 1) == 1
    assert 2 < bunker_crew(170, 1) < 3
    assert bunker_crew(170, 2) > bunker_crew(170, 1)
    assert bunker_crew(400, 1) == 4


def test_the_look_goes_along_the_open_side():
    left, front, right, _ = stops_around(NATURAL, MINERALS)
    assert front.distance_to((50 - config.BUNKER_LOOK_RING, 50)) < 0.01
    assert left.distance_to(right) > config.BUNKER_LOOK_RING


def test_a_bunker_out_of_our_sight_counts_as_whole():
    # The game lists it with 0 health. Our first stalkers went for it, saw it, turned round and went again, three times a second.
    def strength(health):
        army = Army.__new__(Army)
        army._dps = lambda attacker, target: 20.0 if target.type_id is U.BUNKER else 10.0
        bunker = NS(type_id=U.BUNKER, health=health, shield=0)
        marine, stalker = NS(type_id=U.MARINE, health=45, shield=0), NS(type_id=U.STALKER, health=80, shield=80)
        return army._side([marine, bunker], [stalker]).hp, army._side([stalker], [marine, bunker]).dps
    assert strength(health=0) == strength(health=400)
    assert strength(health=100)[0] == 145                   # seen, and nearly down
    assert strength(health=0)[1] > 18                       # we shoot at the bunker most of the time
