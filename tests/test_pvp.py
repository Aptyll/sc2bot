import asyncio
from collections import Counter
from types import SimpleNamespace

import pytest
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.units import Units

from bot import config, pvp
from bot.army import Army
from bot.macro import Macro
from tests.stand_ins import NO_FOUR_GATE, NO_SHIPS, NO_TWO_GATES

GROUND_ARMY = Counter({U.STALKER: 12, U.IMMORTAL: 4, U.ZEALOT: 6})
AIR_ARMY = Counter({U.VOIDRAY: 5, U.CARRIER: 1, U.STALKER: 3})
LATE = config.PVP_LATE_FROM


def plan(units=None, structures=None, time=LATE, bases=4, had=None):
    return pvp.plan(time, bases, Counter(units or {}), Counter(structures or {}), had)


def test_robos_come_one_by_one():
    assert plan(time=100, bases=2).robos == 0
    assert plan(time=config.PVP_ROBO_TIME, bases=2).robos == 1
    assert plan(time=config.PVP_SECOND_ROBO_TIME, bases=2).robos == 1      # two bases can't feed two
    assert plan(time=config.PVP_SECOND_ROBO_TIME, bases=3).robos == 2


def test_zealots_and_archons_come_after_the_first_stalkers():
    early, late = plan(GROUND_ARMY, time=config.PVP_LATE_FROM - 1), plan(GROUND_ARMY)
    assert not early.mix and early.archons == 0 and early.immortals == config.PVP_IMMORTALS     # stalkers and immortals
    assert late.archons == config.PVP_ARCHONS and late.mix["stalker"] >= late.mix["zealot"] > 0.3


def test_nothing_seen_is_a_ground_army():
    p = plan()
    assert not p.air and p.immortals == config.PVP_IMMORTALS


def test_one_stargate_or_a_few_flyers_change_nothing():
    assert not plan(GROUND_ARMY, {U.STARGATE: 1}).air
    assert not plan({U.ORACLE: 1, U.VOIDRAY: 1}).air            # almost nothing seen yet
    assert not plan(GROUND_ARMY + Counter({U.PHOENIX: 2})).air


def test_raiders_are_no_air_force():
    # LiquidP on the ladder (5231058, 6:05), two of the Phoenixes fake: we had 2 immortals and no disruptor for the next 5 minutes
    seen = Counter({U.ORACLE: 1, U.PHOENIX: 3, U.STALKER: 8, U.ADEPT: 2, U.ZEALOT: 2, U.IMMORTAL: 1})
    assert not plan(seen, {U.STARGATE: 1}).air
    assert not plan({U.ORACLE: 1, U.PHOENIX: 3}, {U.STARGATE: 1}).air
    assert plan({U.PHOENIX: 10, U.STALKER: 8}).air                                  # a whole fleet of them is one


def test_two_void_rays_early_or_a_fleet_beacon_are_an_air_force():
    assert plan({U.VOIDRAY: 2, U.STALKER: 2}, {U.STARGATE: 2}, time=290).air
    assert not plan({U.VOIDRAY: 1, U.STALKER: 2}, {U.STARGATE: 2}, time=290).air
    assert plan({U.STALKER: 8}, {U.STARGATE: 2, U.FLEETBEACON: 1}).air              # before the first ship is out


@pytest.mark.parametrize("front, theirs, stand", [
    ({U.IMMORTAL: 1, U.ZEALOT: 1}, {U.STALKER: 8, U.IMMORTAL: 1, U.ZEALOT: 4}, True),
    ({U.ZEALOT: 2}, {U.STALKER: 9, U.SENTRY: 1, U.ZEALOT: 2}, True),
    ({U.IMMORTAL: 1}, {U.STALKER: 8, U.SENTRY: 1, U.IMMORTAL: 1, U.ZEALOT: 3}, False),      # one alone holds nobody
    ({U.IMMORTAL: 1, U.ZEALOT: 1}, {U.STALKER: 7, U.ZEALOT: 5}, False),
    ({U.IMMORTAL: 4, U.ZEALOT: 4}, {U.STALKER: 4, U.ZEALOT: 8}, False),                     # too many of them
    ({}, {U.STALKER: 10, U.IMMORTAL: 1}, True),                                             # nothing to step back from
    ({U.ZEALOT: 2}, {}, False),
])
def test_stalkers_stand_and_shoot_behind_zealots_and_immortals(front, theirs, stand):
    assert pvp.stand(Counter({U.STALKER: 10, U.SENTRY: 2, **front}), Counter(theirs)) == stand


def test_an_air_army_brings_the_stalkers_back():
    p = plan(AIR_ARMY, {U.STARGATE: 2, U.FLEETBEACON: 1})
    assert p.air and p.immortals == p.mix["zealot"] == p.disruptors == 0        # they can't shoot up
    assert p.mix["stalker"] > 0.9 and p.archons


def test_a_plan_sticks_until_the_picture_clearly_changes():
    mixed = Counter({U.VOIDRAY: 3, U.STALKER: 10, U.IMMORTAL: 3})
    share = pvp.air_share(mixed, Counter())
    assert config.PVP_AIR_LEAVE < share < config.PVP_AIR_SHARE
    ground, air = plan(GROUND_ARMY), plan(AIR_ARMY)
    assert not plan(mixed, had=ground).air
    assert plan(mixed, had=air).air
    assert not plan(GROUND_ARMY, had=air).air


