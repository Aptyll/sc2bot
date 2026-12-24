"""What macro does with a full bank, and with buildings under fire."""

import asyncio
from types import SimpleNamespace

import pytest
from sc2.data import Race
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId as Up
from sc2.position import Point2

from bot import config
from bot import macro as macro_module
from bot.army import WARP_ABILITY, WARP_COOLDOWN, Army
from bot.build_read import Signal
from bot.macro import FORGE_UPGRADES, Macro
from bot.pvt import TerranPlan
from tests.stand_ins import NO_FOUR_GATE, NO_SHIPS, NO_TWO_GATES


# What Army.rush says while nobody rushes us.
NO_RUSH = SimpleNamespace(imminent=False, weaker=False, proxied=False, lings=False, pressed=False, beaten=False, units_first=lambda: None,
                          contested=lambda spot, radius=0: False, cannons=SimpleNamespace(rushed=False, only_a_pylon=False, goal=None))
NO_FLYERS = SimpleNamespace(wanted=lambda: False)


async def _no():
    return False


NO_GATE = SimpleNamespace(build=_no, wants_sentry=lambda sentries: False)


def macro(minerals=0, time=900, workers=72):
    m = Macro.__new__(Macro)
    m._unfinished, m._shot_down, m.cancelled = {}, [], 0
    m.losing_for, m.most_bases, m.two_gates = 0.0, 3, NO_TWO_GATES
    m.count = lambda t: 12
    m.under_threat = lambda: False
    m.bot = SimpleNamespace(
        time=time, time_formatted="15:00", minerals=minerals, workers=SimpleNamespace(amount=workers), pvp=None, pvz=None, pvt=None,
        army=SimpleNamespace(rush=NO_RUSH, waiting_production=0, shipwatch=NO_SHIPS),
        economy=SimpleNamespace(workers_total=lambda: workers, running_dry=lambda: False),
        state=SimpleNamespace(score=SimpleNamespace(collection_rate_minerals=46 * workers)),
        unblock=SimpleNamespace(soon=False, team=set(), just_cleared=False), gate=NO_GATE,
        scouting=SimpleNamespace(read=SimpleNamespace(response=SimpleNamespace(extra_gateways=0)), structures={}),
        structures=lambda t: SimpleNamespace(ready=SimpleNamespace(amount=12)))
    return m


def test_a_pylon_does_not_open_the_savings_to_the_gateways(monkeypatch):
    """build_structures() orders the pylon before it comes to the nexus we save for, and is not asked again for half a second."""
    abilities = {U.PYLON: "a pylon", U.NEXUS: "a nexus"}

    def saving_after(ordered, saved=U.NEXUS):
        m = macro(minerals=170)
        m._saved_for, m.saving_for, m.gas_for_blink = saved, None, False
        m.bot.game_data = SimpleNamespace(units={t.value: SimpleNamespace(creation_ability=SimpleNamespace(id=a)) for t, a in abilities.items()})
        m._go_on_saving([SimpleNamespace(ability=abilities[ordered])], blink_gas=True)
        assert m.gas_for_blink == (m.saving_for is Up.BLINKTECH)
        return m.saving_for

    assert saving_after(U.PYLON) is U.NEXUS
    assert saving_after(U.NEXUS) is None                # bought
    assert saving_after(U.PYLON, saved=None) is None
    assert saving_after(U.PYLON, saved=Up.BLINKTECH) is Up.BLINKTECH
    monkeypatch.setattr(config, "KEEP_SAVING", False)
    assert saving_after(U.PYLON) is None


def test_with_few_probes_the_plan_waits_for_them():
    def plan(time, workers):
        return macro(time=time, workers=workers).plan_time()

    for time, workers in ((120, 20), (180, 27), (240, 38), (300, 47), (360, 56), (420, 64), (900, 70)):
        assert plan(time, workers) == time             # a quiet game runs by the clock
    assert plan(300, 30) == 180 + 60 * 5 / 9           # an early attack was held: no forge and no stargate yet
    assert plan(600, 30) == 600 - config.PLAN_LAG      # but it doesn't wait forever
    assert plan(900, 0) == 900 - config.PLAN_LAG


def wanted_gates(time, workers, minerals=100, waiting=0, have=4, extra=0, threat=False, bases=3, robos=0):
    """How many gateways does the bot want?"""
    m = macro(minerals, time=time, workers=workers)
    m.count = lambda t: have
    m.bot.structures = lambda t: SimpleNamespace(ready=SimpleNamespace(amount=robos if t is U.ROBOTICSFACILITY else have))
    m.under_threat = lambda: threat
    m.bot.townhalls = SimpleNamespace(amount=bases, ready=SimpleNamespace(amount=bases))
    m.bot.economy.ideal_worker_count = lambda: 70
    m.bot.army.waiting_production = waiting
    m.bot.scouting.read.response.extra_gateways = extra
    return m.gateway_target()


def test_no_more_gateways_than_few_probes_can_feed(monkeypatch):
    monkeypatch.setattr(config, "GATES_BY_INCOME", False)
    assert wanted_gates(300, 47) == 5
    assert wanted_gates(300, 28) == 3
    assert wanted_gates(360, 54) == 9
    assert wanted_gates(360, 30) == 3
    assert wanted_gates(300, 28, minerals=300) == 5           # all of them busy and money left: one more
    assert wanted_gates(300, 28, minerals=300, waiting=1) == 3


def test_no_more_gateways_than_our_income_keeps_busy():
    assert wanted_gates(240, 38, bases=2) == 4
    assert wanted_gates(280, 42, bases=2, extra=2, threat=True) == 5      # an early attack is read: this used to be seven at 4:40
    assert wanted_gates(360, 54) == 4                                     # three nexuses still make probes
    assert wanted_gates(390, 63) == 7                                     # the last probes are on their way
    assert wanted_gates(420, 66, robos=1) == 7
    assert wanted_gates(420, 60, minerals=config.GATES_SPARE) == 10       # all of them busy, and that much money left
    assert wanted_gates(420, 60, minerals=config.GATES_SPARE, waiting=2) == 5
    assert wanted_gates(config.GATES_BY_INCOME_UNTIL, 66) == 11           # for a new army after a big fight


def test_a_bank_buys_more_gateways_up_to_a_limit():
    assert macro(500).gateway_target() == 12
    assert macro(1500).gateway_target() == 14
    assert macro(20000).gateway_target() == config.BANK_GATEWAYS_MAX
    assert macro(5000, time=500).gateway_target() == 12  # early minerals go into units and bases


class Building:
    def __init__(self, tag, life, progress=0.5, build_seconds=71):
        self.tag, self.health, self.shield, self.build_progress = tag, life, 0.0, progress
        self.position = Point2((50, 50))
        self.type_id = SimpleNamespace(name="NEXUS")
        self.is_ready = False
        self._type_data = SimpleNamespace(cost=SimpleNamespace(time=build_seconds * 22.4))
        self.orders = []

    def __call__(self, ability):
        self.orders.append(ability)


def under_fire(building, lives, step=0.1, progress_step=0.0):
    """Runs cancel_dying() while the building's health follows `lives`. True once it was cancelled."""
    m = macro()

    class Structures(list):
        @property
        def not_ready(self):
            return self

        def find_by_tag(self, tag):
            return next((b for b in self if b.tag == tag), None)

    m.bot.structures = Structures([building])
    for life in lives:
        building.health = life
        building.build_progress += progress_step
        m.cancel_dying()
        if building.orders:
            return m, True
        m.bot.time += step
    return m, False


