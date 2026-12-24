from collections import Counter

import pytest
from sc2.ids.unit_typeid import UnitTypeId as U

from bot import config
from bot.hunters import choose_prey, rested
from bot.midgame import Evidence, MidgamePlan, make_plan, tech_on
from bot.templar import best_storm, storm_gain

MARINE = (0.375, 55, 55, 50)      # radius, hp, max hp, cost
STALKER = (0.625, 160, 160, 175)


def at(x, y, unit):
    return (x, y, *unit)


def plan(units, structures=None, had=None):
    e = Evidence()
    e.update(Counter(units))
    return make_plan(e, Counter(structures or {}), had or MidgamePlan())


@pytest.fixture(autouse=True)
def no_forced_tech(monkeypatch):
    monkeypatch.delenv("BULWARK_TECH", raising=False)


def test_nothing_seen_adds_almost_nothing():
    p = plan({})
    assert (p.immortals, p.templar, p.hunters) == (1, False, 0)


def test_bio_calls_for_storm():
    assert plan({U.MARINE: 14, U.MARAUDER: 4}).templar


def test_roaches_call_for_immortals_not_storm():
    p = plan({U.ROACH: 16}, {U.ROACHWARREN: 1})
    assert p.immortals >= 2 and not p.templar and p.hunters == 0


def test_medivacs_and_ravens_call_for_hunters():
    assert plan({U.MEDIVAC: 2, U.RAVEN: 1}).hunters >= config.MIN_PHOENIX_HUNTERS
    assert plan({U.SIEGETANK: 3}).hunters >= config.MIN_PHOENIX_HUNTERS
    assert plan({U.MEDIVAC: 1}).hunters == 0


def test_evidence_and_choices_stick_after_units_are_forgotten():
    e = Evidence()
    e.update(Counter({U.HYDRALISK: 8}))
    first = make_plan(e, Counter(), MidgamePlan())
    e.update(Counter())
    assert first.templar and make_plan(e, Counter(), first).templar


def test_forced_tech(monkeypatch):
    monkeypatch.setenv("BULWARK_TECH", "templar+robo")
    p = plan({})
    assert p.templar and p.immortals == config.MAX_IMMORTALS and p.hunters == 0
    monkeypatch.setenv("BULWARK_TECH", "none")
    p = plan({U.MARINE: 30, U.MEDIVAC: 5})
    assert (p.immortals, p.templar, p.hunters) == (0, False, 0)


def test_storm_goes_into_the_clump():
    clump = [at(5 + 0.5 * i, 5, MARINE) for i in range(5)]
    loner = [at(0, 0, MARINE)]
    spot, gain = best_storm((0, 5), 9, clump + loner, [], 1.5, 50)
    assert 5 <= spot[0] <= 7 and gain > 150


def test_storm_out_of_reach_or_on_our_own_units():
    clump = [at(20, 0, MARINE)] * 6
    assert best_storm((0, 0), 9, clump, [], 1.5, 50) is None
    near = [at(5, 0, MARINE)] * 6
    ours = [at(5, 0, STALKER)] * 4
    assert storm_gain((5, 0), near, ours, 1.5, 50) < storm_gain((5, 0), near, [], 1.5, 50) / 3


def test_prey_choice_skips_well_covered_targets():
    # (priority, distance, cover value); our group is worth 1,000
    assert choose_prey([(10, 10, 2000), (8, 20, 100)], 1000) == 1
    assert choose_prey([(10, 10, 2000)], 1000) is None
    assert choose_prey([(1, 5, 0), (10, 15, 0)], 1000) == 1


def test_stalkers_leave_supply_for_templar_near_the_cap():
    from types import SimpleNamespace

    from sc2.ids.unit_typeid import UnitTypeId as U

    from bot.army import Army

    army = Army.__new__(Army)
    army.bot = SimpleNamespace(supply_used=190, midgame=SimpleNamespace(templar=True), structures=lambda t: [1], pvp=None, pvz=None, pvt=None,
                               macro=SimpleNamespace(robo_supply=lambda: 0, probe_supply=lambda: 0, phoenix_supply=lambda: 0,
                                                     tempest_supply=lambda: 0))
    army.army_supply = lambda: 100
    army.templar_missing = lambda: 6
    assert not army._leaves_room(U.STALKER)
    assert army._leaves_room(U.HIGHTEMPLAR)
    army.bot.supply_used = 180
    assert army._leaves_room(U.STALKER)
    army.bot.midgame.templar = False
    army.bot.supply_used = 196
    assert army._leaves_room(U.STALKER)
    army.bot.macro.robo_supply = lambda: 4      # an idle robotics facility wants to make an immortal
    assert not army._leaves_room(U.STALKER)
    army.bot.supply_used = 194
    assert army._leaves_room(U.STALKER)


def test_extra_tech_depends_on_the_enemy_race(monkeypatch):
    monkeypatch.delenv("BULWARK_TECH", raising=False)
    assert tech_on("Terran")
    assert not tech_on("Zerg") and not tech_on("Protoss") and not tech_on("Random") and not tech_on(None)
    monkeypatch.setenv("BULWARK_TECH", "auto")
    assert tech_on("Protoss")
    monkeypatch.setenv("BULWARK_TECH", "none")
    assert not tech_on("Terran")


def test_hunters_go_out_again_once_their_shields_are_back():
    assert rested(health=0.9, shields=0.7)
    assert not rested(health=0.6, shields=0.5)
    assert rested(health=0.7, shields=1.0)          # as good as it gets with half of the hull gone
    assert not rested(health=0.5, shields=1.0)
