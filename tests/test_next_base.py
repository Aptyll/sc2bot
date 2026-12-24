"""Where the next nexus goes when the first choice is blocked (9 of 63 ladder games ordered one spot for minutes)."""

import asyncio
from types import SimpleNamespace

import pytest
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
        third_base=SimpleNamespace(next_base=lambda: None),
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
