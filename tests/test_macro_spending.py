"""What macro does with a full bank, and with buildings under fire."""

import asyncio
from types import SimpleNamespace

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.army import WARP_ABILITY, WARP_COOLDOWN, Army
from bot.macro import Macro


def macro(minerals=0, time=900, workers=72):
    m = Macro.__new__(Macro)
    m._unfinished, m._shot_down, m.cancelled = {}, [], 0
    m.count = lambda t: 12
    m.under_threat = lambda: False
    m.bot = SimpleNamespace(
        time=time, time_formatted="15:00", minerals=minerals, workers=SimpleNamespace(amount=workers),
        scouting=SimpleNamespace(read=SimpleNamespace(response=SimpleNamespace(extra_gateways=0)), structures={}),
        structures=lambda t: SimpleNamespace(ready=SimpleNamespace(amount=12)))
    return m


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


def pylon_wanted(cap, used, pending=0, nexus_progress=(), minerals=200):
    m = macro(minerals, time=540)
    built = []

    async def build_pylon():
        built.append(1)
        return True

    m.build_pylon = build_pylon
    m.supply_at_risk = lambda: 0
    halls = [SimpleNamespace(build_progress=p) for p in nexus_progress]
    m.bot.townhalls = SimpleNamespace(
        ready=SimpleNamespace(amount=3),
        not_ready=SimpleNamespace(filter=lambda f: SimpleNamespace(amount=sum(map(f, halls)))))
    m.bot.supply_cap, m.bot.supply_used, m.bot.supply_left = cap, used, cap - used
    m.bot.already_pending = lambda t: pending
    m.bot.structures = lambda t: SimpleNamespace(ready=SimpleNamespace(amount=8), __bool__=lambda s: True)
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


# --------------------------------------------------------------- who gets the money first --
def spender(minerals, saving=None, reserve=0, beaten=False, outmatched_at=-999.0, probes=60):
    m = macro(minerals, time=430, workers=probes)
    m.saving_for = saving
    costs = {U.PROBE: 50, U.PHOENIX: 150, U.NEXUS: 400}
    m.bot.can_afford = lambda t: m.bot.minerals >= costs[t]
    m.bot.can_spend = lambda t: m.bot.minerals - costs[t] >= reserve
    m.bot.army = SimpleNamespace(beaten=beaten, outmatched_at=outmatched_at)
    m.bot.townhalls = SimpleNamespace(ready=[1])
    return m


def test_everything_waits_for_the_next_nexus():
    assert spender(200).may_buy(U.PHOENIX)
    assert not spender(200, saving=U.NEXUS, reserve=400).may_buy(U.PHOENIX)
    assert spender(560, saving=U.NEXUS, reserve=400).may_buy(U.PHOENIX)
    assert spender(200, saving=U.FORGE, reserve=150).may_buy(U.PHOENIX)  # that one is none of its business


def test_units_first_while_we_are_being_beaten():
    assert not spender(200).units_first()
    assert spender(200, beaten=True).units_first()
    assert spender(200, outmatched_at=425).units_first()
    assert not spender(200, outmatched_at=400).units_first()
    assert not spender(config.UNITS_FIRST_BANK + 1, beaten=True).units_first()  # every gateway is busy anyway


def test_the_next_probe_never_waits_when_few_are_left():
    assert not spender(100, probes=30).last_probes()
    assert spender(100, probes=config.LAST_PROBES - 1).last_probes()


def gates(minerals, ready_at):
    """Army.produce() with one warpgate for each entry of ready_at, when nothing more than `minerals` is there."""
    a = Army.__new__(Army)
    a._gate_ready_at = dict(enumerate(ready_at))
    a.desired_type = lambda: U.STALKER
    a._leaves_room = lambda t: True
    a._warp_pylon = lambda: SimpleNamespace(position=SimpleNamespace(random_on_distance=lambda d: Point2((5, 5))))
    warped = []
    warpgates = [SimpleNamespace(tag=i, warp_in=lambda t, p, i=i: warped.append(i)) for i in range(len(ready_at))]

    class Nothing(list):
        idle = property(lambda self: self)
        amount = 0

    async def abilities(units):  # like the game: only what is paid for and not cooling down
        return [[WARP_ABILITY[U.STALKER]] if minerals >= 125 and 100 >= ready_at[u.tag] else [] for u in units]

    async def placement(*args, **kwargs):
        return Point2((5, 5))

    a.bot = SimpleNamespace(
        time=100.0, minerals=minerals, supply_left=20, get_available_abilities=abilities, find_placement=placement,
        can_spend=lambda t: minerals >= 125, macro=SimpleNamespace(is_reserved=lambda p: False),
        structures=lambda t: SimpleNamespace(ready=warpgates if t == U.WARPGATE else Nothing()))
    asyncio.run(a.produce())
    return a, warped


def test_a_gate_without_money_is_idle_and_one_cooling_down_is_not():
    army, warped = gates(60, ready_at=[90, 95, 110])
    assert army.waiting_production == 2 and army.production_starved() and not warped
    army, warped = gates(200, ready_at=[90, 110])
    assert warped == [0] and army.waiting_production == 0
    assert army._gate_ready_at[0] == 100 + WARP_COOLDOWN[U.STALKER]
