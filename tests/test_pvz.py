from collections import Counter
from dataclasses import replace

import pytest
from sc2.ids.unit_typeid import UnitTypeId as U

from bot import config
from bot.airsupport import Hangar, prefer
from bot.macro import FORGE_UPGRADES
from bot.pvz import Situation, ZergPlan, ZergWatch, air_share, make_zerg_plan, roach_share
from tests.test_pvt import robotics


def situation(**kw):
    return Situation(**{"time": 480.0, "workers": 66, "ground_supply": 60.0, "calm": True, "gas": 300, **kw})


def test_the_first_stargate_waits_for_probes_stalkers_and_spare_gas():
    first, probes, army, gas = config.PVZ_STARGATES[0]
    ready = dict(time=first, workers=probes, ground_supply=army, gas=gas, colossi=config.PVZ_COLOSSI_FIRST)
    assert make_zerg_plan(situation(**ready)).stargates == 1
    for k, v in ready.items():
        assert make_zerg_plan(situation(**{**ready, k: v - 1})).stargates == 0
    late = {**ready, "time": config.PVZ_CARRIERS_WAIT, "colossi": 0}      # no colossus until now: don't wait any longer
    assert make_zerg_plan(situation(**late)).stargates >= 1


def test_colossi_against_everything_but_roaches_and_flyers():
    (second, _), (bay_second, army) = config.PVZ_ROBO, config.PVZ_BAY
    p = make_zerg_plan(situation(time=second - 1, ground_supply=army))
    assert not p.robos and not p.bay
    p = make_zerg_plan(situation(time=bay_second, ground_supply=army))
    assert p.robos == 1 and p.bay and p.colossi == config.PVZ_COLOSSI
    assert not make_zerg_plan(situation(time=bay_second, ground_supply=army, calm=False)).bay
    p = make_zerg_plan(situation(time=bay_second, ground_supply=army, their_flyers=True))     # phoenix guards first
    assert p.guards and not p.bay
    assert make_zerg_plan(situation(time=bay_second, ground_supply=army + config.PVZ_GUARDS_FIRST, their_flyers=True)).bay
    # Mostly roaches: Void Rays. But a bay that is paid for stays in use.
    p = make_zerg_plan(situation(time=bay_second, ground_supply=army, roach_share=0.6))
    assert not p.robos and not p.bay and not p.colossi and p.void_rays
    late = situation(time=bay_second, ground_supply=max(army, config.PVZ_VOID_FROM[1]), roach_share=0.6, bay=True)
    p = make_zerg_plan(late)
    assert p.robos and p.bay and p.colossi and not p.stargates                                  # one tech after the other
    assert make_zerg_plan(replace(late, colossi=config.PVZ_COLOSSI_FIRST)).stargates == 1
    assert make_zerg_plan(replace(late, their_flyers=True)).stargates == 1                      # phoenix guards don't wait
    mutas = air_share(Counter({U.MUTALISK: 12, U.ZERGLING: 60}))
    assert mutas > 0.5 and air_share(Counter()) == 0
    assert air_share(Counter({U.HYDRALISK: 10, U.CORRUPTOR: 2, U.ZERGLING: 40})) < config.PVZ_AIR_SHARE
    assert make_zerg_plan(situation(bay=True, air_share=mutas)).colossi == 0


def test_the_first_colossus_can_be_out_by_7_20():
    """Robotics Facility and bay 46 s each, the colossus 54 s without chrono boost."""
    (robo, robo_army), (bay, bay_army) = config.PVZ_ROBO, config.PVZ_BAY
    assert max(robo + config.ROBOTICS_SECONDS, bay) + config.BAY_SECONDS + 54 <= 7 * 60 + 30
    assert robo_army <= 28 and bay_army <= 32       # 14 and 16 stalkers, what we have at 5:00 and 5:45


