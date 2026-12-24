"""What macro does with a full bank, and with a base spot that does not work."""

import asyncio
from types import SimpleNamespace

from sc2.position import Point2

from bot import config
from bot.macro import Macro


def macro(minerals=0, time=900, workers=72):
    m = Macro.__new__(Macro)
    m._base_tries, m._base_paused = {}, {}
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


def bases(m, spots, enemy=()):
    class Halls(list):
        def closer_than(self, d, p):
            return [h for h in self if h.distance_to(p) < d]

    async def walk(a, b):
        return a.distance_to(b)

    m.bot.townhalls = Halls()
    m.bot.mineral_field = SimpleNamespace(closer_than=lambda d, p: [1])
    m.bot.expansion_locations_list = spots
    m.bot.start_location = Point2((0, 0))
    m.bot.client = SimpleNamespace(query_pathing=walk)
    m.bot.scouting.structures = {i: SimpleNamespace(position=p) for i, p in enumerate(enemy)}
    m.hot = lambda p: False


def test_a_base_spot_that_keeps_failing_is_skipped_for_a_while():
    near, far = Point2((20, 0)), Point2((60, 0))
    m = macro()
    bases(m, [near, far])
    assert asyncio.run(m.next_base_spot()) == near
    for _ in range(config.BASE_SPOT_TRIES):
        m._note_base_try(near)
    assert asyncio.run(m.next_base_spot()) == far
    m.bot.time += config.BASE_SPOT_PAUSE + 1
    assert asyncio.run(m.next_base_spot()) == near


def test_a_base_the_enemy_holds_is_not_a_spot():
    near, far = Point2((20, 0)), Point2((60, 0))
    m = macro()
    bases(m, [near, far], enemy=[Point2((22, 1))])
    assert asyncio.run(m.next_base_spot()) == far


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
