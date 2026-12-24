"""What we build against Terran on top of the stalkers."""

from collections import Counter
from types import SimpleNamespace

import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId as Up

from bot import config
from bot.lance import lance_gain
from bot.macro import Macro
from bot.pvt import air_share, plan
from bot.pvz import ZergPlan

BIO = Counter({U.MARINE: 40, U.MARAUDER: 15, U.SIEGETANK: 4, U.MEDIVAC: 6})


def _plan(time=540, bases=3, army=90, calm=True, units=BIO, had=None):
    return plan(time, bases, army, calm, units, had)


def test_immortals_until_the_bay_stands_then_by_turns():
    p = _plan()
    assert p.next_unit(0, 0, bay_ready=False) is U.IMMORTAL
    order, have = [], Counter({U.IMMORTAL: 1})
    for _ in range(6):
        unit = p.next_unit(have[U.COLOSSUS], have[U.IMMORTAL], bay_ready=True)
        order.append(unit)
        have[unit] += 1
    assert order[:2] == [U.COLOSSUS, U.COLOSSUS] and order.count(U.COLOSSUS) == 4


def test_stops_at_the_wanted_numbers():
    p = _plan()
    assert p.next_unit(config.PVT_COLOSSI, config.PVT_IMMORTALS, True) is None
    assert p.next_unit(config.PVT_COLOSSI, 0, True) is U.IMMORTAL
    assert p.next_unit(config.PVT_COLOSSI - 1, config.PVT_IMMORTALS, True) is U.COLOSSUS


def test_the_stalkers_come_first():
    early = _plan(time=390, bases=2, army=30)
    assert early.robos == 1 and not early.bay
    assert _plan(time=420, bases=3, army=46).bay
    assert _plan(time=420, bases=3, army=46).robos == 1
    assert _plan(time=490, bases=3, army=84).robos == 2
    assert not _plan(calm=False).bay


def test_what_was_started_stays_wanted_after_a_lost_fight():
    had = _plan()
    assert _plan(army=20, calm=False, had=had) == had


def test_many_vikings_mean_no_more_colossi():
    p = _plan(units=BIO + Counter({U.VIKINGFIGHTER: 11}))
    assert p.colossi == 0 and p.next_unit(2, 1, True) is U.IMMORTAL


def test_an_army_that_flies_gets_stalkers():
    ships = Counter({U.BATTLECRUISER: 6, U.MARINE: 10})
    assert air_share(ships) > config.PVT_AIR_SHARE
    p = _plan(units=ships)
    assert p.air and p.next_unit(0, config.PVT_IMMORTALS_VS_AIR, True) is None
    assert air_share(Counter({U.BANSHEE: 2, U.MARINE: 4})) < config.PVT_AIR_SHARE      # two flyers decide nothing
    assert air_share(BIO) == 0


def test_a_few_early_flyers_are_no_air_army():
    # What a copy of yenniku had shown us at 7:23. It then came with marines, marauders and tanks, and we had one immortal.
    seen = Counter({U.MARINE: 10, U.MARAUDER: 1, U.SIEGETANK: 1, U.BANSHEE: 2, U.VIKINGFIGHTER: 3})
    assert not _plan(time=443, units=seen).air


def _marine(x, y, hp=55):
    return (x, y, 0.375, hp, 55, 50)


def test_the_beam_goes_through_the_thickest_line():
    # Shooting along x, the beam burns along y: five marines side by side beat a weak one that stands alone.
    line = [_marine(8, y) for y in (-1.0, -0.5, 0.0, 0.5, 1.0)]
    alone = _marine(5, 6, hp=10)
    enemies = line + [alone]
    assert lance_gain((0, 0), line[2], enemies, 24) > lance_gain((0, 0), alone, enemies, 24)


@pytest.mark.parametrize("hp, more", [(20, True), (55, False)])
def test_a_kill_counts_extra(hp, more):
    e = _marine(8, 0, hp=hp)
    burnt = 50 * min(24, hp) / 55
    assert (lance_gain((0, 0), e, [e], 24) > burnt + 1) is more


class _Buildings(list):
    ready = property(lambda self: self)
    idle = property(lambda self: _Buildings(b for b in self if b.is_idle))