def test_memory_keeps_the_biggest_look_for_a_while():
    m = pvp.Memory()
    m.update(100, Counter({U.STALKER: 8}))
    m.update(102, Counter({U.STALKER: 5, U.IMMORTAL: 1}))       # same look: the most of each
    m.update(130, Counter({U.STALKER: 2}))
    assert m.peak() == Counter({U.STALKER: 8, U.IMMORTAL: 1})
    m.update(130 + config.PVP_MEMORY_SECONDS, Counter({U.ZEALOT: 3}))
    assert m.peak()[U.STALKER] <= 2 and m.peak()[U.ZEALOT] == 3


class Group(list):
    """As much of python-sc2's Units as these tests need."""

    @property
    def amount(self):
        return len(self)

    @property
    def ready(self):
        return Group(b for b in self if b.is_ready)


def robo(is_ready=True, is_powered=True):
    return SimpleNamespace(is_ready=is_ready, is_powered=is_powered)


def fake_macro(immortals=0, disruptors=0, phoenix_supply=0, late=True):
    return SimpleNamespace(immortals=lambda: immortals, disruptors=lambda: disruptors, robo_supply=lambda: 0, probe_supply=lambda: 0,
                           phoenix_supply=lambda: phoenix_supply, tempest_supply=lambda: 0, room_for_plan=lambda: late)


def leaves_room(used, robos, **macro):
    """May a gateway still make a zealot? All archons are there."""
    army = Army.__new__(Army)
    army.units = lambda: SimpleNamespace(of_type=lambda t: SimpleNamespace(amount=100))
    army.bot = SimpleNamespace(supply_used=used, midgame=SimpleNamespace(templar=False), already_pending=lambda t: 0, vespene=0,
                               structures=lambda t: Group(robos if t is U.ROBOTICSFACILITY else []),
                               pvp=plan(GROUND_ARMY), pvz=None, pvt=None, macro=fake_macro(**macro))
    return army._leaves_room(U.ZEALOT)


EACH = 4 * config.PVP_ROOM_PER_ROBO     # supply kept free for each robotics facility


@pytest.mark.parametrize("immortals, disruptors, robos, held", [
    (10, 3, [robo()] * 2, 0),                               # all there: nothing to keep free
    (0, 0, [robo()] * 2, 2 * EACH),                         # the next units of each robo
    (10, 0, [robo()] * 2, 4 * 3),                           # the disruptors as well, also while there is no bay yet
    (9, 3, [robo()] * 2, 4),                                # only one is missing
    (0, 0, [robo(), robo(is_ready=False)], 2 * EACH),       # also for one that is being built
    (0, 0, [robo(), robo(is_powered=False)], EACH),         # but not for one that can't build anything
    (0, 0, [robo()] * 4, 4 * config.PVP_ROOM_ROBO_UNITS),   # four of them don't keep half an army away
])
def test_supply_stays_free_for_the_next_immortals(immortals, disruptors, robos, held):
    have = {"immortals": immortals, "disruptors": disruptors}
    assert leaves_room(198 - held, robos, **have) and not leaves_room(199 - held, robos, **have)
    assert leaves_room(194 - held, robos, phoenix_supply=4, **have) and not leaves_room(195 - held, robos, phoenix_supply=4, **have)


def test_every_zealot_counts_after_a_lost_fight_and_before_the_late_mix():
    assert leaves_room(190, [robo()] * 2, late=False) and not leaves_room(191, [robo()] * 2, late=False)    # the next one of each robo
    assert leaves_room(194, [robo()], late=False)


@pytest.mark.parametrize("time, beaten, war, gas, gas_income, room", [
    (config.PVP_LATE_FROM, False, False, 0, 900, True),
    (config.PVP_LATE_FROM - 1, False, False, 0, 900, False),
    (config.PVP_LATE_FROM, True, False, 0, 900, False),
    (config.PVP_LATE_FROM, False, True, 0, 900, False),     # both armies grind each other down: fill every place
    (config.PVP_LATE_FROM, False, False, 0, 0, False),      # every geyser is empty: no immortal ever comes
    (config.PVP_LATE_FROM, False, False, 100, 0, True),
])
def test_when_the_last_supply_waits_for_better_units(time, beaten, war, gas, gas_income, room):
    m = Macro.__new__(Macro)
    m.losing, m.rebuilding = (lambda: beaten), (lambda: False)
    m.bot = SimpleNamespace(time=time, pvp=plan(GROUND_ARMY), vespene=gas, calculate_cost=lambda t: SimpleNamespace(vespene=100),
                            army=SimpleNamespace(at_war=lambda: war),
                            state=SimpleNamespace(score=SimpleNamespace(collection_rate_vespene=gas_income)))
    assert m.room_for_plan() is room
    m.bot.pvp = None
    assert not m.room_for_plan()