def test_weapons_2_before_armor_1_only_against_zerg(monkeypatch):
    m = robotics()
    m.bot.pvz = None
    assert m.forge_order() is FORGE_UPGRADES
    m.bot.pvz = ZergPlan()
    names = [up.name for up in m.forge_order()]
    assert names[:3] == ["PROTOSSGROUNDWEAPONSLEVEL1", "PROTOSSGROUNDWEAPONSLEVEL2", "PROTOSSGROUNDARMORSLEVEL1"]
    assert sorted(names) == sorted(up.name for up in FORGE_UPGRADES)
    monkeypatch.setattr(config, "PVZ_WEAPONS_FIRST", False)
    assert m.forge_order() is FORGE_UPGRADES


def against_zerg(supply_used=130, need_detection=False, **kw):
    """A Macro against Zerg with one robotics facility: idle, or this far with its unit."""
    m = robotics(**{"time": 400, **kw})
    m.bot.pvt, m.bot.pvz, m.bot.supply_used = None, ZergPlan(robos=1, bay=True, colossi=config.PVZ_COLOSSI), supply_used
    m.bot.scouting.read.response.need_detection = need_detection
    m.losing = m.rebuilding = lambda: False
    return m


@pytest.mark.parametrize("why, due", [
    ({}, U.COLOSSUS),
    ({"bay_in": 5.0}, U.COLOSSUS),                                  # its money is there when the bay stands
    ({"bay_in": 20.0}, None),
    ({"supply_left": 1}, U.COLOSSUS),                               # the next pylon is for it, not for three stalkers
    ({"supply_left": 1, "colossi": config.PVZ_COLOSSI_FIRST}, None),
    ({"supply_left": 1, "supply_used": 190}, None),
    ({"progress": 0.5}, None),
    ({"colossi": config.PVZ_COLOSSI}, None)])
def test_the_first_colossi_against_zerg_come_before_stalkers(why, due):
    assert against_zerg(**why).robo_due() is due


def test_the_gateways_leave_room_for_the_next_two_colossi():
    assert against_zerg(progress=0.5).robo_supply() == 12
    assert against_zerg(progress=0.5, colossi=config.PVZ_COLOSSI - 1).robo_supply() == 6
    assert against_zerg(colossi=config.PVZ_COLOSSI).robo_supply() == 0
    busy, idle = against_zerg(progress=0.5, supply_used=180), against_zerg(supply_used=180)
    for m in (busy, idle):
        m.bot.minerals, m.saving_for = 100, None
    assert idle.robo_waits() and not busy.robo_waits()      # the money only when it can start one


def test_a_third_nexus_that_is_due_comes_before_the_bay():
    assert against_zerg(bay=False).robo_due() is U.ROBOTICSBAY
    assert against_zerg(bay=False, bases=2, nexus_due=True, time=config.PVZ_THIRD_FIRST_UNTIL - 1).robo_due() is None
    assert against_zerg(bay=False, bases=2, nexus_due=True, time=config.PVZ_THIRD_FIRST_UNTIL).robo_due() is U.ROBOTICSBAY


@pytest.mark.parametrize("why, kept", [
    ({"bay_in": 30.0}, False), ({"bay_in": 15.0}, True), ({"bay_in": 0.0}, True), ({"bay": False}, False), ({"colossi": 1}, False)])
def test_chrono_boost_is_ready_for_the_first_colossus(why, kept):
    m = against_zerg(**why)
    m.under_threat = lambda: False
    assert m._energy_for_a_colossus() is kept
    m.under_threat = lambda: True
    assert not m._energy_for_a_colossus()
    m.under_threat, m.bot.pvz = lambda: False, replace(m.bot.pvz, colossi=0)
    assert not m._energy_for_a_colossus()           # their army flies: the bay stands idle, the energy must not


@pytest.mark.parametrize("why, due", [
    ({"colossi": 1}, False), ({"colossi": config.PVZ_COLOSSI}, True), ({"colossi": 1, "time": config.PVZ_SECOND_OBSERVER + 1}, True),
    ({"colossi": 1, "need_detection": True}, True)])
def test_the_second_observer_against_zerg_waits_for_the_colossi(why, due):
    assert against_zerg(**{"time": config.SECOND_OBSERVER_FROM + 1, **why}).second_observer_due() is due