def test_a_building_about_to_die_is_cancelled_just_before():
    building = Building(1, 1000)
    m, cancelled = under_fire(building, range(1000, 0, -20))  # 200 a second
    assert cancelled and m.cancelled == 1
    assert 0 < building.health <= 200


def test_one_volley_is_not_the_end():
    # 10 stalkers: 180 every 1.3 s. At 700 left the building has 5 more seconds.
    lives = [1060] * 13 + [880] * 13 + [700] * 13
    assert not under_fire(Building(1, 1060), lives)[1]


def test_a_building_that_grows_or_takes_a_scratch_is_kept():
    assert not under_fire(Building(1, 200), range(200, 1200, 5))[1]
    assert not under_fire(Building(1, 1000), [1000, 990, 990, 990, 985, 985, 985, 985])[1]


def test_a_building_that_finishes_first_is_kept():
    # 1 s of life left, but done in half a second
    assert not under_fire(Building(1, 300, progress=0.995), [300, 270, 240, 210], progress_step=0.0014)[1]


def test_nothing_new_where_a_building_was_just_shot_down():
    m, _ = under_fire(Building(1, 500), [500, 400])
    m.bot.army = SimpleNamespace(enemy_fighters=lambda: SimpleNamespace(
        closer_than=lambda d, p: SimpleNamespace(filter=lambda f: [])), value=lambda units: 0.0)
    m.bot.structures.clear()
    m.cancel_dying()
    assert m.hot(Point2((55, 50)))
    assert not m.hot(Point2((80, 50)))
    m.bot.time += config.HOT_SPOT_SECONDS + 1
    m.cancel_dying()
    assert not m.hot(Point2((55, 50)))


def pylon_wanted(cap, used, pending=0, nexus_progress=(), minerals=200, time=540, gates=8, saving=None):
    m = macro(minerals, time=time)
    m.saving_for = saving
    built = []

    async def build_pylon():
        built.append(1)
        return True

    async def none_needed():
        return False

    m.build_pylon = build_pylon
    m.pylon_for_the_dark = m.pylon_for_new_base = none_needed
    m.supply_at_risk = lambda: 0
    halls = [SimpleNamespace(build_progress=p) for p in nexus_progress]
    m.bot.townhalls = SimpleNamespace(
        ready=SimpleNamespace(amount=3),
        not_ready=SimpleNamespace(filter=lambda f: SimpleNamespace(amount=sum(map(f, halls)))))
    m.supply_made = lambda: cap
    m.bot.supply_cap, m.bot.supply_used, m.bot.supply_left = min(cap, 200), used, min(cap, 200) - used    # the game stops at 200
    m.bot.already_pending = lambda t: pending
    m.bot.structures = lambda t: SimpleNamespace(ready=SimpleNamespace(amount=gates), __bool__=lambda s: True)
    asyncio.run(m.pylons())
    return bool(built)


def test_pylons_stop_at_200_supply():
    assert pylon_wanted(181, 175)
    assert pylon_wanted(181, 175, nexus_progress=[0.3])        # that nexus is a minute away
    assert not pylon_wanted(189, 180, nexus_progress=[0.8])    # 189 + 15
    assert not pylon_wanted(189, 180, pending=2)               # 189 + 16
    assert not pylon_wanted(204, 200)
    assert pylon_wanted(204, 200, minerals=3000)               # spares, once money is no object
    assert not pylon_wanted(235, 200, minerals=3000)


def test_all_missing_supply_comes_back_at_once():
    """Twelve pylons dead at 8:00: with three on their way at a time nothing could be made for 75 s, at up to 955 minerals."""
    assert pylon_wanted(100, 150, pending=5)
    assert not pylon_wanted(100, 150, pending=8)               # 2 as always and 6 for the 50 supply
    assert not pylon_wanted(100, 99, pending=2)                # nothing died


def test_our_own_count_of_supply_goes_past_200():
    """The game's stops there. With 1,500 minerals banked we never had enough: 123 pylons in one test game, 52 on the ladder."""
    m = macro()
    m.bot.townhalls = SimpleNamespace(ready=SimpleNamespace(amount=3))
    m.bot.structures = lambda t: SimpleNamespace(ready=SimpleNamespace(amount=24 if t is U.PYLON else 0))
    assert m.supply_made() == 3 * 15 + 24 * 8


def test_one_more_pylon_while_money_lies_there():
    """Against a zergling flood on the ladder: 54 of 54 supply at 3:48, one pylon on its way and 300 minerals banked."""
    assert pylon_wanted(54, 54, pending=1, minerals=300, time=228, gates=3)
    assert not pylon_wanted(54, 54, pending=1, minerals=200, time=228, gates=3)
    assert not pylon_wanted(54, 54, pending=2, minerals=300, time=228, gates=3)
    assert not pylon_wanted(54, 54, pending=1, minerals=300, time=228, gates=3, saving=U.NEXUS)
    assert not pylon_wanted(23, 17, minerals=300, time=60, gates=0)      # that is for the first nexus


# --------------------------------------------------------------- who gets the money first --
def spender(minerals, saving=None, reserve=0, beaten=False, outmatched_at=-999.0, probes=60):
    m = macro(minerals, time=430, workers=probes)
    m.saving_for, m.gas_for_blink = saving, False
    m.losing_for, m._losing_since, m._losing_last = 0.0, -999.0, -999.0
    costs = {U.PROBE: 50, U.PHOENIX: 150, U.NEXUS: 400}
    m.bot.can_afford = lambda t: m.bot.minerals >= costs[t]
    m.bot.can_spend = lambda t: m.bot.minerals - costs[t] >= reserve
    m.bot.army = SimpleNamespace(beaten=beaten, outmatched_at=outmatched_at, rush=NO_RUSH, waiting_production=0, gas_units_only=lambda: False, shipwatch=NO_SHIPS)
    m.bot.townhalls = SimpleNamespace(ready=[1])
    return m


def test_everything_waits_for_the_next_nexus():
    assert spender(200).may_buy(U.PHOENIX)
    assert not spender(200, saving=U.NEXUS, reserve=400).may_buy(U.PHOENIX)
    assert spender(560, saving=U.NEXUS, reserve=400).may_buy(U.PHOENIX)
    assert spender(200, saving=U.FORGE, reserve=150).may_buy(U.PHOENIX)  # that one is none of its business


@pytest.mark.parametrize("have, up, ok", [(0, U.PHOENIX, False), (1, U.PHOENIX, True), (0, Up.BLINKTECH, True)])
def test_upgrades_wait_for_the_first_immortal(have, up, ok):
    """Against Minomega its gas went into the first weapon upgrade, and it came 15 s later (ladder, 5231266). Blink doesn't wait."""
    m = spender(300, saving=U.IMMORTAL, reserve=275)
    m.bot.can_afford = lambda t: True
    m.bot.can_spend = lambda t: False
    m.immortals = lambda: have
    assert m.may_buy(up) == ok


def test_units_first_while_we_are_being_beaten():
    assert not spender(200).units_first()
    assert spender(200, beaten=True).units_first()
    assert spender(200, outmatched_at=425).units_first()
    assert not spender(200, outmatched_at=400).units_first()
    assert not spender(config.UNITS_FIRST_BANK + 1, beaten=True).units_first()  # every gateway is busy anyway