def test_no_room_is_kept_without_a_plan_or_a_robo():
    army = Army.__new__(Army)
    army.bot = SimpleNamespace(supply_used=196, midgame=SimpleNamespace(templar=False), structures=lambda t: Group(),
                               pvp=plan(GROUND_ARMY), pvz=None, pvt=None, macro=fake_macro(late=False), vespene=0)
    assert army._leaves_room(U.ZEALOT)
    army.bot.pvp = None
    assert army._leaves_room(U.ZEALOT)


def templar_army(templar, archons, gas, supply_left=20, late=False, archives=1):
    army = Army.__new__(Army)
    counts = {U.HIGHTEMPLAR: templar, U.ARCHON: archons}
    army.units = lambda: SimpleNamespace(of_type=lambda t: SimpleNamespace(amount=counts.get(t, 0)))
    army.bot = SimpleNamespace(vespene=gas, reserve_vespene=0, supply_left=supply_left,
                               structures=lambda t: SimpleNamespace(ready=[1] * archives), already_pending=lambda t: 0,
                               pvp=plan(GROUND_ARMY), pvz=None, midgame=SimpleNamespace(templar=False), macro=fake_macro(late=late))
    return army


@pytest.mark.parametrize("templar, archons, gas, supply_left, wanted", [
    (0, 0, 290, 20, False),                     # not enough for a pair: half an archon is no use
    (0, 0, 300, 20, True),
    (0, 0, 300, 3, False),                      # no room for the second half
    (1, 0, 150, 2, True),                       # the second half
    (0, config.PVP_ARCHONS, 2000, 20, False),
])
def test_templar_are_bought_in_pairs(templar, archons, gas, supply_left, wanted):
    assert templar_army(templar, archons, gas, supply_left).wants_templar() is wanted


@pytest.mark.parametrize("templar, archons, gas, held", [
    (0, 0, 100, 0), (0, 0, 200, 4),
    (1, 0, 0, 2),                               # stalkers must not take the place of the second half
    (0, config.PVP_ARCHONS, 2000, 0),
])
def test_supply_stays_free_for_archons(templar, archons, gas, held):
    assert templar_army(templar, archons, gas).held_supply() == held


@pytest.mark.parametrize("templar, archons, held", [
    (0, 0, 4 * config.PVP_ROOM_ARCHONS),        # also while there are no archives yet, whatever the gas
    (1, 0, 4 * config.PVP_ROOM_ARCHONS),
    (0, config.PVP_ARCHONS - 1, 4),
    (0, config.PVP_ARCHONS, 0),
])
def test_gateways_leave_room_for_the_next_archons(templar, archons, held):
    assert templar_army(templar, archons, gas=0, late=True, archives=0).held_supply() == held


@pytest.mark.parametrize("unit, minerals, gas, ok", [
    (U.ZEALOT, 400, 80, True),                  # held back is gas for an immortal, and a zealot needs none
    (U.ZEALOT, 370, 80, False),                 # its minerals stay held back
    (U.STALKER, 900, 80, False),
    (U.STALKER, 900, 150, True),
])
def test_held_back_gas_does_not_stop_zealots(unit, minerals, gas, ok):
    from bot.main import BulwarkBot

    cost = {U.ZEALOT: (100, 0), U.STALKER: (125, 50)}
    bot = SimpleNamespace(
        minerals=minerals, vespene=gas, reserve_minerals=275, reserve_vespene=100, macro=SimpleNamespace(saving_for=U.IMMORTAL),
        can_afford=lambda t: minerals >= cost[t][0] and gas >= cost[t][1],
        calculate_cost=lambda t: SimpleNamespace(minerals=cost[t][0], vespene=cost[t][1]))
    assert BulwarkBot.can_spend(bot, unit) is ok


def next_unit(minerals, gas, stalkers=8, zealots=9):
    """The next gateway unit while 275 minerals and 100 gas are held back for an immortal."""
    from sc2.units import Units

    army = Army.__new__(Army)
    kinds = [U.STALKER] * stalkers + [U.ZEALOT] * zealots + [U.SENTRY] * 3 + [U.IMMORTAL] * 6
    army.units = lambda: Units([SimpleNamespace(type_id=t) for t in kinds], None)
    army.army_supply, army.sentries_scheduled, army.wants_templar = lambda: 68, lambda: 3, lambda: False
    army.rush, army.pending = SimpleNamespace(lings=False, imminent=False, weaker=False), lambda t: 0
    army.flak, army.shipwatch = SimpleNamespace(wanted=lambda: False), NO_SHIPS
    army.bot = SimpleNamespace(
        time=780, minerals=minerals, vespene=gas, reserve_minerals=275, reserve_vespene=100, midgame_tech=False,
        pvp=plan(GROUND_ARMY, time=780), pvz=None, pvt=None, structures=lambda t: SimpleNamespace(ready=[1]), already_pending=lambda t: 0,
        gate=SimpleNamespace(wants_sentry=lambda sentries: False), four_gate=NO_FOUR_GATE,
        scouting=SimpleNamespace(read=SimpleNamespace(response=SimpleNamespace(mix={"stalker": 0.8, "zealot": 0.1, "sentry": 0.1}))),
        can_spend=lambda t: minerals - 125 >= 275 and gas - 50 >= 100,
        macro=SimpleNamespace(two_gates=NO_TWO_GATES, under_threat=lambda: False, losing_early=lambda: False, holding=lambda: False, gas_for_blink=False))
    return army.desired_type()


