"""Where the next nexus goes when the first choice is blocked (9 of 63 ladder games ordered one spot for minutes)."""

import asyncio
from types import SimpleNamespace

import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.macro import Macro

HOME, NATURAL, THIRD, FOURTH = Point2((20.5, 20.5)), Point2((50.5, 20.5)), Point2((80.5, 20.5)), Point2((110.5, 20.5))


class Things(list):
    def closer_than(self, d, p):
        return [q for q in self if q.distance_to(p) < d]


@pytest.fixture
def macro(monkeypatch):
    """A macro module that owns HOME, on a map where `blocked` holds the spots the game refuses right now."""
    m = Macro.__new__(Macro)
    m._base_blocked, m._base_tries, m._base_paused = {}, {}, {}
    m.blocked = set()
    monkeypatch.setattr(Macro, "bases", property(lambda self: len(self.bot.townhalls)))

    async def walk(pairs):
        return [a.distance_to(b) for a, b in pairs]

    async def can_place_single(_, spot):
        return spot not in m.blocked

    m.bot = SimpleNamespace(
        time=600.0, time_formatted="10:00", start_location=HOME, townhalls=Things([HOME, NATURAL]), enemy_structures=Things(),
        expansion_locations_list=[FOURTH, THIRD, NATURAL, HOME], EXPANSION_GAP_THRESHOLD=15,
        client=SimpleNamespace(query_pathings=walk), can_place_single=can_place_single,
        third_base=SimpleNamespace(next_base=lambda: None), natural=NATURAL,
        army=SimpleNamespace(rush=SimpleNamespace(cannons=SimpleNamespace(rushed=False, goal=None))),
        unblock=SimpleNamespace(soon=False, team=set(), just_cleared=False),
        mineral_field=Things([HOME, NATURAL, THIRD, FOURTH]), scouting=SimpleNamespace(structures={}))
    monkeypatch.setattr(m, "hot", lambda where: False)
    return m


def spot(m):
    return asyncio.run(m.next_base_spot())


def test_the_closest_free_base_is_next(macro):
    assert spot(macro) == (THIRD, True)


def test_the_planned_third_comes_first(macro):
    macro.bot.third_base.next_base = lambda: FOURTH
    assert spot(macro) == (FOURTH, True)


def test_a_building_on_the_spot_is_skipped_at_once(macro):
    macro.blocked = {THIRD}
    macro.bot.enemy_structures.append(THIRD)
    assert spot(macro) == (FOURTH, True)


def test_an_enemy_on_the_spot_gets_a_moment_to_leave(macro):
    macro.blocked = {THIRD}
    assert spot(macro) == (THIRD, False)
    for _ in range(int(config.BASE_BLOCKED_PATIENCE / 0.5)):
        macro.bot.time += 0.5
        answer = spot(macro)
    assert answer == (FOURTH, True)
    macro.blocked = set()  # it left: back to the better base
    assert spot(macro) == (THIRD, True)


def test_probes_sent_in_vain_lead_to_another_base(macro):
    for _ in range(config.BASE_SPOT_TRIES):
        assert spot(macro) == (THIRD, True)
        macro._note_base_try(THIRD)
        macro.bot.time += 8
    assert spot(macro) == (FOURTH, True)
    macro.bot.time += config.BASE_SPOT_PAUSE
    assert spot(macro) == (THIRD, True)


def test_a_mined_out_a_held_and_a_burning_base_are_skipped(macro, monkeypatch):
    macro.bot.mineral_field.remove(THIRD)
    assert spot(macro) == (FOURTH, True)
    macro.bot.mineral_field.append(THIRD)
    macro.bot.scouting.structures = {1: SimpleNamespace(position=THIRD)}  # seen a while ago, out of sight now
    assert spot(macro) == (FOURTH, True)
    macro.bot.scouting.structures = {}
    monkeypatch.setattr(macro, "hot", lambda where: where == THIRD)
    assert spot(macro) == (FOURTH, True)


def test_our_natural_is_not_given_up_because_of_a_cannon_rush(macro):
    """CannonWatch says when it is free. A lone pylon of theirs at its edge used to rule it out for good."""
    macro.bot.townhalls.remove(NATURAL)
    macro.bot.time = 100.0
    macro.bot.scouting.structures = {1: SimpleNamespace(position=NATURAL.offset((8, 0)), type_id=U.PYLON)}
    assert spot(macro) == (None, False)
    macro.bot.army.rush.cannons.rushed = True
    assert spot(macro) == (NATURAL, True)
    macro.bot.scouting.structures[2] = SimpleNamespace(position=NATURAL.offset((8, 4)), type_id=U.GATEWAY)
    assert spot(macro) == (None, False)


def test_nothing_waits_when_no_base_works(macro):
    macro.blocked = {THIRD, FOURTH}
    macro.bot.enemy_structures += [THIRD, FOURTH]
    assert spot(macro) == (None, False)