def test_the_second_base_comes_first_once_the_rush_is_beaten():
    def units_first(ahead, most_bases):
        m = spender(200, beaten=True)
        m.most_bases = most_bases
        m.bot.army.rush = SimpleNamespace(**{**vars(NO_RUSH), "ahead": ahead})
        return m.units_first()
    assert not units_first(ahead=True, most_bases=1)       # we lost units, but what is left of them is no match for us
    assert units_first(ahead=False, most_bases=1)
    assert units_first(ahead=True, most_bases=2)           # a base that was shot down is not bought again in the middle of a war


def test_units_first_ends_when_the_war_goes_on():
    m = spender(200, beaten=True)

    def go_on(seconds, beaten):
        m.bot.army.beaten = beaten
        for _ in range(seconds):
            m.bot.time += 1
            m._time_the_losing()
        return m.units_first()
    assert go_on(80, True)
    assert not go_on(5, False)
    assert not go_on(15, True)          # a break of 5 s is no new war: 100 s by now, the economy goes on too
    assert not go_on(200, True)
    go_on(int(config.LOSING_PAUSE) + 1, False)
    assert go_on(1, True)               # the next one counts from the start


def test_no_nexus_from_the_money_for_the_next_units():
    def wanted(minerals, beaten):
        m = spender(minerals, beaten=beaten)
        m.count = lambda t: 3
        m.rebuilding = m.losing_early = lambda: False
        m.bot.army.giving_ground, m.bot.army.army_supply = False, lambda: 50
        m.bot.already_pending = m.bot.worker_en_route_to_build = lambda t: 0
        m.bot.townhalls = SimpleNamespace(amount=3)
        m.bot.economy = SimpleNamespace(workers_total=lambda: 60)
        m.bot.army.units, m.bot.army.value, m.bot.scouting.army_estimate = lambda: [], lambda units: 4000, lambda: 500
        return m.want_nexus()
    assert wanted(450, beaten=False)
    assert not wanted(config.UNITS_FIRST_BANK + 50, beaten=True)   # it was ordered and taken back twice a second
    assert wanted(config.NEXUS_WHILE_LOSING, beaten=True)


def test_a_probe_we_call_back_is_no_failed_try():
    m = macro()
    m._base_tries, m._base_paused = {}, {}
    spot = Point2((80.5, 20.5))
    for _ in range(3 * config.BASE_SPOT_TRIES):
        m._note_base_try(spot)
        m._forget_base_try(Point2((80.5, 20.5)))
    assert not m._base_paused


def test_the_next_probe_never_waits_when_few_are_left():
    assert not spender(100, probes=30).last_probes()
    assert spender(100, probes=config.LAST_PROBES - 1).last_probes()


class Finished(list):
    """Finished buildings with nothing to do."""
    ready = idle = property(lambda self: self)
    amount = property(len)


def gates(minerals, ready_at, field=(), holding=False):
    """Army.produce() with one warpgate for each entry of ready_at, when nothing more than `minerals` is there. field: free places
    under a warp prism at the front."""
    a = Army.__new__(Army)
    a._gate_ready_at = dict(enumerate(ready_at))
    a.desired_type, a.flak, a.shipwatch = lambda: U.STALKER, NO_FLYERS, NO_SHIPS
    a._leaves_room = lambda t: True
    a._warp_pylon = lambda: SimpleNamespace(position=SimpleNamespace(random_on_distance=lambda d: Point2((5, 5))))
    warped = []
    warpgates = [SimpleNamespace(tag=i, warp_in=lambda t, p, i=i: warped.append((i, p) if field else i)) for i in range(len(ready_at))]

    class Nothing(list):
        idle = property(lambda self: self)
        amount = 0

    async def abilities(units):  # like the game: only what is paid for and not cooling down
        return [[WARP_ABILITY[U.STALKER]] if minerals >= 125 and 100 >= ready_at[u.tag] else [] for u in units]

    async def placement(*args, **kwargs):
        return Point2((5, 5))

    async def landing_spots():
        return list(field)

    a.bot = SimpleNamespace(
        prism=SimpleNamespace(front=SimpleNamespace(landing_spots=landing_spots, holding=lambda: holding)), time=100.0, minerals=minerals, supply_left=20, get_available_abilities=abilities, find_placement=placement,
        can_spend=lambda t: minerals >= 125, macro=SimpleNamespace(is_reserved=lambda p: False), four_gate=NO_FOUR_GATE,
        structures=lambda t: SimpleNamespace(ready=warpgates if t == U.WARPGATE else Nothing()))
    asyncio.run(a.produce())
    return a, warped


def test_a_gate_without_money_is_idle_and_one_cooling_down_is_not():
    army, warped = gates(60, ready_at=[90, 95, 110])
    assert army.waiting_production == 2 and army.production_starved() and not warped
    army, warped = gates(200, ready_at=[90, 110])
    assert warped == [0] and army.waiting_production == 0
    assert army._gate_ready_at[0] == 100 + WARP_COOLDOWN[U.STALKER]


def test_new_units_arrive_at_the_front_and_the_gates_wait_for_that():
    places = [Point2((80, 50)), Point2((81, 50))]
    _, warped = gates(500, ready_at=[90, 90, 90], field=places)
    assert warped == [(0, places[0]), (1, places[1]), (2, Point2((5, 5)))]         # no room for the third one there: at home
    assert gates(500, ready_at=[90, 90, 90], field=places, holding=True)[1] == [(0, places[0]), (1, places[1])]
    assert gates(500, ready_at=[90], holding=True)[1] == []


def test_a_gateway_without_power_gets_no_order():
    """The game refuses it, but its price was missing from the money of that step."""
    a = Army.__new__(Army)
    a.desired_type, a._leaves_room, a.flak, a.shipwatch = lambda: U.STALKER, lambda t: True, NO_FLYERS, NO_SHIPS
    trained = []
    dark, lit = (SimpleNamespace(is_powered=p, train=lambda t, p=p: trained.append(p)) for p in (False, True))
    a.bot = SimpleNamespace(supply_left=20, can_spend=lambda t: True, four_gate=NO_FOUR_GATE,
                            structures=lambda t: Finished([dark, lit] if t == U.GATEWAY else []))
    asyncio.run(a.produce())
    assert trained == [True]


# ------------------------------------------------------------------- the robotics facility's turn --
def nearly_full(supply, minerals, vespene=400, idle=1, wanted=U.IMMORTAL, powered=True):
    m = macro(minerals)
    m.saving_for = None
    m.robo_unit_wanted = lambda: wanted
    m.bot.supply_used, m.bot.vespene = supply, vespene
    m.bot.structures = lambda t: Finished([SimpleNamespace(is_powered=powered)] * idle)
    m.bot.calculate_supply_cost = lambda t: {U.IMMORTAL: 4, U.COLOSSUS: 6}[t]
    m.bot.calculate_cost = lambda t: SimpleNamespace(minerals=275, vespene=100)
    return m


def test_an_idle_robotics_facility_gets_its_supply():
    assert nearly_full(196, 1000).robo_supply() == 4
    assert nearly_full(196, 1000, idle=2, wanted=U.COLOSSUS).robo_supply() == 12
    assert nearly_full(196, 1000, idle=0).robo_supply() == 0
    assert nearly_full(196, 1000, wanted=None).robo_supply() == 0
    assert nearly_full(196, 1000, powered=False).robo_supply() == 0     # it can't start anything