def test_zealots_when_the_gas_is_held_back():
    assert next_unit(6000, 200) == U.STALKER
    assert next_unit(6000, 80) == U.ZEALOT


class Buildings(list):
    amount = property(len)
    first = property(lambda self: self[0])
    ready = property(lambda self: Buildings(b for b in self if b.build_progress >= 1))


def robotics(progress=None, gas=300, gas_income=700, losing_early=False, supply_left=20, powered=True, built=1.0):
    """A Macro against Protoss with one robotics facility: idle, or this far with its unit, or not finished yet."""
    robo = SimpleNamespace(is_idle=progress is None, orders=[] if progress is None else [SimpleNamespace(progress=progress)],
                           is_powered=powered, build_progress=built)
    m = Macro.__new__(Macro)
    m.losing_early, m.robo_unit_wanted, m.two_gates = lambda: losing_early, lambda: U.IMMORTAL, NO_TWO_GATES
    m.bot = SimpleNamespace(
        pvp=plan(GROUND_ARMY), supply_left=supply_left, vespene=gas, structures=lambda t: Buildings([robo]),
        state=SimpleNamespace(score=SimpleNamespace(collection_rate_vespene=gas_income)),
        calculate_cost=lambda t: SimpleNamespace(minerals=275, vespene=100))
    return m


def test_disruptors_come_with_three_bases_and_not_against_flyers():
    at = config.PVP_BAY_TIME
    assert plan(time=at - 1).disruptors == 0 and plan(time=at, bases=2).disruptors == 0
    assert plan(time=at).disruptors == config.PVP_DISRUPTORS
    assert plan(AIR_ARMY, {U.STARGATE: 2, U.FLEETBEACON: 1}).disruptors == 0


def test_the_robotics_facility_makes_disruptors_between_the_immortals():
    def next_robo_unit(immortals, disruptors, bay=True, time=LATE):
        have = {U.IMMORTAL: immortals, U.DISRUPTOR: disruptors}
        m = Macro.__new__(Macro)
        m.bot = SimpleNamespace(
            pvp=plan(GROUND_ARMY, time=time), units=lambda t: SimpleNamespace(amount=have[t]), already_pending=lambda t: 0,
            state=SimpleNamespace(game_loop=0), structures=lambda t: SimpleNamespace(ready=[1] if bay else []))
        return m.robo_unit_wanted()

    assert next_robo_unit(1, 0) == U.IMMORTAL
    assert next_robo_unit(2, 0) == next_robo_unit(4, config.PVP_DISRUPTORS - 1) == U.DISRUPTOR
    assert next_robo_unit(3, config.PVP_DISRUPTORS) == next_robo_unit(3, 0, bay=False) == U.IMMORTAL
    assert next_robo_unit(config.PVP_IMMORTALS, config.PVP_DISRUPTORS) is None


def test_the_money_for_the_next_immortal_comes_first():
    assert robotics().immortal_due()
    assert not robotics(progress=0.5).immortal_due()
    assert robotics(progress=0.8).immortal_due()
    assert not robotics(losing_early=True).immortal_due()
    assert robotics(gas=20).immortal_due()                      # a few seconds
    assert not robotics(gas=20, gas_income=0).immortal_due()    # would stop all building for good
    assert not robotics(powered=False).immortal_due()           # its pylon is gone, the same
    assert not robotics(progress=0.8, powered=False).immortal_due()


def test_the_money_for_the_first_immortal_is_there_when_its_facility_stands():
    def seconds_left(s, **kw):
        return robotics(built=1 - s / config.ROBOTICS_SECONDS, powered=False, **kw).immortal_due()

    assert seconds_left(config.PVP_FIRST_IMMORTAL_AHEAD - 1)
    assert not seconds_left(config.PVP_FIRST_IMMORTAL_AHEAD + 1)
    assert not seconds_left(5, losing_early=True) and not seconds_left(5, gas=20, gas_income=0)


def units_first():
    """A Macro in the middle of build_structures() while units come before everything else."""
    async def nothing():
        return False

    m = robotics()
    m.saving_for, m.gas_for_blink = None, False
    m.pylons, m._core_due, m.eyes_first, m.units_first = nothing, lambda: False, lambda: None, lambda: True
    m.count = lambda t: 8
    m.bot.time, m.bot.minerals, m.bot.supply_used = 380, 120, 110
    m.bot.workers = SimpleNamespace(filter=lambda f: [])
    m.bot.structures = lambda t: SimpleNamespace(ready=[SimpleNamespace(is_idle=True, is_powered=True, orders=[])])
    m.bot.units, m.bot.already_pending = lambda t: [1], lambda t: 0
    m.bot.army = SimpleNamespace(rush=SimpleNamespace(imminent=False, proxied=False, units_first=lambda: None))
    m.bot.scouting = SimpleNamespace(read=SimpleNamespace(response=SimpleNamespace(rushed=False)))
    m.bot.gate = SimpleNamespace(build=nothing)
    m.holding = lambda: False
    return m


