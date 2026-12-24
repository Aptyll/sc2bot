"""What we build against Terran on top of the stalkers."""

from collections import Counter
from dataclasses import replace
from types import SimpleNamespace

import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId as Up
from sc2.position import Point2

from bot import config
from bot.army import Army
from bot.build_read import Signal
from bot.lance import colossus, lance_gain
from bot.macro import Macro
from bot.pvt import TerranPlan, air_share, plan
from bot.pvz import ZergPlan
from tests.stand_ins import NO_LINES, NO_SHIPS, NO_TWO_GATES

BIO = Counter({U.MARINE: 40, U.MARAUDER: 15, U.SIEGETANK: 4, U.MEDIVAC: 6})


def _plan(time=540, bases=3, army=90, calm=True, units=BIO, had=None):
    return plan(time, bases, army, calm, units, had)


MECH = Counter({U.MARINE: 8, U.SIEGETANK: 6, U.CYCLONE: 4, U.MARAUDER: 4})


def _order(units, n=7):
    p, order, have = _plan(units=units), [], Counter({U.IMMORTAL: 1})
    for _ in range(n):
        unit = p.next_unit(have[U.COLOSSUS], have[U.IMMORTAL], bay_in=0)
        order.append(unit)
        have[unit] += 1
    return "".join(u.name[0] for u in order)


def test_three_colossi_come_first_then_by_turns():
    p = _plan()
    assert p.next_unit(0, 0, bay_in=None) is U.IMMORTAL
    assert p.next_unit(0, 0, bay_in=40) is U.IMMORTAL       # there is time for one, and both together hold the push that leaves at 5:00
    assert p.next_unit(0, 1, bay_in=20) is U.COLOSSUS       # another takes the gas of half a colossus
    assert _order(BIO) == "CCCIICI"


def test_immortals_get_their_turns_at_once_against_tanks_and_marauders():
    assert _order(MECH) == "CCICICI"
    assert _plan(units=MECH).next_unit(0, 1, bay_in=5) is U.IMMORTAL


def test_as_many_marauders_as_marines_are_no_armored_army():
    # In practice games the plan changed at 6:35: second robotics facility at 8:11, a stargate at 6:48.
    assert _plan(units=Counter({U.MARINE: 30, U.MARAUDER: 24, U.MEDIVAC: 5})).first == config.PVT_COLOSSI_FIRST
    assert _plan(units=Counter({U.MARINE: 30, U.MARAUDER: 10, U.SIEGETANK: 8})).first == config.PVT_COLOSSI_FIRST
    assert _plan(units=Counter({U.MARAUDER: 38, U.MEDIVAC: 4})).first == 0


def test_two_tanks_seen_early_are_no_armored_army():
    assert _plan(units=Counter({U.SIEGETANK: 2, U.MARAUDER: 3, U.MARINE: 2})).first == config.PVT_COLOSSI_FIRST


def test_stops_at_the_wanted_numbers():
    p = _plan()
    assert p.next_unit(config.PVT_COLOSSI, config.PVT_IMMORTALS, 0) is None
    assert p.next_unit(config.PVT_COLOSSI, 0, 0) is U.IMMORTAL
    assert p.next_unit(config.PVT_COLOSSI - 1, config.PVT_IMMORTALS, 0) is U.COLOSSUS


def test_the_bay_comes_right_after_the_robotics_facility():
    assert _plan(time=155, bases=2, army=2).robos == 0
    assert _plan(time=165, bases=2, army=2).robos == 1
    early = _plan(time=210, bases=2, army=6)
    assert early.bay and early.robos == 1
    assert not _plan(time=210, bases=2, army=4).bay
    assert not _plan(time=210, bases=1, army=6).bay
    assert _plan(time=400, bases=3, army=36).robos == 2
    assert not _plan(calm=False).bay


def test_what_was_started_stays_wanted_after_a_lost_fight():
    had = _plan()
    assert _plan(army=20, calm=False, had=had) == had