def against_terran(supply, robos=1, colossi=0, immortals=2, phoenixes=2, first=False):
    m = nearly_full(supply, 1000, idle=robos, wanted=U.COLOSSUS)
    m.bot.pvt = TerranPlan(robos=2, bay=True, colossi=6, immortals=5)
    m.bot.midgame = SimpleNamespace(hunters=3)
    m.colossi, m.immortals, m.phoenixes = (lambda: colossi), (lambda: immortals), (lambda: phoenixes)
    m.losing, m.rebuilding = (lambda: first), (lambda: False)
    m.count = lambda t: 1
    return m


def test_against_terran_the_gateways_leave_room_for_the_plan():
    assert against_terran(170).robo_supply() == 24                      # two colossi each, also for the facility still to come
    assert against_terran(170, colossi=5, immortals=4).robo_supply() == 12       # no more than are missing
    assert against_terran(170, colossi=6, immortals=5).robo_supply() == 0
    assert against_terran(170, first=True).robo_supply() == 6           # just beaten: stalkers now
    assert against_terran(170).phoenix_supply() == 6
    assert against_terran(170, first=True).phoenix_supply() == 0
    assert nearly_full(170, 1000).phoenix_supply() == 0                 # nothing planned


def test_against_protoss_they_leave_room_for_the_phoenix_guards():
    m = against_terran(170, phoenixes=1)
    m.bot.pvt, m.bot.midgame, m.room_for_plan = None, SimpleNamespace(hunters=0), lambda: True
    assert m.phoenix_supply() == 2
    m.room_for_plan = lambda: False
    assert m.phoenix_supply() == 0


def test_phoenixes_leave_the_last_supply_to_the_colossi():
    assert not against_terran(180)._robo_needs_the_last_supply()
    assert against_terran(193)._robo_needs_the_last_supply()
    assert not against_terran(193, phoenixes=1)._robo_needs_the_last_supply()           # the two guards come first
    assert not against_terran(193, robos=0)._robo_needs_the_last_supply()
    assert not nearly_full(193, 1000)._robo_needs_the_last_supply()


def test_no_money_is_kept_for_a_robotics_facility_that_does_not_stand():
    m = against_terran(170, robos=0)
    m.bot.minerals = 150
    assert m.robo_supply() and not m.robo_waits()


def test_an_idle_robotics_facility_gets_the_money_once_we_are_nearly_full():
    assert nearly_full(170, 150).robo_waits()
    assert not nearly_full(170, 300).robo_waits()          # it can pay already
    assert not nearly_full(120, 150).robo_waits()          # stalkers first while the army is small
    m = nearly_full(170, 150)
    m.saving_for = U.CYBERNETICSCORE
    assert not m.robo_waits()


# ------------------------------------------------------------------------------ small build order rules --
def test_second_gas_waits_for_the_core():
    m = macro(200, time=85)
    m.bot.scouting.read.response.rushed = False
    m.bot.supply_used, m.bot.townhalls = 21, SimpleNamespace(amount=2)
    m.count = lambda t: 0
    assert m.gas_target() == 1
    m.count = lambda t: 1
    assert m.gas_target() == 2


def test_weapons_and_armor_before_shields():
    order = [u.name for u in FORGE_UPGRADES]
    assert order.index("PROTOSSGROUNDARMORSLEVEL3") < order.index("PROTOSSSHIELDSLEVEL1")


def ordered(time, room_for, have, shields=1.0, minerals=2000, blink_gas=None):
    """What build_structures() sends a probe for, when only `room_for` can be placed. `have`: building -> how many.
    `blink_gas`: Blink isn't paid for yet, and we have this much gas."""
    return build(time, room_for, have, shields, minerals, blink_gas)[1]


def build(time, room_for, have, shields=1.0, minerals=2000, blink_gas=None, army=100, change=None):
    m = macro(minerals, time=time)
    m.saving_for = None
    m.count = lambda t: have.get(t, 0)
    m.units_first = m.losing_early = m.want_nexus = m.robo_waits = m._core_due = lambda: False
    m.blink_wanted = lambda: blink_gas is not None
    m.gateway_target = lambda: 12
    m.upgrade_state = lambda up: shields if "SHIELDS" in up.name else 1.0
    m.stargate_time = lambda: 9999
    built = []

    async def nothing():
        return False

    async def near_pylon(t):
        if t in room_for:
            built.append(t)
        return t in room_for

    m.pylons = m.wall_pylon = nothing
    m.assimilators = nothing if blink_gas is None else lambda: near_pylon(U.ASSIMILATOR)
    m.build_near_pylon = near_pylon
    m.wants_colossus = lambda: False
    m.bot.supply_used, m.bot.supply_left, m.bot.townhalls = 150, 30, SimpleNamespace(amount=4)
    m.bot.can_afford = lambda t: t is not Up.BLINKTECH or blink_gas >= 150
    m.bot.calculate_cost = lambda t: SimpleNamespace(vespene=0 if t in (U.GATEWAY, U.FORGE) else 100)
    m.bot.army = SimpleNamespace(production_starved=lambda: False, rush=NO_RUSH, army_supply=lambda: army, shipwatch=NO_SHIPS)
    m.bot.midgame = SimpleNamespace(templar=False)
    m.bot.units = lambda t: []
    r = m.bot.scouting.read.response
    r.rushed, r.need_detection = False, False
    m.bot.structures = lambda t: SimpleNamespace(ready=[1])
    if change is not None:
        change(m)
    asyncio.run(m.build_structures())
    return m, built


@pytest.mark.parametrize("change, first", [({}, True), ({"dry": False}, False), ({"time": 400}, False), ({"beaten": True}, False),
                                           ({"no_spot": 895}, False), ({"wanted": False}, False)])
def test_a_new_base_comes_before_the_next_colossus_when_the_old_ones_run_dry(change, first):
    now = dict(dry=True, time=900, beaten=False, no_spot=-99.0, wanted=True) | change
    m = macro(300, time=now["time"])
    m.bot.economy.running_dry = lambda: now["dry"]
    m.units_first, m.want_nexus, m._no_base_spot_at = lambda: now["beaten"], lambda: now["wanted"], now["no_spot"]
    assert m.base_before_robo() == first


@pytest.mark.parametrize("first, saved", [(True, U.NEXUS), (False, U.COLOSSUS)])
def test_the_robotics_facility_waits_for_that_base(first, saved):
    async def somewhere():
        return Point2((50, 50)), True

    def change(m):
        m.want_nexus, m.base_before_robo, m.robo_due = lambda: True, lambda: first, lambda: U.COLOSSUS
        m.next_base_spot, m._walk_ahead, m.bot.can_afford = somewhere, lambda spot: None, lambda what: False

    have = {U.GATEWAY: 9, U.CYBERNETICSCORE: 1, U.TWILIGHTCOUNCIL: 1, U.FORGE: 1, U.ROBOTICSFACILITY: 2, U.ROBOTICSBAY: 1}
    assert build(900, set(), have, change=change)[0].saving_for is saved


def test_a_gateway_without_room_does_not_stop_the_rest():
    have = {U.GATEWAY: 9, U.CYBERNETICSCORE: 1, U.TWILIGHTCOUNCIL: 1, U.FORGE: 1, U.ROBOTICSFACILITY: 1}
    assert ordered(700, {U.GATEWAY, U.FORGE}, have) == [U.GATEWAY]
    assert ordered(700, {U.FORGE, U.ROBOTICSFACILITY}, have) == [U.ROBOTICSFACILITY]
    assert ordered(300, {U.FORGE}, {**have, U.GATEWAY: 2}) == []      # in the opening the order stays strict