def test_the_next_immortal_comes_before_two_more_stalkers():
    """The robotics facility stood idle for 38 s, because every warpgate took money before it."""
    m = units_first()
    asyncio.run(m.build_structures())
    assert m.saving_for is U.IMMORTAL


def test_units_first_does_not_keep_the_third_nexus():
    """Two rules at once: the weaker we were, the less the one that takes its money back was asked."""
    m, asked = units_first(), []
    m.holding, m._drop_third = lambda: True, lambda: asked.append(1)
    asyncio.run(m.build_structures())
    assert asked and m.saving_for is U.IMMORTAL


def test_joining_templar_are_left_alone():
    """The formation called them back every second: one pair took 65 s to become an archon."""
    from sc2.position import Point2
    from sc2.units import Units

    from bot.strike import ROLE, Strike
    from bot.templar import TemplarControl

    class Templar:
        type_id, is_ready, is_hallucination = U.HIGHTEMPLAR, True, False

        def __init__(self, tag, x):
            self.tag, self.position = tag, Point2((x, 20))

        def distance_to(self, other):
            return self.position.distance_to(other.position)

    async def sent(action):
        return None

    home, out = [Templar(1, 20), Templar(2, 50), Templar(3, 24)], [Templar(4, 90), Templar(5, 52)]
    everyone = Units(home + out, None)
    bot = SimpleNamespace(time=600.0, time_formatted="10:00", units=lambda t: everyone, pvp=plan(GROUND_ARMY),
                          client=SimpleNamespace(_execute=sent))
    bot.army = SimpleNamespace(bot=bot, detached={4: ROLE, 5: ROLE}, units=lambda: everyone)
    bot.templar = TemplarControl(bot)
    bot.templar._loaded = True
    strike = Strike(bot.army)
    assert strike.units().amount == 2
    asyncio.run(bot.templar.merge())
    # 1 with 3, not with 2 further away, and nobody at home with the ones out on the map, although 5 stands next to 2.
    assert [bot.templar.busy(u) for u in home + out] == [True, False, True, True, True]
    assert strike.units().amount == 0
    bot.time += 7
    assert not bot.templar.busy(home[0])        # and are told again, if it took longer


def test_the_bay_does_not_research_the_range_of_colossi_we_never_build():
    m = Macro.__new__(Macro)
    m.upgrade_state, m.may_buy, m.units_first = lambda up: 0, lambda up: True, lambda: False
    bay = SimpleNamespace(is_powered=True, done=[])
    bay.research = bay.done.append
    m.bot = SimpleNamespace(pvp=plan(GROUND_ARMY), pvz=None, pvt=None,
                            structures=lambda t: SimpleNamespace(ready=SimpleNamespace(idle=[bay])))
    m.robo_research()
    assert not bay.done
    m.bot.pvp = None
    m.robo_research()
    assert bay.done


@pytest.mark.parametrize("time, minerals, gas_income, units, more", [
    (900, 1900, 900, GROUND_ARMY, 0), (900, 2500, 900, GROUND_ARMY, 1), (900, 5000, 900, GROUND_ARMY, 2),
    (590, 5000, 900, GROUND_ARMY, 0),           # until then the money has better uses
    (900, 5000, 0, GROUND_ARMY, 0),             # nothing for them to make
    (900, 5000, 900, AIR_ARMY, 0),              # immortals can't shoot up
])
def test_more_robotics_facilities_from_a_full_bank(time, minerals, gas_income, units, more):
    m = Macro.__new__(Macro)
    m.bot = SimpleNamespace(time=time, minerals=minerals, vespene=0, pvp=plan(units, time=time),
                            calculate_cost=lambda t: SimpleNamespace(vespene=100),
                            state=SimpleNamespace(score=SimpleNamespace(collection_rate_vespene=gas_income)))
    assert m.bank_robos() == more
    m.bot.pvp = None
    assert m.bank_robos() == 0


@pytest.mark.parametrize("type_id, free, have, units, kept", [
    (U.GATEWAY, 5, {}, GROUND_ARMY, True),                  # two robotics facilities, the bay, the archives, the stargate
    (U.GATEWAY, 6, {}, GROUND_ARMY, False),
    (U.FORGE, 5, {}, GROUND_ARMY, True),
    (U.ROBOTICSFACILITY, 5, {}, GROUND_ARMY, False),        # these places are for it
    (U.TEMPLARARCHIVE, 1, {}, GROUND_ARMY, False),
    (U.GATEWAY, 1, {U.ROBOTICSFACILITY: 2, U.ROBOTICSBAY: 1, U.STARGATE: 1}, GROUND_ARMY, True),        # only the archives left
    (U.GATEWAY, 1, {U.ROBOTICSFACILITY: 4, U.ROBOTICSBAY: 1, U.STARGATE: 1, U.TEMPLARARCHIVE: 1}, GROUND_ARMY, False),
    (U.GATEWAY, 4, {}, AIR_ARMY, False),                    # one robotics facility is enough, and no bay
    (U.GATEWAY, 3, {}, AIR_ARMY, True),
])
def test_the_last_places_in_the_main_are_for_tech(type_id, free, have, units, kept):
    m = Macro.__new__(Macro)
    m.bot = SimpleNamespace(pvp=plan(units), pvz=None)
    m.count, m._free_spots = (lambda t: {U.GATEWAY: 5, **have}.get(t, 0)), (lambda: free)
    assert m._keep_for_tech(type_id) is kept
    m.count = lambda t: 2 if t == U.GATEWAY else 0
    assert not m._keep_for_tech(type_id)                    # the first gateways go first


