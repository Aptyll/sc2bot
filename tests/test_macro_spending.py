"""What macro does with a full bank, and with a base spot that does not work."""

import asyncio
from types import SimpleNamespace

from sc2.position import Point2

from bot import config
from bot.macro import Macro


def macro(minerals=0, time=900, workers=72):
    m = Macro.__new__(Macro)
    m._base_tries, m._base_paused = {}, {}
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