def test_only_the_gas_waits_for_blink():
    have = {U.GATEWAY: 6, U.CYBERNETICSCORE: 1, U.TWILIGHTCOUNCIL: 1, U.FORGE: 1}
    m, built = build(440, {U.ASSIMILATOR, U.GATEWAY}, have, minerals=650, blink_gas=75)
    assert built == [U.ASSIMILATOR] and m.gas_for_blink                 # two geysers: the reason the gas was missing
    assert ordered(440, {U.GATEWAY, U.ROBOTICSFACILITY}, have, minerals=650, blink_gas=75) == [U.GATEWAY]
    assert ordered(440, {U.ROBOTICSFACILITY}, have, minerals=650, blink_gas=75) == []    # that one costs gas
    m, built = build(440, {U.ASSIMILATOR, U.GATEWAY}, have, minerals=200, blink_gas=75)
    assert built == [] and m.saving_for is Up.BLINKTECH and not m.gas_for_blink          # minerals are short as well


def test_nothing_else_takes_the_gas_for_blink():
    m = spender(500)
    m.gas_for_blink = True
    m.bot.can_spend = lambda t: False
    m.bot.can_afford = lambda t: True
    assert m.may_buy(Up.BLINKTECH)
    assert not m.may_buy(U.PHOENIX)
    m.gas_for_blink = False
    assert m.may_buy(U.PHOENIX)


def next_unit(minerals, vespene, sentries=3, gas_for_blink=False, zealot_cap=None, flyers=False, holding=False, tempest_due=False):
    """Army.desired_type() with 12 stalkers and few zealots, three sentries wanted by now."""
    from sc2.units import Units

    a = Army.__new__(Army)
    kinds = [U.STALKER] * 12 + [U.SENTRY] * sentries + [U.ZEALOT]
    a.units = lambda: Units([SimpleNamespace(type_id=t) for t in kinds], None)
    a.army_supply, a.sentries_scheduled, a.rush, a.flak, a._ordered_now = lambda: 32, lambda: 3, NO_RUSH, NO_FLYERS, {}
    a.shipwatch = NO_SHIPS
    if flyers:
        a.flak = SimpleNamespace(wanted=lambda: True)
    a.early_zealot_cap, a.wants_templar = lambda: zealot_cap, lambda: False
    held = 150 if gas_for_blink else 175 if tempest_due else 0
    a.bot = SimpleNamespace(
        time=430, minerals=minerals, vespene=vespene, reserve_minerals=held, reserve_vespene=held, midgame_tech=False,
        pvp=None, pvt=None, pvz=None, gate=NO_GATE, four_gate=NO_FOUR_GATE,
        scouting=SimpleNamespace(read=SimpleNamespace(response=SimpleNamespace(mix={"stalker": 0.8, "zealot": 0.1, "sentry": 0.1}))),
        structures=lambda t: SimpleNamespace(ready=[1]), already_pending=lambda t: 0,
        can_spend=lambda t: vespene - held >= (100 if t == U.SENTRY else 50) and minerals - held >= (50 if t == U.SENTRY else 125),
        macro=SimpleNamespace(under_threat=lambda: False, losing_early=lambda: False, holding=lambda: holding, gas_for_blink=gas_for_blink,
                              two_gates=NO_TWO_GATES, leaves_a_tempest=lambda t: not tempest_due or vespene - 50 >= 175))
    return a.desired_type()


def test_stalkers_when_flyers_hit_our_bases_and_nobody_there_can_shoot_up():
    # Two Banshees killed 67 probes while the gateways made 23 zealots: the gas was kept for something else.
    assert next_unit(500, 60, gas_for_blink=True) == U.ZEALOT
    assert next_unit(500, 60, gas_for_blink=True, flyers=True) == U.STALKER
    assert next_unit(500, 40, gas_for_blink=True, flyers=True) == U.ZEALOT      # no gas, no stalker


def test_zealots_from_the_minerals_that_the_tempests_leave():
    # In a replayed match the stalkers took the gas of the first Tempest, and 2,000 minerals lay unused.
    assert next_unit(900, 120, flyers=True, tempest_due=True) == U.ZEALOT
    assert next_unit(900, 240, flyers=True, tempest_due=True) == U.STALKER


COST_OF = {U.STALKER: (125, 50), U.TEMPEST: (250, 175), U.ZEALOT: (100, 0), U.FLEETBEACON: (300, 200)}


def against_a_fleet(minerals=300, vespene=200, wanted=5, have=0, beacon=True, idle=1, supply_left=20):
    """A stargate or two and a Fleet Beacon, and so many Tempests wanted."""
    m = macro(minerals)
    orders = []

    class Gate(SimpleNamespace):
        def train(self, unit):
            orders.append(unit)

    gates = [Gate(tag=i, is_idle=True, is_ready=True, orders=[]) for i in range(idle)]
    ready = {U.STARGATE: gates, U.FLEETBEACON: [1] if beacon else []}
    m.bot.state.game_loop = 0
    m.bot.army.shipwatch = SimpleNamespace(**{**vars(NO_SHIPS), "tempests": lambda: wanted})
    m.bot.structures = lambda t: Buildings(ready[t])
    m.bot.units = lambda t: SimpleNamespace(amount=have if t is U.TEMPEST else 0, filter=lambda f: SimpleNamespace(amount=0))
    m.bot.already_pending = lambda t: 0
    m.bot.vespene, m.bot.supply_left = vespene, supply_left
    m.bot.calculate_cost = lambda t: SimpleNamespace(minerals=COST_OF[t][0], vespene=COST_OF[t][1])
    m.bot.can_afford = lambda t: minerals >= COST_OF[t][0] and vespene >= COST_OF[t][1]
    m.phoenixes_wanted, m.rebuilding, m.units_first, m.saving_for = lambda: 0, lambda: False, lambda: False, None
    return m, orders


class Buildings(list):
    @property
    def ready(self):
        return self

    @property
    def amount(self):
        return len(self)


def test_the_stargates_make_tempests_against_a_fleet(monkeypatch):
    monkeypatch.setattr(macro_module, "can_start", lambda buildings: list(buildings))
    m, orders = against_a_fleet()
    m.train_stargate()
    assert orders == [U.TEMPEST]
    for less in ({"have": 5}, {"beacon": False}, {"vespene": 150}, {"supply_left": 4}):
        m, orders = against_a_fleet(**less)
        m.train_stargate()
        assert orders == []


def test_the_gas_of_the_next_tempest_is_kept(monkeypatch):
    monkeypatch.setattr(macro_module, "can_start", lambda buildings: list(buildings))
    m, _ = against_a_fleet(minerals=500, vespene=200)
    assert m.tempest_due() and not m.leaves_a_tempest(U.STALKER) and m.leaves_a_tempest(U.ZEALOT)
    assert against_a_fleet(minerals=500, vespene=225)[0].leaves_a_tempest(U.STALKER)
    assert not against_a_fleet(minerals=300, vespene=900)[0].leaves_a_tempest(U.ZEALOT)
    for idle in ({"have": 5}, {"beacon": False}, {"idle": 0}):
        m, _ = against_a_fleet(minerals=130, vespene=50, **idle)
        assert not m.tempest_due() and m.leaves_a_tempest(U.STALKER)
    # The Fleet Beacon before it as well: it began 45 seconds after the stargate stood, because the stalkers took its gas.
    m, _ = against_a_fleet(minerals=400, vespene=240, beacon=False)
    assert m.leaves_a_tempest(U.STALKER)
    m.saving_for = U.FLEETBEACON
    assert not m.leaves_a_tempest(U.STALKER) and m.leaves_a_tempest(U.ZEALOT)