@pytest.mark.parametrize("time, held, read, bases, ours, theirs, seen, holding", [
    (180, False, True, 2, 900, 900, True, False),           # an early second gateway is read as an attack too: our own opening first
    (245, False, True, 2, 2000, 1000, True, True),          # four gateways: before 5:00 we have seen too little to be sure
    (245, False, True, 3, 1100, 1500, True, False),         # they took a third base
    (310, True, True, 2, 3000, 2000, True, True),           # ours is 1.5 times theirs, 1.7 times is enough
    (310, True, True, 2, 3500, 2000, True, False),
    (310, True, True, 2, 3500, 2000, False, True),          # but nobody looked lately
    (310, False, True, 2, 3500, 2000, False, False),        # it was called off after a look: only a bigger army starts it again
    (310, False, True, 2, 2900, 2000, False, True),
    (245, False, False, 2, 1000, 1500, True, False),        # nothing read: armies are too small to compare
    (270, False, False, 2, 1500, 1500, True, True),         # as big as ours on two bases
    (270, False, False, 2, 1700, 1500, True, False),
    (270, True, False, 2, 1700, 1500, True, True),
    (270, True, False, 2, 2000, 1500, True, False),
    (406, True, True, 2, 2000, 3000, True, False),          # it did not come
])
def test_everything_into_units_when_an_attack_from_two_bases_is_coming(time, held, read, bases, ours, theirs, seen, holding):
    assert pvp.hold(time, held, read, bases, ours, theirs, seen) is holding


@pytest.mark.parametrize("over_there, killed, holding", [
    (False, 0, True),        # five of theirs in front of our base are all we know of: no look at their army
    (True, 0, False),        # that is all they have at home
    (False, 1500, False)])   # these five are what is left of it
def test_the_first_few_in_front_of_our_base_dont_end_the_alarm(over_there, killed, holding):
    bot = SimpleNamespace(
        pvp=plan({U.STALKER: 9}), time=326.0, time_formatted="05:26", townhalls=SimpleNamespace(ready=SimpleNamespace(amount=2)),
        state=SimpleNamespace(game_loop=7300, score=SimpleNamespace(killed_value_units=killed)),
        army=SimpleNamespace(units=lambda: 2991.0, value=lambda army: army),
        scouting=SimpleNamespace(read=SimpleNamespace(has=lambda signal: True), base_count=lambda: 2, army_estimate=lambda: 1518.0,
                                 army_located=lambda: True, army_over_there=lambda: over_there))
    m = Macro.__new__(Macro)
    m.bot, m._held, m._held_since, m.held_for = bot, True, 210.0, 5.0
    assert m.holding() is holding
    assert m.held_for == (5.0 if holding else 121.0)


@pytest.mark.parametrize("finished, begun, waited, holding", [(2, 2, False, True), (1, 2, True, True), (1, 2, False, False), (1, 1, True, False)])
def test_everything_into_units_while_the_second_base_that_waited_is_being_built(finished, begun, waited, holding):
    m = Macro.__new__(Macro)
    m.bot = SimpleNamespace(pvp=plan(GROUND_ARMY), townhalls=SimpleNamespace(amount=begun, ready=SimpleNamespace(amount=finished)))
    m.two_gates, m._two_base_attack = SimpleNamespace(waited=waited), lambda: True
    assert m.holding() is holding


@pytest.mark.parametrize("immortals, air, time, council, blink", [
    (0, False, 230, True, True), (1, False, 260, False, True), (2, False, 300, False, False), (0, False, 400, False, False), (0, True, 230, False, False)])
def test_blink_waits_for_the_first_immortals(immortals, air, time, council, blink):
    macro = Macro.__new__(Macro)
    macro.bot = SimpleNamespace(pvp=SimpleNamespace(air=air), time=time)
    macro.immortals = lambda: immortals
    assert macro.blink_waits(research=False) is council
    assert macro.blink_waits() is blink


@pytest.mark.parametrize("holding, theirs", [(False, 700.0), (True, 4000.0)])
def test_the_first_few_in_sight_may_be_the_front_of_their_army(holding, theirs):
    army = Army.__new__(Army)
    army.bot = SimpleNamespace(pvt=None, scouting=SimpleNamespace(could_be_at=lambda where, seconds: 700.0, army_estimate=lambda: 4000.0),
                               macro=SimpleNamespace(holding=lambda: holding))
    assert army._behind(None) == theirs


def group(*types, flying=False):
    return Units([SimpleNamespace(tag=i, type_id=t, is_flying=flying) for i, t in enumerate(types)], None)