def test_a_blocked_natural_is_not_swapped_for_a_far_base_early_on(macro):
    macro.bot.townhalls.remove(NATURAL)
    macro.bot.time, macro.blocked = 70.0, {NATURAL}
    macro.bot.enemy_structures.append(NATURAL)
    assert spot(macro) == (None, False)
    macro.bot.time = config.NATURAL_ONLY_UNTIL + 1.0
    assert spot(macro) == (THIRD, True)


def test_the_natural_stays_first_when_no_way_leads_to_its_middle(macro):
    """An enemy pylon we haven't seen stands on it: the game finds no way there, and the probe set out for the next base."""
    async def walk(pairs):
        return [0 if b == NATURAL else a.distance_to(b) for a, b in pairs]

    macro.bot.townhalls.remove(NATURAL)
    macro.bot.time, macro.bot.client.query_pathings = 63.0, walk
    assert spot(macro) == (NATURAL, True)


def test_the_creep_of_a_dead_hatchery_is_worth_the_wait(macro):
    macro.bot.townhalls.remove(NATURAL)
    macro.bot.time, macro.blocked = 100.0, {NATURAL}
    macro.bot.unblock.just_cleared = True
    for _ in range(4):
        macro.bot.time += 4.0
        assert spot(macro) == (NATURAL, False)


def test_while_probes_clear_the_natural_we_save_for_its_nexus(macro):
    macro.bot.townhalls.remove(NATURAL)
    macro.bot.enemy_structures.append(NATURAL)
    macro.bot.time, macro.blocked = 70.0, {NATURAL}
    macro.bot.unblock.soon = True
    assert spot(macro) == (NATURAL, False)


class Probe:
    def __init__(self, tag, where):
        self.tag, self.position, self.went, self.built = tag, where, [], []

    def distance_to(self, p):
        return self.position.distance_to(p)

    def move(self, p):
        self.went.append(p)

    def build(self, what, p):
        self.built.append(p)

    def stop(self):
        self.went.clear()


def walker(macro, minerals, income, probe_at):
    """A macro module that saves for a nexus at THIRD, with one probe for the job."""
    probe, bot = Probe(7, probe_at), macro.bot
    macro._walker, macro._walker_wanted = None, -99.0
    bot.minerals = minerals
    bot.calculate_cost = lambda t: SimpleNamespace(minerals=400)
    bot.state = SimpleNamespace(score=SimpleNamespace(collection_rate_minerals=income))
    bot.reserved_workers = set()
    bot.economy = SimpleNamespace(pick_worker=lambda near: probe)
    bot.safety = SimpleNamespace(can_build=lambda start, where: True)
    bot.workers = SimpleNamespace(find_by_tag=lambda tag: probe if tag == probe.tag else None)
    return probe


def test_the_nexus_probe_arrives_with_the_money(macro):
    # 30 away is 8.8 s on foot. At 1,200 a minute, 123 minerals come in on the way.
    probe = walker(macro, 250, 1200, NATURAL)
    macro._walk_ahead(THIRD)
    assert not probe.went and not macro.bot.reserved_workers
    macro.bot.minerals = 300
    macro._walk_ahead(THIRD)
    assert probe.went == [THIRD] and macro.bot.reserved_workers == {7}


def test_the_probe_that_walked_ahead_builds_the_nexus(macro):
    probe = walker(macro, 390, 1200, NATURAL)
    macro._walk_ahead(THIRD)
    macro.bot.economy.pick_worker = lambda near: None  # nobody else is needed
    assert macro.expand(THIRD)
    assert probe.built == [THIRD] and not macro.bot.reserved_workers and macro._walker is None


def test_the_probe_goes_back_to_work_when_the_nexus_is_off(macro):
    probe = walker(macro, 390, 1200, NATURAL)
    macro._walk_ahead(THIRD)
    macro.bot.time += 1
    macro.call_off_walker()
    assert macro.bot.reserved_workers == {7}
    macro.bot.time += 2
    macro.call_off_walker()
    assert not macro.bot.reserved_workers and not probe.went


def test_the_nexus_probe_does_not_walk_into_enemies(macro):
    probe = walker(macro, 390, 1200, NATURAL)
    macro._walk_ahead(THIRD)
    macro.bot.safety.can_build = lambda start, where: False
    macro._walk_ahead(THIRD)
    assert not macro.bot.reserved_workers and not probe.went
    macro.bot.economy.pick_worker = lambda near: None
    assert not macro.expand(THIRD) and not probe.built


def test_a_road_where_probes_die_leads_to_another_base(macro):
    walker(macro, 390, 1200, NATURAL)
    find = macro.bot.workers.find_by_tag
    for _ in range(config.BASE_SPOT_TRIES):
        assert spot(macro) == (THIRD, True)
        macro.bot.workers.find_by_tag = find
        macro._walk_ahead(THIRD)
        macro.bot.workers.find_by_tag = lambda tag: None  # it died
        macro.bot.time += 5
        macro._walk_ahead(THIRD)
        assert not macro.bot.reserved_workers
    assert spot(macro) == (FOURTH, True)