def test_void_rays_only_against_roaches():
    second, army = config.PVZ_VOID_FROM
    early = dict(time=second, workers=40, ground_supply=army, gas=0)
    flood = roach_share(Counter({U.ROACH: 20, U.ZERGLING: 30}))
    lings = roach_share(Counter({U.ROACH: 10, U.ZERGLING: 70}))
    p = make_zerg_plan(situation(**early, roach_share=flood))
    assert p.stargates == 1 and p.void_rays == config.PVZ_VOID_RAYS
    p = make_zerg_plan(situation(**early, roach_share=lings))
    assert p.stargates == 0 and p.void_rays == 0
    assert roach_share(Counter()) == 0


def test_under_threat_nothing_new_is_started():
    p = make_zerg_plan(situation(time=600, ground_supply=60, calm=False))
    assert p.stargates == 0 and not p.beacon
    p = make_zerg_plan(situation(time=600, ground_supply=60, calm=False, stargates=2, beacon=True))
    assert p.stargates == 1 and p.beacon      # what stands is used


def test_phoenix_guards_only_against_flyers():
    second, army = config.PVZ_VOID_FROM
    early = dict(time=second, workers=40, ground_supply=army, gas=0)
    p = make_zerg_plan(situation(**early))
    assert p.guards == 0 and p.stargates == 0
    p = make_zerg_plan(situation(**early, their_flyers=True))
    assert p.guards == config.PHOENIX_GUARDS and p.stargates == 1


def test_carriers_come_first_once_the_beacon_stands():
    p = ZergPlan(void_rays=3, carriers=8)
    assert p.next_flyer(0, 0, 0, beacon=False) is U.VOIDRAY
    assert p.next_flyer(0, 3, 0, beacon=False) is None
    assert p.next_flyer(0, 0, 0, beacon=True) is U.CARRIER
    assert p.next_flyer(0, 0, 8, beacon=True) is U.VOIDRAY
    assert ZergPlan(guards=2, carriers=8).next_flyer(1, 0, 0, beacon=True) is U.PHOENIX


def test_hydralisks_stop_void_rays_and_are_not_forgotten():
    watch = ZergWatch()
    watch.update(Counter({U.HYDRALISK: 6, U.ROACH: 20}))
    watch.update(Counter({U.ROACH: 20}))
    seen = watch.anti_air(Counter())
    assert seen == 900
    assert watch.anti_air(Counter({U.HYDRALISKDEN: 1})) > seen
    p = make_zerg_plan(situation(anti_air=seen, stargates=1, roach_share=0.7))
    assert p.void_rays == 0 and p.beacon


def test_flyers_shoot_what_can_shoot_back_first():
    hydra, roach, ling = (True, False, 90), (False, True, 145), (False, False, 35)
    order = sorted([roach, ling, hydra], key=lambda e: prefer(*e, armored_bonus=True))
    assert order == [hydra, roach, ling]
    assert sorted([roach, ling], key=lambda e: prefer(*e, armored_bonus=False)) == [ling, roach]


def test_hangar_counts_what_is_built_and_lost():
    h = Hangar()
    for p in (0.1, 0.5, 0.95, 0.05, 0.9, None):      # one finished, the next one too, then nothing in the making
        h.building(7, p)
    assert h.count[7] == Hangar.START + 2
    for _ in range(10):
        h.lost_one(7)
    assert h.count[7] == 0
    h.building(7, 0.5)
    h.building(7, None)                              # stopped halfway: no money, not finished
    assert h.count[7] == 0


def test_a_hydralisk_den_brings_the_observer_sooner():
    second, army = config.PVZ_DEN_ROBO
    roaches = dict(ground_supply=army, roach_share=0.6)
    assert make_zerg_plan(situation(time=second, den=True, **roaches)).robos == 1
    assert make_zerg_plan(situation(time=second, **roaches)).robos == 0
    assert make_zerg_plan(situation(time=second - 1, den=True, **roaches)).robos == 0
    assert make_zerg_plan(situation(time=second, den=True, calm=False, **roaches)).robos == 0
    assert make_zerg_plan(situation(time=second, den=True, **roaches)).colossi == 0      # only for the observer