@pytest.mark.parametrize("real, left", [(False, [U.STALKER]), (True, [U.PHOENIX, U.STALKER])])
def test_nobody_leaves_his_place_for_a_phoenix_that_may_be_fake(real, left):
    army = Army.__new__(Army)
    army.bot = SimpleNamespace(scouting=SimpleNamespace(doubts=SimpleNamespace(over=real)))
    assert [u.type_id for u in army._without_onlookers(group(U.PHOENIX, U.STALKER))] == left


def test_only_those_who_shoot_up_go_after_flyers():
    army, stay = Army.__new__(Army), []
    army.defense_point = lambda: "the opening"
    army.stay = lambda units, where, group: stay.append(([u.type_id for u in units], where))
    ours, oracle, stalker = group(U.STALKER, U.ZEALOT, U.SENTRY, U.IMMORTAL), group(U.ORACLE, flying=True), group(U.STALKER)
    assert [u.type_id for u in army._shooters_only(ours, oracle)] == [U.STALKER, U.SENTRY]
    assert stay == [([U.ZEALOT, U.IMMORTAL], "the opening")]
    assert army._shooters_only(ours, [*oracle, *stalker]) is ours and len(stay) == 1       # somebody comes on foot: everyone


@pytest.mark.parametrize("immortals, holding, first", [
    (0, False, U.IMMORTAL), (1, False, U.OBSERVER), (1, True, U.IMMORTAL), (config.PVP_HOLD_IMMORTALS, True, U.OBSERVER)])
def test_the_second_immortal_comes_before_the_observer_when_an_attack_is_coming(immortals, holding, first):
    m, trained = Macro.__new__(Macro), []
    robo = SimpleNamespace(is_idle=True, is_powered=True, train=trained.append)
    m.bot = SimpleNamespace(
        pvp=SimpleNamespace(immortals=10), pvt=None, pvz=None, time_formatted="4:50", already_pending=lambda t: 0,
        structures=lambda t: SimpleNamespace(ready=SimpleNamespace(idle=[robo])),
        scouting=SimpleNamespace(read=SimpleNamespace(response=SimpleNamespace(need_detection=False))),
        units=lambda types: SimpleNamespace(amount=0, filter=lambda keep: SimpleNamespace(amount=0)),
        can_afford=lambda t: True, can_spend=lambda t: True)
    m.second_observer_due = m.prism_for_attack = m.prism_for_probes = lambda: False
    m._free_a_robo = m.eyes_first = lambda: None
    m._no_gas_for, m.robo_unit_wanted, m.immortals, m.holding = lambda t: False, lambda: U.IMMORTAL, lambda: immortals, lambda: holding
    m.two_gates = SimpleNamespace(on=False, above=False)
    m.train_robo()
    m.holding, m.two_gates.on = lambda: False, holding            # the same against an attack from one base
    m.train_robo()
    assert trained == [first, first]


class Soldier(SimpleNamespace):
    """At (x, 0). Reaches 6 cells, notes the last order."""
    def __init__(self, type_id, x, tag=1):
        super().__init__(type_id=type_id, position=Point2((x, 0)), tag=tag, is_flying=type_id in (U.PHOENIX, U.ORACLE), order=None,
                         ground_range=0.1 if type_id is U.ZEALOT else 6)

    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))

    def target_in_range(self, other):
        return self.distance_to(other) <= 6

    def has_buff(self, buff):
        return False

    def attack(self, where):
        self.order = where.position if isinstance(where, Soldier) else where


class Crowd(list):
    """Just enough of python-sc2's Units."""
    def filter(self, keep):
        return Crowd(u for u in self if keep(u))

    def closer_than(self, distance, to):
        return self.filter(lambda u: u.distance_to(to) < distance)

    def closest_to(self, to):
        return min(self, key=lambda u: u.distance_to(to))

    def closest_distance_to(self, to):
        return self.closest_to(to).distance_to(to)


def early(ours, theirs):
    army = Army.__new__(Army)
    army.bot = SimpleNamespace(pvp=object(), pvt=None, time=300.0, macro=SimpleNamespace(two_gates=NO_TWO_GATES))
    army.judge = SimpleNamespace(on=False, targets=lambda group, without=(): [e.position for e in theirs])
    army.engage, army.march = SimpleNamespace(dive=lambda *a: None), SimpleNamespace(passes=lambda u, goal: False)
    army.forts, army._upon_us_at = lambda: [], -99.0
    army._each = lambda group, control, target: [control(u) for u in group]
    return army, Crowd(ours), Crowd(theirs)


@pytest.mark.parametrize("theirs, fight", [
    ([(U.STALKER, 10)], True), ([(U.STALKER, 20)], False), ([(U.PHOENIX, 3)], False), ([(U.PROBE, 3)], False), ([(U.PROBE, 3), (U.STALKER, 8)], True)])
def test_a_probe_or_a_phoenix_that_looks_at_us_is_no_fight(theirs, fight):
    army, ours, foes = early([Soldier(U.STALKER, x) for x in range(4)], [Soldier(*e) for e in theirs])
    assert army._stand_and_shoot(ours, foes, Point2((0, 0))) is fight