def test_room_for_tempests_near_full_supply():
    assert against_a_fleet(idle=3)[0].tempest_supply() == 25                # all five
    assert against_a_fleet(idle=2)[0].tempest_supply() == 20                # two rounds
    assert against_a_fleet(idle=3, have=4)[0].tempest_supply() == 5
    assert against_a_fleet(idle=3, beacon=False)[0].tempest_supply() == 0


def test_zealots_from_minerals_that_would_wait_for_gas():
    assert next_unit(700, 120) == U.STALKER
    assert next_unit(700, 120, gas_for_blink=True) == U.ZEALOT       # six warpgates used to stand idle here
    assert next_unit(380, 120, gas_for_blink=True) == U.STALKER      # not much banked: the stalkers can wait
    assert next_unit(350, 70, sentries=2) == U.ZEALOT                # a sentry costs 100 gas
    assert next_unit(350, 120, sentries=2) == U.SENTRY


def test_no_gateway_waits_for_gas_on_a_bank_not_even_early_on():
    assert next_unit(445, 76, sentries=2, zealot_cap=0) == U.ZEALOT  # five warpgates stood idle here from 5:12 to 5:58
    assert next_unit(200, 76, sentries=2, zealot_cap=0) == U.SENTRY  # nothing to spare: few zealots early on
    assert next_unit(445, 120, sentries=2, zealot_cap=0) == U.SENTRY
    # An attack from two bases is coming: 100 beside what we save for is enough.
    assert next_unit(260, 120, gas_for_blink=True) == U.STALKER and next_unit(260, 120, gas_for_blink=True, holding=True) == U.ZEALOT
    # But 25 more minerals are there a second and a half later: with 364 gas in the bank we had 12 zealots and 5 stalkers.
    assert next_unit(110, 364, holding=True) == U.STALKER and next_unit(110, 30, holding=True) == U.ZEALOT


def probes_ordered(minerals, soon=0, waiting=0, supply_left=10, probes=42, given_up=()):
    """How many probes two idle nexuses start with an early attack on its way. given_up: nexuses that the army doesn't hold right now."""
    m, trained = macro(minerals, time=260), []
    m.under_threat, m.saving_for = lambda: True, None
    m.bot.army = SimpleNamespace(waiting_production=waiting, gates_ready_within=lambda s: soon, army_supply=lambda: 18,
                                 rush=NO_RUSH)
    m.bot.supply_left, m.bot.can_afford = supply_left, lambda t: True
    m.bot.already_pending, m.bot.prism_cargo_workers = lambda t: 0, lambda: []
    m.bot.economy = SimpleNamespace(workers_total=lambda: probes, ideal_worker_count=lambda: 60, closed=set(), unsafe_bases=set(given_up))
    m.bot.townhalls = SimpleNamespace(amount=2, ready=SimpleNamespace(
        amount=2, idle=[SimpleNamespace(tag=i, train=trained.append) for i in range(2)]))
    m.train_probes()
    return len(trained)


def test_probes_from_what_the_gateways_cannot_use():
    assert probes_ordered(225) == 2                 # every gateway busy: this used to lie there for 45 seconds
    assert probes_ordered(225, waiting=1) == 0
    assert probes_ordered(225, soon=2) == 0         # two stalkers are due
    assert probes_ordered(325, soon=2) == 2
    assert probes_ordered(325, soon=2, supply_left=4) == 0
    assert probes_ordered(60, probes=34) == 2       # up to 38 they come anyway
    assert probes_ordered(225, given_up=[1]) == 1   # on Torches ten were born one by one in front of eight enemies
    assert probes_ordered(225, given_up=[0, 1]) == 2


def test_probes_for_the_next_base_from_money_that_lies_there():
    """Against a zergling flood on the ladder: 40 probes were all we wanted on two bases, and both nexuses stood idle for 40
    seconds on 230 to 530 minerals."""
    def ordered(minerals, probes, time=250, threat=False, wanted=40, bases=2):
        m, trained = macro(minerals, time=time), []
        m.under_threat, m.gates_fed, m.saving_for = lambda: threat, lambda: False, None
        m.bot.army = SimpleNamespace(waiting_production=0, gates_ready_within=lambda s: 0, army_supply=lambda: 18, rush=NO_RUSH)
        m.bot.can_afford = lambda t: True
        m.bot.already_pending, m.bot.prism_cargo_workers = lambda t: 0, lambda: []
        m.bot.economy = SimpleNamespace(workers_total=lambda: probes, ideal_worker_count=lambda: wanted, closed=set(), unsafe_bases=set())
        m.rebuilding = lambda: False
        halls = [SimpleNamespace(tag=i, train=trained.append) for i in range(bases)]
        m.bot.townhalls = SimpleNamespace(ready=SimpleNamespace(idle=halls, amount=bases), amount=bases)
        m.train_probes()
        return len(trained)
    assert ordered(300, 40) == 2
    assert ordered(200, 40) == 0                    # nothing to spare
    assert ordered(300, 50) == 0                    # ten early ones are enough
    assert ordered(300, 40, threat=True) == 0       # the gateways need it
    assert ordered(300, 25, wanted=22, bases=1) == 0
    assert ordered(300, 60, time=420, wanted=60) == 0
    assert ordered(300, 70, wanted=70) == 0


def test_probes_stay_on_gas_until_the_attack_is_here():
    def wanted(pressed, air=False):
        m = macro(200, time=250)
        m.under_threat = lambda: True
        m.bot.vespene, m.bot.scouting.read.response.rushed = 200, False
        m.bot.gas_buildings = [SimpleNamespace(is_ready=True, vespene_contents=900)] * 3
        m.bot.army.rush = SimpleNamespace(imminent=False, pressed=pressed, air=air)
        m.bot.economy = SimpleNamespace(gas_workers_wanted=3, workers_total=lambda: 40)
        m.balance_gas()
        return m.bot.economy.gas_workers_wanted
    assert wanted(pressed=False) == 3
    assert wanted(pressed=True) == 1
    assert wanted(pressed=True, air=True) == 3      # only stalkers shoot at Void Rays, and they cost gas


def on_one_base(vespene, probes=22, core=1.0, bases=1):
    """An early pool is read, and the zealots are not enough yet."""
    m = macro(200, time=170, workers=probes)
    m.count = lambda t: 1
    m.bot.vespene, m.bot.supply_used, m.bot.scouting.read.response.rushed = vespene, 30, True
    m.bot.townhalls = SimpleNamespace(amount=bases)
    m.bot.structures = lambda t: [SimpleNamespace(build_progress=core)] if core is not None else []
    m.bot.gas_buildings = [SimpleNamespace(is_ready=True, vespene_contents=900)]
    m.bot.army.rush = SimpleNamespace(imminent=True, pressed=False, air=False)
    m.bot.economy.gas_workers_wanted = 1
    return m


