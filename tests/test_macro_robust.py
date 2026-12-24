"""Things that would stop our build for good: one odd reading, or one enemy building in the wrong place."""

import asyncio
from types import SimpleNamespace

from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot.macro import Macro


class Nexus(Point2):
    tag = 1


HOME = Nexus((20, 20))
GEYSERS = [Point2((27, 20)), Point2((20, 27))]


class Things(list):
    ready = idle = property(lambda self: self)

    def closer_than(self, d, p):
        return Things(q for q in self if q.distance_to(p) < d)


def test_warp_gate_is_noticed_although_its_order_showed_up_late():
    macro, asked = Macro.__new__(Macro), []

    class Core:
        type_id = U.CYBERNETICSCORE

        def __call__(self, ability):
            asked.append(ability)

    async def abilities(units):
        return [[AbilityId.RESEARCH_WARPGATE] if not asked else [] for _ in units]

    macro.bot = SimpleNamespace(
        time_formatted="2:12", can_afford=lambda what: True, get_available_abilities=abilities, already_pending_upgrade=lambda up: 0.0,
        army=SimpleNamespace(rush=SimpleNamespace(units_first=lambda: None)),
        structures=lambda kind: Things([Core()] if kind is U.CYBERNETICSCORE else []))
    # Ordered, not visible for a step, just begun, under way, finished.
    for progress in (0.0, 0.0, 0.0, 0.4, 1.0):
        macro.bot.already_pending_upgrade = lambda up, p=progress: p
        asyncio.run(macro.research_warpgate())
    assert asked == [AbilityId.RESEARCH_WARPGATE]
    assert macro.warpgate_done


def gas_order(ours=(), theirs=()):
    """The geyser a probe is sent to, if any."""
    macro, sent = Macro.__new__(Macro), []
    macro.live_gases, macro.gas_target, macro.hot = lambda: len(ours), lambda: 2, lambda place: False
    macro.gas_bases = lambda: [HOME]
    probe = SimpleNamespace(build_gas=sent.append)
    macro.bot = SimpleNamespace(
        time=400.0, vespene=0, can_afford=lambda what: True, worker_en_route_to_build=lambda what: 0,
        vespene_geyser=Things(GEYSERS), gas_buildings=Things(ours), enemy_structures=Things(theirs),
        economy=SimpleNamespace(pick_worker=lambda where: probe, closed=set(), raided=set()))
    done = asyncio.run(macro.assimilators())
    assert done == bool(sent)
    return sent[0] if sent else None


def test_a_geyser_the_enemy_took_is_skipped():
    assert gas_order() == GEYSERS[0]
    assert gas_order(theirs=[GEYSERS[0]]) == GEYSERS[1]


def test_no_free_geyser_does_not_hold_up_the_other_buildings():
    assert gas_order(ours=[GEYSERS[1]], theirs=[GEYSERS[0]]) is None