def test_many_vikings_mean_no_more_colossi():
    p = _plan(units=BIO + Counter({U.VIKINGFIGHTER: 11}))
    assert p.colossi == 0 and p.next_unit(2, 1, 0) is U.IMMORTAL


def test_an_army_that_flies_gets_stalkers():
    ships = Counter({U.BATTLECRUISER: 6, U.MARINE: 10})
    assert air_share(ships) > config.PVT_AIR_SHARE
    p = _plan(units=ships)
    assert p.air and p.next_unit(0, config.PVT_IMMORTALS_VS_AIR, 0) is None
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


@pytest.mark.parametrize("lance, distance, cooldown, order", [
    (False, 6.0, 0.0, "shoot"), (False, 6.0, 10.0, "closer"),       # range 7 against 5: a step back would put it out of its own reach
    (True, 6.0, 10.0, "back"),                                      # 9 against 5
    (False, 10.0, 0.0, "closer"), (True, 10.0, 0.0, "shoot")])      # it reaches 9 and both radii
def test_colossi_step_back_only_from_those_they_clearly_outrange(lance, distance, cooldown, order):
    class Unit(SimpleNamespace):
        def distance_to(self, other):
            return self.position.distance_to(other.position)

    class Crowd(list):
        def filter(self, keep):
            return Crowd(u for u in self if keep(u))

        def closest_to(self, to):
            return min(self, key=lambda u: u.distance_to(to))

    given = []
    marine = Unit(type_id=U.MARINE, position=Point2((distance, 0)), radius=0.375, is_flying=False, can_attack_ground=True, ground_range=5,
                  health=55, shield=0, health_max=55, shield_max=0)
    u = Unit(position=Point2((0, 0)), radius=1.0, weapon_cooldown=cooldown,
             attack=lambda e: given.append("shoot" if cooldown == 0 and distance <= 7 + 2 * lance + 1.375 else "closer"),
             move=lambda p: given.append("back" if p.x < 0 else "closer"))
    bot = SimpleNamespace(state=SimpleNamespace(upgrades={Up.EXTENDEDTHERMALLANCE} if lance else set()), in_map_bounds=lambda p: True,
                          calculate_unit_value=lambda t: SimpleNamespace(minerals=50, vespene=0))
    colossus(bot, u, Crowd([marine]), Point2((20, 0)))
    assert given == [order]


class _Buildings(list):
    ready = property(lambda self: self)
    amount = property(len)
    idle = property(lambda self: _Buildings(b for b in self if b.is_idle))