def test_a_rush_on_one_base_gets_its_gas_once_the_core_is_nearly_there():
    def gas(vespene, **state):
        m = on_one_base(vespene, **state)
        m.balance_gas()
        return m.bot.economy.gas_workers_wanted, m.gas_target()
    assert gas(20) == (3, 2)                    # stalkers wait for it, and the minerals have more probes than they need
    assert gas(20, core=0.3) == (1, 1)          # only zealots so far
    assert gas(20, core=None) == (1, 1)
    assert gas(20, probes=16) == (1, 1)         # every probe counts on minerals
    assert gas(config.RUSH_GAS_BANK + 10) == (1, 2)


def test_the_economy_goes_on_once_a_rush_is_beaten():
    def threat(beaten):
        m = macro(200, time=260)
        m.rebuilding = m.units_first = lambda: False
        m.bot.scouting.read.has = lambda s: s is Signal.PROXY      # it stays read for minutes
        m.bot.army = SimpleNamespace(rush=SimpleNamespace(beaten=beaten, weaker=False), army_supply=lambda: 14, outmatched_at=-999.0)
        return Macro.under_threat(m)
    assert threat(beaten=False)
    assert not threat(beaten=True)


def test_a_geyser_for_the_units_when_gas_is_what_they_wait_for():
    def geysers(minerals, vespene):
        m, tried = macro(minerals, time=380), []

        async def nothing():
            return False

        async def assimilators():
            tried.append(1)
            return True

        m.saving_for, m.pylons, m.assimilators = None, nothing, assimilators
        m.units_first, m._core_due = lambda: True, lambda: False
        r = m.bot.scouting.read.response
        r.rushed, r.need_detection = False, False
        m.bot.vespene, m.bot.supply_used, m.bot.supply_left, m.bot.can_afford = vespene, 60, 20, lambda t: True
        m.bot.structures = lambda t: SimpleNamespace(ready=SimpleNamespace(amount=12))
        m.bot.workers = SimpleNamespace(amount=32, filter=lambda f: [])
        m.bot.army = SimpleNamespace(waiting_production=1, rush=NO_RUSH, shipwatch=NO_SHIPS)
        asyncio.run(m.build_structures())
        return len(tried)
    assert geysers(235, 4) == 1
    assert geysers(150, 4) == 0       # the minerals are units first
    assert geysers(235, 120) == 0     # there is gas


def test_a_third_forge_only_from_the_bank():
    have = {U.GATEWAY: 12, U.CYBERNETICSCORE: 1, U.TWILIGHTCOUNCIL: 1, U.FORGE: 2, U.ROBOTICSFACILITY: 2}
    assert ordered(700, set(U), have, shields=0.0) == [U.FORGE]
    assert ordered(700, set(U), have, shields=1.0) == []
    assert ordered(700, set(U), have, shields=0.0, minerals=600) == []


def test_a_dead_core_or_twilight_is_replaced():
    have = {U.GATEWAY: 12, U.TWILIGHTCOUNCIL: 1, U.FORGE: 2, U.ROBOTICSFACILITY: 2}
    assert ordered(700, set(U), have) == [U.CYBERNETICSCORE]
    have = {U.GATEWAY: 12, U.CYBERNETICSCORE: 1, U.FORGE: 2, U.ROBOTICSFACILITY: 2}
    assert ordered(700, set(U), have) == [U.TWILIGHTCOUNCIL]


def test_after_clearing_its_spot_the_nexus_comes_before_the_core():
    gate_only = {U.GATEWAY: 1}
    m, built = build(85, set(U), gate_only)
    assert built == [U.CYBERNETICSCORE]
    m.bot.unblock.just_cleared, m.want_nexus = True, lambda: True
    m.bot.townhalls = SimpleNamespace(amount=1)
    assert m._nexus_before_core()
    cannons = SimpleNamespace(rushed=True, only_a_pylon=False, goal=None)
    m.bot.army.rush = SimpleNamespace(**vars(NO_RUSH) | {"cannons": cannons})
    assert not m._nexus_before_core()                       # cannons are coming: the first units matter more
    cannons.only_a_pylon = True
    assert m._nexus_before_core()
    m.bot.townhalls = SimpleNamespace(amount=2)
    assert not m._nexus_before_core()


def test_saving_for_the_archives_does_not_stop_itself():
    m = macro(200)
    m._saved_for = U.TEMPLARARCHIVE
    m.bot.vespene, m.bot.reserve_minerals, m.bot.reserve_vespene = 350, 150, 200
    m.bot.army = SimpleNamespace(army_supply=lambda: 100)
    assert m.spare(0, 300, saved_for=U.TEMPLARARCHIVE)
    assert not m.spare(0, 300)


def test_a_robotics_bay_we_paid_for_is_used():
    m = macro()
    m.enemy_race = lambda: Race.Terran
    m.bot.midgame = SimpleNamespace(templar=True)
    m.bot.structures = lambda t: []
    assert not m.wants_colossus()
    m.bot.structures = lambda t: [1] if t is U.ROBOTICSBAY else []
    assert m.wants_colossus()


# --------------------------------------------------------------------------------- after losing many probes --
def on_gas(probes, minerals, vespene, wanted=3, geysers=6, time=400):
    """How many probes each geyser gets."""
    m = macro(minerals, time=time)
    m.under_threat = lambda: False
    m.bot.vespene = vespene
    m.bot.scouting.read.response.rushed = False
    m.bot.gas_buildings = [SimpleNamespace(is_ready=True, vespene_contents=900)] * geysers
    m.bot.economy = SimpleNamespace(gas_workers_wanted=wanted, workers_total=lambda: probes)
    m.balance_gas()
    return m.bot.economy.gas_workers_wanted


def test_few_probes_mine_minerals_first():
    assert on_gas(30, 75, 390) == 0       # yenniku at 6:32, a loss: 13 of 30 probes sat on gas
    assert on_gas(30, 75, 150) == 1
    assert on_gas(30, 75, 50) == 2
    assert on_gas(30, 300, 390) == 3      # minerals are not what is missing
    assert on_gas(30, 300, 390, wanted=0) == 0  # but not back and forth either


def test_a_healthy_base_mines_gas_as_before():
    assert on_gas(57, 75, 390) == 3
    assert on_gas(57, 75, 500) == 2
    assert on_gas(57, 75, 390, wanted=0) == 1  # enough probes again: first one, then the rest
    assert on_gas(57, 75, 150, wanted=1) == 3
    assert on_gas(30, 75, 390, time=200, geysers=6) == 3


def test_missing_probes_keep_their_place_in_the_supply():
    def room(have, minerals=300, beaten=False):
        m = macro(minerals)
        m.units_first = lambda: beaten
        m.bot.economy = SimpleNamespace(ideal_worker_count=lambda: 70, workers_total=lambda: have)
        m.bot.townhalls = SimpleNamespace(ready=SimpleNamespace(amount=4))
        return m.probe_supply()
    assert room(49) == 4
    assert room(67) == 0                  # the usual coming and going
    assert room(49, beaten=True) == 0     # units first
    assert room(49, minerals=5000) == 0   # no need for more income


def test_a_rush_that_is_stronger_puts_units_first_too():
    m = spender(200)
    assert not m.units_first()
    m.bot.army.rush = SimpleNamespace(imminent=False, weaker=True)
    assert m.units_first()