def test_an_army_that_is_too_big_is_not_followed_from_the_place_where_we_wait():
    place = Point2((0, 0))
    army, ours, foes = early([Soldier(U.ZEALOT, 2), Soldier(U.ZEALOT, 15)], [Soldier(U.STALKER, 17.5), Soldier(U.STALKER, 40)])
    army._close_in(ours, foes, place, place, False, follow=False, tether=place)
    assert ours[0].order == place and ours[1].order == foes[0].position      # near nobody: stays. In reach of one: fights it
    foes[0].position = Point2((23, 0))                                       # 23 from our place, a step away from the second one
    army._close_in(ours, foes, place, place, False, follow=False, tether=place)
    assert ours[1].order == place
    army._close_in(ours, foes, place, place, False)                          # clearly stronger: everybody goes for the closest
    assert ours[0].order == foes[0].position


@pytest.mark.parametrize("above, goes", [(False, True), (True, False)])
def test_on_top_of_our_ramp_nobody_goes_far_from_the_place_where_we_wait(above, goes):
    army, ours, foes = early([Soldier(U.ARCHON, 4)], [Soldier(U.STALKER, 12)])
    army.bot.macro = SimpleNamespace(two_gates=SimpleNamespace(above=above))            # bot/two_gates.py
    army._makers_first = lambda near: near
    army._close_in(ours, foes, Point2((0, 0)), Point2((0, 0)), False, follow=False, tether=Point2((0, 0)))
    assert ours[0].order == (foes[0].position if goes else Point2((0, 0)))


@pytest.mark.parametrize("closest, upon", [(11, True), (15, False), (17, False)])
def test_we_step_up_to_them_near_our_place_only(closest, upon):
    army, ours, foes = early([Soldier(U.STALKER, x) for x in (0, 1)], [Soldier(U.STALKER, closest)])
    assert army._upon_us(ours, foes, closest) is upon
    foes[0].position = Point2((config.PVP_TETHER + 1, 0))                    # they step back
    assert not army._upon_us(ours, foes, config.PVP_TETHER + 1)


def test_zealots_wait_with_the_others_until_two_shooters_reach_the_enemy(monkeypatch):
    place, near, far = Point2((0, 0)), Soldier(U.ZEALOT, 9, tag=1), Soldier(U.STALKER, 13, tag=2)
    army, ours, foes = early([Soldier(U.ZEALOT, 2), Soldier(U.STALKER, 0), Soldier(U.STALKER, 1)], [near, far])
    army._stalker = lambda *order, **options: None
    goes = lambda: (army._close_in(ours, foes, place, place, False, follow=False, tether=place), ours[0].order)[1]
    assert goes() == place                                                   # one of the two reaches it with a step, the other doesn't
    near.position = Point2((7, 0))
    assert goes() == near.position
    ours.pop()                                                               # one shooter is not enough...
    assert goes() == place
    near.position = Point2((4, 0))                                           # ...unless it is upon the Zealot
    assert goes() == near.position
    near.position = Point2((9, 0))
    monkeypatch.setattr(config, "PVP_ZEALOTS_WAIT", 0)
    assert goes() == near.position


def test_we_fall_back_to_where_we_stood_not_to_another_base(monkeypatch):
    army, _, _ = early([Soldier(U.STALKER, 0)], [Soldier(U.STALKER, 10)])
    stood, front, between = Point2((96, 35)), Point2((84, 34)), Point2((95, 36))
    army.posts, army._stood = SimpleNamespace(middle=between), (stood, army.bot.time - 5)
    assert army._place(front) == stood
    army._stood = stood, army.bot.time - config.PVP_KEEP_PLACE               # long ago: where everybody would wait now
    assert army._place(front) == between
    army.posts.middle = None                                                 # two bases
    assert army._place(front) == front
    army._stood = stood, army.bot.time
    monkeypatch.setattr(config, "PVP_KEEP_PLACE", 0)
    assert army._place(front) == front


@pytest.mark.parametrize("minerals, seconds, progress, gateways, cancelled", [
    (300, 9, 0.2, True, True), (300, 4, 0.2, True, False), (300, 9, 0.5, True, False), (config.PVP_HOLD_BANK, 9, 0.2, True, False),
    (300, 9, 0.2, False, False)])           # only the size of their army speaks for an attack
def test_a_third_nexus_that_was_just_begun_is_cancelled_when_an_attack_is_coming(minerals, seconds, progress, gateways, cancelled):
    m, orders = Macro.__new__(Macro), []

    class Nexus(SimpleNamespace):
        def __call__(self, ability):
            orders.append(ability)

    m._held, m._held_since = True, 250.0
    m.bot = SimpleNamespace(time=250.0 + seconds, time_formatted="4:20", minerals=minerals, workers=Crowd(),
                            scouting=SimpleNamespace(read=SimpleNamespace(has=lambda signal: gateways)),
                            townhalls=SimpleNamespace(not_ready=[Nexus(build_progress=progress)], ready=SimpleNamespace(amount=2)))
    m._drop_third()
    assert orders == ([AbilityId.CANCEL_BUILDINPROGRESS] if cancelled else [])
    orders.clear()
    m.bot.townhalls.ready.amount = 1            # it is our second one, which waited (bot/two_gates.py)
    m._drop_third()
    assert not orders
