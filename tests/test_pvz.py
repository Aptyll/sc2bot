from collections import Counter

from sc2.ids.unit_typeid import UnitTypeId as U

from bot import config
from bot.airsupport import Hangar, prefer
from bot.pvz import Situation, ZergPlan, ZergWatch, air_share, make_zerg_plan, roach_share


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
    p = make_zerg_plan(situation(time=bay_second, ground_supply=army, roach_share=0.6, bay=True))
    assert p.robos and p.bay and p.colossi and p.void_rays and p.stargates == 1
    mutas = air_share(Counter({U.MUTALISK: 12, U.ZERGLING: 60}))
    assert mutas > 0.5 and air_share(Counter()) == 0
    assert air_share(Counter({U.HYDRALISK: 10, U.CORRUPTOR: 2, U.ZERGLING: 40})) < config.PVZ_AIR_SHARE
    assert make_zerg_plan(situation(bay=True, air_share=mutas)).colossi == 0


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