def test_no_pylon_at_a_new_base_while_a_rush_is_there():
    class Base:
        tag, position, build_progress = 1, Point2((40, 40)), 1.0

        def distance_to(self, other):
            return self.position.distance_to(other)

    def asked(**rush):
        m = spender(200)
        m.bot.army.rush = SimpleNamespace(**{"imminent": False, "weaker": False, "contested": lambda spot, r: False, **rush})
        m.bot.can_afford = lambda t: True
        m.bot.townhalls, m.bot.start_location = [Base()], Point2((100, 100))
        m.bot.economy = SimpleNamespace(unsafe_bases=set())
        m.bot.structures = lambda t: SimpleNamespace(closer_than=lambda r, n: [])
        m._base_pylon_at, m.hot, placed = {}, lambda where: False, []

        async def place(nexus):
            placed.append(nexus.tag)
            return True
        m._pylon_at_base = place
        asyncio.run(m.pylon_for_new_base())
        return bool(placed)

    assert asked()
    assert not asked(imminent=True)
    assert not asked(contested=lambda spot, r: True)


def next_base(time, army, signals=(), bases=2, probes=60, minerals=450, theirs=0, near_full=False):
    """Does the bot want one more nexus? army: our army supply, theirs: what we think their army is worth."""
    m = spender(minerals)
    m.bot.army.units, m.bot.army.value = lambda: [], lambda units: 80 * army
    m.bot.army.gas_units_only = lambda: near_full
    m.bot.scouting.army_estimate = lambda: theirs
    m.bot.time = time
    m.count = lambda t: bases
    m.rebuilding = m.losing_early = lambda: False
    m.bot.army.giving_ground, m.bot.army.army_supply = False, lambda: army
    m.bot.already_pending = m.bot.worker_en_route_to_build = lambda t: 0
    m.bot.townhalls = SimpleNamespace(amount=bases)
    m.bot.economy = SimpleNamespace(workers_total=lambda: probes)
    m.bot.scouting.read.has = lambda s: s in signals
    m.bot.scouting.read.response.hold_expansion = m.bot.scouting.read.response.expand_earlier = False
    return m.want_nexus()


def test_army_before_the_third_base_when_an_attack_is_being_prepared():
    assert next_base(240, 10)
    assert not next_base(240, 10, [Signal.TIMING_ATTACK])
    assert next_base(270, config.THIRD_ARMY_SUPPLY, [Signal.TIMING_ATTACK])
    assert next_base(config.THIRD_AT_LATEST, 18, [Signal.TIMING_ATTACK])


def test_no_third_or_fourth_base_with_half_the_usual_army():
    assert next_base(240, 12, probes=37)               # a quiet game: the third at 4:00, the fourth at 7:15
    assert next_base(435, 62, bases=3)
    assert not next_base(369, 18, probes=33)           # an early attack was held, the army is still small
    assert next_base(369, 26, probes=33)
    assert not next_base(451, 26, bases=3)
    assert next_base(451, 26, bases=3, minerals=config.REBUILD_BASES_FROM)
    assert not next_base(240, 12, probes=25)           # and two bases have room for more probes than this


def test_units_before_the_fourth_base_when_their_army_is_as_big_as_ours():
    assert not next_base(435, 62, bases=3, theirs=4500)                              # we have 4960
    assert next_base(435, 62, bases=3, theirs=3500)
    assert next_base(435, 62, bases=3, theirs=4500, minerals=config.FOURTH_BANK)     # enough for both
    assert next_base(config.FOURTH_AT_LATEST, 62, bases=3, theirs=6000)              # the main runs dry at 10:00
    assert next_base(300, 25, theirs=2500)                                           # the third is another question


def test_the_fourth_base_comes_from_minerals_that_buy_no_good_unit():
    # Against Terran near full supply no more zealots are made: 600 to 1,100 minerals lay unused from 8:00 to 8:40.
    assert next_base(480, 84, bases=3, theirs=6000, minerals=config.FOURTH_NEAR_FULL, near_full=True)
    assert not next_base(480, 84, bases=3, theirs=6000, minerals=config.FOURTH_NEAR_FULL)
    assert not next_base(480, 84, bases=3, theirs=6000, minerals=400, near_full=True)      # a stalker first


@pytest.mark.parametrize("time, seconds_left, threat, geysers", [
    (500, config.GAS_AHEAD - 1, False, 8), (500, config.GAS_AHEAD + 1, False, 6), (500, 5, True, 6), (config.GAS_AHEAD_FROM - 1, 5, False, 6)])
def test_the_assimilators_of_a_new_base_are_done_with_its_nexus(time, seconds_left, threat, geysers):
    m = macro(200, time=time)
    m.bot.scouting.read.response.rushed = False
    m.bot.army.rush = SimpleNamespace(imminent=False, air=False)
    soon = SimpleNamespace(build_progress=1 - seconds_left / config.NEXUS_SECONDS)
    m.bot.townhalls = SimpleNamespace(amount=4, ready=[SimpleNamespace(build_progress=1.0)] * 3, not_ready=[soon])
    m.colossi_early, m.under_threat, m.bot.supply_used, m.bot.vespene, m.bot.midgame_tech = lambda: False, lambda: threat, 90, 100, False
    assert m.gas_target() == geysers


def test_no_forge_and_no_stargate_with_half_the_usual_army():
    have = {U.GATEWAY: 12, U.CYBERNETICSCORE: 1, U.TWILIGHTCOUNCIL: 1}

    def next_one(army, minerals=500):
        _, built = build(400, {U.FORGE, U.ROBOTICSFACILITY}, have, minerals=minerals, army=army)
        return built[:1]

    assert next_one(45) == [U.FORGE]
    assert next_one(20) == [U.ROBOTICSFACILITY]        # its units are army
    assert next_one(20, minerals=config.REBUILD_BASES_FROM) == [U.FORGE]


def test_a_bigger_army_seen_lately_means_units_first(monkeypatch):
    from bot import army as army_module

    def weaker(race, rating, seen_ago=5.0):
        monkeypatch.setattr(army_module, "strength_ratio", lambda ours, theirs: rating)
        army = Army.__new__(Army)
        army.bot = SimpleNamespace(
            time=400.0, enemy_race=race, scouting=SimpleNamespace(enemy_army_value=lambda: 0),
            state=SimpleNamespace(score=SimpleNamespace(lost_minerals_army=0, lost_vespene_army=0,
                                                        killed_minerals_army=0, killed_vespene_army=0)))
        army.beating, army.runby = SimpleNamespace(update=lambda *a: None, on=lambda *a: False), SimpleNamespace(lost=0.0)
        army._next_comparison, army._weaker_at = 0.0, -999.0
        army._seen = {1: ("an army", 400.0 - seen_ago)}
        army.units, army._side = lambda: [], lambda mine, theirs: None
        army.value = lambda units: 3000 * len(units)
        army._look_for_a_beating(3000)
        return army.beaten

    assert weaker(Race.Terran, 0.9)
    assert not weaker(Race.Terran, 1.1)
    assert not weaker(Race.Zerg, 0.9)       # rated 0.9 our stalkers clearly win
    assert weaker(Race.Zerg, 0.5)
    assert not weaker(Race.Terran, 0.9, seen_ago=60.0)


def test_charge_comes_early_when_there_are_many_zealots():
    def due(time, zealots):
        m = macro(time=time)
        m.bot.units = lambda kind: SimpleNamespace(amount=zealots)
        return m.charge_due()

    assert due(420, config.CHARGE_ZEALOTS)
    assert not due(420, config.CHARGE_ZEALOTS - 1)
    assert not due(300, 18)                      # against an early attack units come first
    assert due(config.CHARGE_TIME + 1, 0)