def robotics(progress=None, colossi=0, bay=True, gas=300, gas_income=700, supply_left=20, army=60, losing_early=False,
             lance=0.0, small_army=False, powered=True, units=BIO, robos=1, time=300, bay_in=0.0, weaker=False, near_ratio=99.0, bases=3,
             nexus_due=False, pushed=False):
    """A Macro against Terran with one robotics facility: idle, or this far with its unit."""
    robo = SimpleNamespace(is_idle=progress is None, is_powered=powered,
                           orders=[] if progress is None else [SimpleNamespace(progress=progress)])
    buildings = {U.ROBOTICSFACILITY: _Buildings([robo]), U.ROBOTICSBAY: _Buildings([SimpleNamespace(is_idle=True, is_powered=True)] * bay)}
    m = Macro.__new__(Macro)
    m.losing_early, m.units_first, m.upgrade_state = lambda: losing_early, lambda: False, lambda up: lance
    m.colossi, m.immortals, m.disruptors, m.small_army = lambda: colossi, lambda: colossi, lambda: 0, lambda: small_army
    m.bay_in = lambda: bay_in if bay else None
    m.want_nexus, m.push_expected = lambda: nexus_due, lambda *limits: pushed
    m.count, m.two_gates = lambda t: len(buildings[t]), NO_TWO_GATES
    m.bot = SimpleNamespace(
        pvp=None, pvz=None, pvt=replace(_plan(units=units), robos=robos), supply_left=supply_left, vespene=gas, structures=buildings.get,
        townhalls=SimpleNamespace(amount=bases),
        army=SimpleNamespace(army_supply=lambda: army, outmatched_at=-999.0, shipwatch=NO_SHIPS, linewatch=NO_LINES,
                             rush=SimpleNamespace(weaker=weaker, fighting=False, proxied=False, near_ratio=near_ratio)),
        scouting=SimpleNamespace(incoming_army=lambda: None,
                                 read=SimpleNamespace(response=SimpleNamespace(rushed=False, need_detection=False))),
        time=time, state=SimpleNamespace(score=SimpleNamespace(collection_rate_vespene=gas_income)),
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


def test_nothing_is_saved_for_a_colossus_while_the_bay_is_far_from_done():
    assert robotics(bay_in=30.0).robo_due() is U.IMMORTAL       # done before the bay is
    assert robotics(bay_in=18.0).robo_due() is None             # something for the gateways fits in between
    assert robotics(bay_in=5.0).robo_due() is U.COLOSSUS


@pytest.mark.parametrize("colossi, supply_used, due", [(0, 74, U.COLOSSUS), (3, 74, None), (0, 190, None)])
def test_the_first_colossi_wait_for_their_supply_with_the_money_put_aside(colossi, supply_used, due):
    # Gateways and probes took every two that came free: the bay stood at 4:32, the first colossus was begun at 5:02.
    m = robotics(colossi=colossi, supply_left=3, lance=1.0)
    m.immortals = lambda: 5
    m.bot.supply_used = supply_used
    assert m.robo_due() is due


def test_a_third_nexus_that_is_due_comes_before_the_first_colossus():
    # In one game the bay stood early, and the nexus came at 5:16, behind the colossus and its longer range.
    third = dict(bases=2, nexus_due=True, time=280)
    assert robotics(bay_in=5.0, **third).robo_due() is None
    assert robotics(**third).robo_due() is U.COLOSSUS                        # the bay stands: no more waiting
    assert robotics(colossi=1, progress=0.2, **third).robo_due() is None     # nor for the gas of the longer range
    late = {**third, "time": config.PVT_THIRD_FIRST_UNTIL}
    assert robotics(bay_in=5.0, **late).robo_due() is U.COLOSSUS             # the place may be blocked
    assert robotics(colossi=1, progress=0.2, **late).robo_due() is Up.EXTENDEDTHERMALLANCE


@pytest.mark.parametrize("change, expected", [
    ({}, True),                                     # no colossus begun yet
    ({"colossi": 1}, True), ({"colossi": 1, "ours": 2600}, False),      # one is: until our army is a fifth bigger than what we think he has
    ({"colossi": 1, "ours": 2600, "fight": True}, True), ({"colossi": 1, "ours": 2600, "limits": (1.5,)}, True),
    ({"their_bases": 3}, False), ({"time": config.PVT_PUSH_UNTIL}, False), ({"time": 345, "limits": (1.5, 345)}, False), ({"units": MECH}, False)])
def test_units_before_the_third_base_while_a_terran_stays_on_two(change, expected):
    # The push that left at 5:00 beat us four times out of four. Between 4:20 and 5:30 800 minerals and gas had gone into other things.
    state = {"colossi": 0, "ours": 1900, "fight": False, "their_bases": 2, "time": 290, "units": BIO, "limits": ()} | change
    m = robotics(colossi=state["colossi"], time=state["time"], units=state["units"])
    m.bot.scouting.base_count, m.bot.scouting.army_estimate = lambda: state["their_bases"], lambda: 2100
    m.bot.army.in_combat, m.bot.army.units, m.bot.army.value = state["fight"], list, lambda units: state["ours"]
    assert Macro.push_expected(m, *state["limits"]) is expected


@pytest.mark.parametrize("lead, time, fight, enough", [(1.3, 320, False, False), (1.6, 320, False, True), (1.0, 345, False, True), (1.6, 345, True, False)])
def test_the_lance_waits_for_a_clear_lead_or_the_clock_but_never_starts_in_a_fight(lead, time, fight, enough):
    m = robotics(colossi=1, time=time)
    m.push_expected = lambda *limits: Macro.push_expected(m, *limits)
    m.bot.scouting.base_count, m.bot.scouting.army_estimate = lambda: 2, lambda: 2000
    m.bot.army.in_combat, m.bot.army.units, m.bot.army.value = fight, list, lambda units: lead * 2000
    assert m.enough_for_lance() is enough


@pytest.mark.parametrize("near_ratio, due", [(99.0, U.COLOSSUS), (0.7, None)])
def test_a_stronger_army_stops_the_colossi_only_once_it_is_on_its_way(near_ratio, due):
    # Read at 4:58 in a practice game: 17 marines and marauders, at home. The first colossus came at 6:51 instead of 5:45.
    m = robotics(weaker=True, losing_early=True, near_ratio=near_ratio)
    m.units_first, m.rebuilding = lambda: True, lambda: False
    m.bot.army.in_combat = False
    assert m.robo_due() is due


def test_blink_forge_and_second_observer_wait_for_the_colossi():
    assert robotics(colossi=1).blink_waits(research=False) and not robotics(colossi=1, lance=0.1).blink_waits(research=False)
    assert robotics(colossi=1, lance=0.1).blink_waits() and not robotics(colossi=2, lance=0.1).blink_waits()
    assert not robotics(colossi=0, time=config.PVT_BLINK_AT_LATEST).blink_waits()
    assert robotics(colossi=1).colossi_come_first() and not robotics(colossi=2).colossi_come_first()
    assert not robotics(colossi=0, time=config.PVT_FORGE_AT_LATEST).colossi_come_first()
    assert not robotics(colossi=0, losing_early=True).colossi_come_first()
    assert not robotics(colossi=0, units=MECH).colossi_come_first()


@pytest.mark.parametrize("colossi, time, seen, units, due", [
    (1, 361, (), BIO, False),                       # an early Starport is all we know: the second colossus was 45 s late
    (2, 361, (), BIO, True),
    (1, 361, (U.BANSHEE,), BIO, True),              # it is real
    (0, 361, (U.BANSHEE,), BIO, False),             # Phobos: both observers came before the first immortal
    (1, 361, (), MECH, True),                       # no colossi first against these
    (1, config.SECOND_OBSERVER_FROM + 1, (), BIO, True)])
def test_the_second_observer_waits_for_the_second_colossus(colossi, time, seen, units, due):
    m = robotics(colossi=colossi, time=time, units=units)
    m.bot.scouting.read.response.need_detection, m.bot.scouting.first_seen = True, dict.fromkeys(seen, 300.0)
    assert m.second_observer_due() is due


@pytest.mark.parametrize("time, lag, colossi_early, geysers", [
    (165, 0, True, 2), (175, 0, True, 3), (230, 0, True, 4), (230, 0, False, 3),
    (230, 80, True, 3)])       # so few probes that it is 2:30 for us: as many as without the plan
def test_two_geysers_more_pay_for_the_colossi(time, lag, colossi_early, geysers, monkeypatch):
    monkeypatch.setattr(Macro, "bases", 2)
    m = robotics(time=time)
    m.bot.supply_used, m.bot.army.rush.imminent = 40, False
    m.count, m.colossi_early, m.plan_time = lambda t: 1, lambda: colossi_early, lambda: time - lag
    assert m.gas_target() == geysers


def test_the_second_facility_comes_right_after_the_bay():
    assert robotics(robos=2).robo_due() is U.ROBOTICSFACILITY
    assert robotics(robos=2, bay=False).robo_due() is U.ROBOTICSBAY
    m = robotics(robos=2, colossi=2, lance=1.0)
    m.bot.scouting.incoming_army = lambda: "a push"
    assert m.robo_due() is U.COLOSSUS                           # the facility's first unit would come after the fight


def test_storm_waits_for_colossi_or_spare_gas():
    assert robotics()._colossi_first()
    assert not robotics(colossi=config.PVT_COLOSSI_BEFORE_STORM)._colossi_first()
    assert not robotics(gas=config.PVT_STORM_GAS)._colossi_first()
    assert not robotics(units=BIO + Counter({U.VIKINGFIGHTER: 11}))._colossi_first()


def test_the_lance_comes_with_the_first_colossus():
    assert robotics(colossi=0).robo_due() is U.COLOSSUS
    assert robotics(colossi=1).robo_due() is Up.EXTENDEDTHERMALLANCE
    assert robotics(colossi=1, lance=0.5).robo_due() is U.COLOSSUS
    assert robotics(colossi=1, units=MECH).robo_due() is Up.EXTENDEDTHERMALLANCE
    assert robotics(colossi=1, pushed=True).robo_due() is U.COLOSSUS        # it takes 100 s: three stalkers help sooner


@pytest.mark.parametrize("quiet", [True, False])
def test_stronger_marines_on_paper_dont_stop_the_bay(quiet):
    # They were stronger on paper from 6:00 on in every practice game, and the bay came at 7:08 to 7:42.
    m = robotics(bay=False)
    m.units_first, m.rebuilding = lambda: True, lambda: False
    m.bot.army.in_combat = not quiet
    m.bot.scouting = SimpleNamespace(incoming_army=lambda: None)
    assert m.robo_due() is (U.ROBOTICSBAY if quiet else U.IMMORTAL)


@pytest.mark.parametrize("colossi, seen, units, time", [
    (0, {U.MEDIVAC}, BIO, config.PVT_PHOENIXES_BY),
    (config.PVT_PHOENIXES_AFTER, {U.MEDIVAC}, BIO, 240),
    (0, {U.BANSHEE}, BIO, 240),
    (0, {U.MEDIVAC}, MECH, 240)])
def test_the_phoenix_guards_wait_for_the_first_colossi(colossi, seen, units, time):
    m = robotics(colossi=colossi, units=units)
    m.bot.time = 300
    m.bot.scouting = SimpleNamespace(first_seen=seen, read=SimpleNamespace(has=lambda signal: False))
    assert m.stargate_time() == time


@pytest.mark.parametrize("why", [{"losing_early": True}, {"army": 5}, {"supply_left": 3, "colossi": 3, "lance": 1.0}, {"gas": 20, "gas_income": 0}])
def test_nothing_is_held_back_when_it_would_do_harm(why):
    assert robotics(**why).robo_due() is None


@pytest.mark.parametrize("colossi, supply, first", [
    (1, 120, U.COLOSSUS), (config.PVT_PRISM_FROM // 2, 120, U.WARPPRISM),
    (config.FRONT_PRISM_AFTER // 2, config.FRONT_PRISM_SUPPLY, U.COLOSSUS),
    (config.FRONT_PRISM_AFTER // 2 + 1, config.FRONT_PRISM_SUPPLY, U.WARPPRISM),        # our first big attack leaves soon
    (1, 194, U.COLOSSUS), (1, 196, U.WARPPRISM)])                                       # a colossus doesn't fit any more
def test_the_warp_prism_waits_for_the_units_that_fight(colossi, supply, first, monkeypatch):
    monkeypatch.setattr(config, "SECOND_OBSERVER_FROM", 10**6)
    m = robotics(colossi=colossi, lance=1)
    robo = m.bot.structures(U.ROBOTICSFACILITY)[0]
    trained = []
    robo.train = trained.append
    m.eyes_first = lambda: None
    m.bot.time, m.bot.time_formatted, m.bot.minerals, m.bot.reserve_minerals = 600, "10:00", 2000, 0
    m.bot.scouting = SimpleNamespace(read=SimpleNamespace(response=SimpleNamespace(need_detection=False)))
    m.bot.supply_used, m.units_first, m.bot.army.in_combat = supply, lambda: False, False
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


def test_nearly_full_only_units_that_cost_gas():
    a = Army.__new__(Army)
    macro = SimpleNamespace(_army_now=lambda: False, _no_gas_for=lambda unit: False)
    a.bot = SimpleNamespace(pvt=TerranPlan(first=4), supply_used=config.PVT_ZEALOT_SUPPLY, macro=macro)
    a.held_supply, a.immortal_supply, a.at_war = lambda: 0, lambda: 0, lambda: False
    assert not a._leaves_room(U.ZEALOT) and a._leaves_room(U.STALKER)
    a.at_war = lambda: True                     # people die: everything counts
    assert a._leaves_room(U.ZEALOT)
    a.at_war = lambda: False
    for name, value in (("supply_used", config.PVT_ZEALOT_SUPPLY - 2), ("pvt", None),
                        ("macro", SimpleNamespace(_army_now=lambda: True, _no_gas_for=lambda unit: False)),
                        ("macro", SimpleNamespace(_army_now=lambda: False, _no_gas_for=lambda unit: True))):
        before = getattr(a.bot, name)
        setattr(a.bot, name, value)
        assert a._leaves_room(U.ZEALOT), name
        setattr(a.bot, name, before)


# ----------------------------------------------- the first observer, raided or not --
def raided(time=180, army=4, facility=False, observer=False, signals=(), need=False, gas=60, gas_income=200, pvt=True):
    """A Macro against a Terran whose Reapers are in our base, with two stalkers."""
    m = robotics(time=time, army=army, gas=gas, gas_income=gas_income)
    buildings = {U.ROBOTICSFACILITY: _Buildings([SimpleNamespace(is_idle=True, is_powered=True, orders=[])] * facility),
                 U.CYBERNETICSCORE: _Buildings([1])}
    m.bot.structures, m.count = buildings.get, lambda t: len(buildings[t])
    m.bot.units = lambda types: [1] * observer if U.OBSERVER in types else []
    m.bot.already_pending = lambda t: 0
    m.bot.scouting.read = SimpleNamespace(has=lambda signal: signal in signals,
                                          response=SimpleNamespace(rushed=Signal.EARLY_POOL in signals, need_detection=need))
    if not pvt:
        m.bot.pvt = None
    return m


def test_a_terran_can_have_a_cloaked_banshee_at_half_past_four_so_we_dont_wait_for_a_sign_of_it():
    assert raided().eyes_first() is U.ROBOTICSFACILITY
    assert raided(facility=True).eyes_first() is U.OBSERVER
    assert raided(facility=True, observer=True).eyes_first() is None
    assert raided(time=config.PVT_EYES_FROM - 1).eyes_first() is None
    assert raided(time=config.PVT_EYES_UNTIL + 1).eyes_first() is None
    assert raided(time=config.PVT_EYES_UNTIL + 1, need=True).eyes_first() is U.ROBOTICSFACILITY     # we have seen one
    assert raided(pvt=False).eyes_first() is None
    assert raided(pvt=False, need=True).eyes_first() is U.ROBOTICSFACILITY


@pytest.mark.parametrize("case, before", [
    ({}, True),
    ({"army": 2}, False),                                       # the second stalker comes first
    ({"facility": True}, False),
    ({"pvt": False, "need": True}, False),
    ({"gas": 60, "gas_income": 0}, False),                      # it would never be paid for, and the gateways would wait with it
    ({"gas": 100, "gas_income": 0}, True),
    ({"signals": (Signal.PROXY,)}, False),                      # a real rush: every unit counts
    ({"signals": (Signal.WORKER_RUSH,)}, False),
    ({"signals": (Signal.TIMING_ATTACK,)}, False),
    ({"signals": (Signal.ONE_BASE,)}, False),
    ({"signals": (Signal.ONE_BASE, Signal.AIR)}, True)])        # one base with a starport is how the banshee comes
def test_the_facility_comes_before_the_next_unit_only_when_we_are_raided(case, before):
    assert raided(**case)._eyes_before_units() is before


# ----------------------------------------------- we wait for a push at our place --
class Soldier(SimpleNamespace):
    """Stands on a line, remembers its last order."""

    def __init__(self, type_id, x, reach=6.0):
        super().__init__(type_id=type_id, tag=id(self), position=Point2((x, 0)), reach=reach, is_flying=False, order=None)

    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))

    def target_in_range(self, e, bonus=0):
        return self.distance_to(e) <= self.reach + bonus

    def attack(self, target):
        self.order = target


class Crowd(list):
    amount = property(len)

    def filter(self, keep):
        return Crowd(u for u in self if keep(u))

    def closer_than(self, distance, to):
        return self.filter(lambda u: u.distance_to(to) < distance)

    def closest_to(self, to):
        return min(self, key=lambda u: u.distance_to(to))

    def closest_distance_to(self, to):
        return self.closest_to(to).distance_to(to)


def waiting(ours, theirs, *, time=360.0, seen=700.0, estimate=3400.0, over_there=False, tank=None, gun=U.SIEGETANK):
    """An Army against Terran before the judge decides, with a nexus at 0 and what we know of his army."""
    army = Army.__new__(Army)
    army.bot = SimpleNamespace(
        pvp=None, pvt=object(), time=time, time_formatted="06:00", structures=Crowd([Soldier(U.NEXUS, 0)]), macro=SimpleNamespace(holding=lambda: False),
        scouting=SimpleNamespace(could_be_at=lambda where, seconds: seen, army_estimate=lambda: estimate, army_located=lambda: over_there,
                                 army_over_there=lambda: over_there))
    army.judge = SimpleNamespace(on=time >= config.JUDGE_FROM)
    army._seen = {} if tank is None else {1: (Soldier(gun, tank), time - 5)}
    army._upon_us_at = -99.0
    return army, Crowd(ours), Crowd(theirs)


@pytest.mark.parametrize("change, waits", [({}, True), ({"time": config.JUDGE_FROM}, False), ({"tank": config.OUTRANGE_NEAR - 1}, False),
                                           ({"tank": config.OUTRANGE_NEAR + 9}, True), ({"tank": 12, "gun": U.CYCLONE}, False)])
def test_his_army_is_met_at_our_place_but_nobody_waits_for_tanks_and_cyclones(change, waits, monkeypatch):
    army, _, _ = waiting([], [], **change)
    assert army._waits_early() is waits
    monkeypatch.setattr(config, "PVT_WAITS", False)
    assert not army._waits_early()


@pytest.mark.parametrize("ours, change, go", [
    (4200, {}, False),                                  # three marines in sight: 3,250 stood behind them
    (4200, {"over_there": True}, True),                 # we have just seen all the others at his place
    (5200, {}, True),                                   # clearly stronger than everything he has
    (4200, {"time": config.JUDGE_FROM - 1, "seen": 2900.0, "over_there": True}, False)])
def test_nobody_walks_out_to_the_first_few_of_many(ours, change, go):
    army, _, _ = waiting([], [], **change)
    foes = Crowd([Soldier(U.MARINE, 14)])
    foes.exclude_type = lambda kinds: foes
    army.enemy_fighters, army.value = lambda: foes, lambda units: ours if units is army else 50.0
    army.bot.structures.of_type = lambda kinds: SimpleNamespace(ready=Crowd())
    army._without_onlookers = lambda enemies: enemies
    assert army._can_take_fight(army, Point2((14, 0))) is go