def robotics(progress=None, colossi=0, bay=True, gas=300, gas_income=700, supply_left=20, army=60, losing_early=False,
             lance=0.0, small_army=False, powered=True, units=BIO):
    """A Macro against Terran with one robotics facility: idle, or this far with its unit."""
    robo = SimpleNamespace(is_idle=progress is None, is_powered=powered,
                           orders=[] if progress is None else [SimpleNamespace(progress=progress)])
    buildings = {U.ROBOTICSFACILITY: _Buildings([robo]), U.ROBOTICSBAY: _Buildings([SimpleNamespace(is_idle=True, is_powered=True)] * bay)}
    m = Macro.__new__(Macro)
    m.losing_early, m.units_first, m.upgrade_state = lambda: losing_early, lambda: False, lambda up: lance
    m.colossi, m.immortals, m.small_army = lambda: colossi, lambda: colossi, lambda: small_army
    m.count = lambda t: len(buildings[t])
    m.bot = SimpleNamespace(
        pvp=None, pvz=None, pvt=_plan(units=units), supply_left=supply_left, vespene=gas, structures=buildings.get,
        army=SimpleNamespace(army_supply=lambda: army),
        state=SimpleNamespace(score=SimpleNamespace(collection_rate_vespene=gas_income)),
        calculate_cost=lambda t: SimpleNamespace(minerals=275, vespene=100),
        calculate_supply_cost=lambda t: 6 if t is U.COLOSSUS else 4)
    return m


def test_the_money_for_the_next_robotics_unit_comes_first():
    assert robotics().robo_due() is U.COLOSSUS
    assert robotics(progress=0.5).robo_due() is None
    assert robotics(progress=0.9).robo_due() is U.COLOSSUS
    assert robotics(powered=False).robo_due() is None           # takes no order: nothing waits for it


def test_the_bay_comes_before_more_units():
    assert robotics(bay=False).robo_due() is U.ROBOTICSBAY
    assert robotics(bay=False, progress=0.5).robo_due() is U.ROBOTICSBAY
    assert robotics(bay=False, small_army=True).robo_due() is U.IMMORTAL
    vikings = BIO + Counter({U.VIKINGFIGHTER: config.PVT_VIKINGS})
    assert robotics(bay=False, units=vikings).robo_due() is U.IMMORTAL      # they would shoot every colossus


def test_storm_waits_for_colossi_or_spare_gas():
    assert robotics()._colossi_first()
    assert not robotics(colossi=config.PVT_COLOSSI_BEFORE_STORM)._colossi_first()
    assert not robotics(gas=config.PVT_STORM_GAS)._colossi_first()
    assert not robotics(units=BIO + Counter({U.VIKINGFIGHTER: 11}))._colossi_first()


def test_the_lance_comes_with_the_first_colossus():
    assert robotics(colossi=1).robo_due() is Up.EXTENDEDTHERMALLANCE
    assert robotics(colossi=1, lance=0.5).robo_due() is U.COLOSSUS


@pytest.mark.parametrize("why", [{"losing_early": True}, {"army": 10}, {"supply_left": 3}, {"gas": 20, "gas_income": 0}])
def test_nothing_is_held_back_when_it_would_do_harm(why):
    assert robotics(**why).robo_due() is None


@pytest.mark.parametrize("colossi, first", [(1, U.COLOSSUS), (config.PVT_PRISM_FROM // 2, U.WARPPRISM)])
def test_the_warp_prism_waits_for_the_units_that_fight(colossi, first, monkeypatch):
    monkeypatch.setattr(config, "SECOND_OBSERVER_FROM", 10**6)
    m = robotics(colossi=colossi, lance=1)
    robo = m.bot.structures(U.ROBOTICSFACILITY)[0]
    trained = []
    robo.train = trained.append
    m.eyes_first = lambda: None
    m.bot.time, m.bot.time_formatted, m.bot.minerals, m.bot.reserve_minerals = 600, "10:00", 2000, 0
    m.bot.scouting = SimpleNamespace(read=SimpleNamespace(response=SimpleNamespace(need_detection=False)))
    m.bot.units = lambda types: SimpleNamespace(amount=1 if U.OBSERVER in types else 0,
                                                filter=lambda keep: SimpleNamespace(amount=0))
    m.bot.already_pending = lambda t: 0
    m.bot.can_afford = m.bot.can_spend = lambda t: True
    m.train_robo()
    assert trained == [first]


def test_the_same_rules_make_colossi_against_zerg():
    # bot/pvz.py says how many. No money is held back for the lance there.
    def zerg(plan=ZergPlan(robos=1, bay=True, colossi=3), **kw):
        m = robotics(**kw)
        m.bot.pvt, m.bot.pvz = None, plan
        return m.robo_due()
    assert zerg(bay=False) is U.ROBOTICSBAY
    assert zerg() is U.COLOSSUS
    assert zerg(colossi=1) is U.COLOSSUS
    assert zerg(colossi=3) is None
    assert zerg(bay=False, small_army=True) is None
    assert zerg(plan=ZergPlan(), bay=False) is None
