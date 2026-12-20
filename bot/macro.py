"""Macro: probes, pylons, gas, expansions, tech buildings, upgrades and chrono boost.

Not a fixed script. Each step looks at time, supply and the build read and
places at most one new structure, in priority order. Timings follow herO's
skeleton from research/pro-study/hero.md (natural ~1:25, third ~3:45-4:15,
forge and +1 weapons ~4:30, 8-10 gates by ~6:30, fourth ~7:15), bent towards
defense: batteries early, cannons at every base, no all-ins.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from sc2.data import Race
from sc2.ids.ability_id import AbilityId
from sc2.ids.buff_id import BuffId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId as Up
from sc2.position import Point2
from sc2.unit import Unit

from bot.geometry import away_from_minerals

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

FORGE_UPGRADES = [
    Up.PROTOSSGROUNDWEAPONSLEVEL1, Up.PROTOSSGROUNDARMORSLEVEL1,
    Up.PROTOSSGROUNDWEAPONSLEVEL2, Up.PROTOSSGROUNDARMORSLEVEL2,
    Up.PROTOSSSHIELDSLEVEL1,
    Up.PROTOSSGROUNDWEAPONSLEVEL3, Up.PROTOSSGROUNDARMORSLEVEL3,
    Up.PROTOSSSHIELDSLEVEL2,
]
PREVIOUS_LEVEL = {
    Up.PROTOSSGROUNDWEAPONSLEVEL2: Up.PROTOSSGROUNDWEAPONSLEVEL1,
    Up.PROTOSSGROUNDWEAPONSLEVEL3: Up.PROTOSSGROUNDWEAPONSLEVEL2,
    Up.PROTOSSGROUNDARMORSLEVEL2: Up.PROTOSSGROUNDARMORSLEVEL1,
    Up.PROTOSSGROUNDARMORSLEVEL3: Up.PROTOSSGROUNDARMORSLEVEL2,
    Up.PROTOSSSHIELDSLEVEL2: Up.PROTOSSSHIELDSLEVEL1,
}


class Macro:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.warpgate_done = False
        self._warpgate_started = False
        self._last_structure_order = -99.0
        self._observers_wanted = 1
        self.saving_for: U | None = None

    # ------------------------------------------------------------- helpers --
    @property
    def bases(self) -> int:
        return self.bot.townhalls.amount

    def count(self, type_id: U) -> float:
        """Existing (incl. under construction) plus ordered."""
        bot = self.bot
        existing = bot.structures(type_id).amount if type_id not in (U.GATEWAY,) else (
            bot.structures(U.GATEWAY).amount + bot.structures(U.WARPGATE).amount
        )
        return existing + bot.worker_en_route_to_build(type_id)

    def enemy_race(self) -> Race | None:
        r = self.bot.enemy_race
        return None if r in (None, Race.Random) else r

    def upgrade_state(self, up: Up) -> float:
        return self.bot.already_pending_upgrade(up)

    # ---------------------------------------------------------------- step --
    async def step(self) -> None:
        self.train_probes()
        self.chrono()
        self.upgrades()
        self.morph_warpgates()
        await self.research_warpgate()
        self.train_robo()
        if self.bot.time - self._last_structure_order > 0.5:
            if await self.build_structures():
                self._last_structure_order = self.bot.time

    # --------------------------------------------------------------- probes --
    def train_probes(self) -> None:
        bot = self.bot
        wanted = bot.economy.ideal_worker_count()
        have = bot.workers.amount + bot.already_pending(U.PROBE) + len(bot.prism_cargo_workers())
        if have >= wanted:
            return
        for nexus in bot.townhalls.ready.idle:
            if have >= wanted or not bot.can_afford(U.PROBE):
                return
            nexus.train(U.PROBE)
            have += 1

    # --------------------------------------------------------------- chrono --
    def chrono(self) -> None:
        bot = self.bot
        casters = bot.townhalls.ready.filter(lambda n: n.energy >= 50)
        if not casters:
            return
        targets: list[Unit] = []
        if bot.time < 240:
            targets += [n for n in bot.townhalls.ready if not n.is_idle]
        for t in (U.CYBERNETICSCORE, U.GATEWAY, U.FORGE, U.TWILIGHTCOUNCIL):
            targets += [s for s in bot.structures(t).ready if not s.is_idle and self._is_researching(s)]
        targets += [s for s in bot.structures(U.ROBOTICSFACILITY).ready if not s.is_idle]
        targets += list(bot.structures(U.WARPGATE).ready)
        targets += [n for n in bot.townhalls.ready if not n.is_idle]
        for t in targets:
            if t.has_buff(BuffId.CHRONOBOOSTENERGYCOST):
                continue
            caster = casters.closest_to(t)
            caster(AbilityId.EFFECT_CHRONOBOOSTENERGYCOST, t)
            return

    @staticmethod
    def _is_researching(s: Unit) -> bool:
        return bool(s.orders) and "RESEARCH" in s.orders[0].ability.id.name

    # ------------------------------------------------------------- upgrades --
    async def research_warpgate(self) -> None:
        """Patch 5.0.16 moved Warpgate research to the Gateway; it is unclear if 5.0.17 kept that.

        So we ask the game which building offers it instead of assuming.
        """
        bot = self.bot
        if self._warpgate_started:
            state = self.upgrade_state(Up.WARPGATERESEARCH)
            self.warpgate_done = state >= 1
            if state > 0:
                return
            self._warpgate_started = False  # the order was lost (building died, not enough money)
        if not bot.can_afford(Up.WARPGATERESEARCH):
            return
        candidates = list(bot.structures(U.CYBERNETICSCORE).ready.idle) + list(bot.structures(U.GATEWAY).ready.idle)
        if not candidates:
            return
        abilities = await bot.get_available_abilities(candidates)
        for building, ab in zip(candidates, abilities):
            if AbilityId.RESEARCH_WARPGATE in ab:
                building(AbilityId.RESEARCH_WARPGATE)
                self._warpgate_started = True
                log.info("[%s] warpgate research from %s", bot.time_formatted, building.type_id.name)
                return

    def upgrades(self) -> None:
        bot = self.bot
        if bot.structures(U.TWILIGHTCOUNCIL).ready:
            first, second = (Up.CHARGE, Up.BLINKTECH) if self.enemy_race() == Race.Zerg else (Up.BLINKTECH, Up.CHARGE)
            for up in (first, second):
                if self.upgrade_state(up) == 0:
                    if bot.can_afford(up):
                        bot.research(up)
                    break
        ordered: set[Up] = set()
        for _ in bot.structures(U.FORGE).ready.idle:
            for up in FORGE_UPGRADES:
                if up in ordered or self.upgrade_state(up) > 0:
                    continue
                prev = PREVIOUS_LEVEL.get(up)
                if prev is not None and self.upgrade_state(prev) < 1:
                    continue  # previous level still researching
                if not bot.can_afford(up):
                    return  # save up for the next one in order
                # research() returns False if the requirement (Twilight for level 2+) is missing
                if bot.research(up):
                    ordered.add(up)
                    break

    def morph_warpgates(self) -> None:
        if not self.warpgate_done:
            return
        bot = self.bot
        for g in bot.structures(U.GATEWAY).ready.idle:
            # 5.0.16 made the transform cost 25/25; 5.0.17 made it free again. Guard in case of a rollback.
            if bot.minerals < 25 or bot.vespene < 25:
                return
            g(AbilityId.MORPH_WARPGATE)

    def train_robo(self) -> None:
        bot = self.bot
        resp = bot.scouting.read.response
        self._observers_wanted = 2 if resp.need_detection else 1
        for robo in bot.structures(U.ROBOTICSFACILITY).ready.idle:
            observers = bot.units({U.OBSERVER, U.OBSERVERSIEGEMODE}).amount + bot.already_pending(U.OBSERVER)
            prisms = bot.units({U.WARPPRISM, U.WARPPRISMPHASING}).filter(lambda u: not u.is_hallucination).amount
            prisms += bot.already_pending(U.WARPPRISM)
            if observers < self._observers_wanted and bot.can_afford(U.OBSERVER):
                robo.train(U.OBSERVER)
            elif prisms < 1 and bot.time > 300 and bot.can_afford(U.WARPPRISM):
                robo.train(U.WARPPRISM)

    # ----------------------------------------------------------- structures --
    def gas_target(self) -> int:
        bot = self.bot
        if self.bases < 2 or bot.time < 150:
            return 1 if bot.supply_used < 20 else 2
        if self.bases == 2 or bot.time < 330:
            return 4
        return min(8, 2 * bot.townhalls.ready.amount)

    def gateway_target(self) -> int:
        bot = self.bot
        resp = bot.scouting.read.response
        t = bot.time
        if t < 100:
            base = 1
        elif t < 180:
            base = 2
        elif t < 260:
            base = 3
        else:
            base = max(4, min(12, bot.workers.amount // 7))
        return base + resp.extra_gateways

    def want_nexus(self) -> bool:
        bot = self.bot
        resp = bot.scouting.read.response
        n = self.bases
        army = bot.army.army_supply()
        if bot.already_pending(U.NEXUS) or bot.worker_en_route_to_build(U.NEXUS):
            return False
        if n == 1:
            if resp.hold_expansion:
                return bot.time > 210 and army >= 8
            if self.enemy_race() == Race.Protoss:  # PvP: second gate first, nexus later
                return bot.time > 150 and self.count(U.GATEWAY) >= 2
            return bot.supply_used >= 19
        if n == 2:
            earliest = 200 if resp.expand_earlier else 225
            return bot.time > earliest and army >= 8 and not resp.hold_expansion
        if n == 3:
            return bot.time > 420 and bot.workers.amount >= 50
        # 5th base and beyond: when we are near the worker cap or bases are running dry.
        return bot.workers.amount >= 66 and bot.economy.mineral_slots_free() < 6

    async def build_structures(self) -> bool:
        bot = self.bot
        self.saving_for = None
        resp = bot.scouting.read.response
        t = bot.time

        if await self.pylons():
            return True
        if not bot.structures(U.PYLON).ready:
            return False

        # Order matters: earlier entries get the money first.
        if self.count(U.GATEWAY) < 1 and bot.supply_used >= 15:
            return await self.build_near_pylon(U.GATEWAY)
        if self.want_nexus():
            if bot.can_afford(U.NEXUS):
                return await self.expand()
            self.saving_for = U.NEXUS
            return True
        if bot.structures(U.GATEWAY).ready and self.count(U.CYBERNETICSCORE) < 1:
            return await self.build_near_pylon(U.CYBERNETICSCORE)
        if await self.assimilators():
            return True
        core_ready = bool(bot.structures(U.CYBERNETICSCORE).ready)
        if not core_ready:
            return False
        danger = resp.hold_expansion or resp.extra_cannons_natural > 0
        gates = self.gateway_target()
        # (structure, how many we want now), highest priority first. The first unmet entry gets the
        # money: if we can't afford it yet we save for it instead of spending on something lower.
        wants: list[tuple[U, int]] = [(U.GATEWAY, min(gates, 3))]
        if t > 270 or (danger and t > 150) or resp.need_detection:
            wants.append((U.FORGE, 1))
        if t > (180 if self.enemy_race() != Race.Zerg else 260):
            wants.append((U.TWILIGHTCOUNCIL, 1))
        if t > 330 or resp.need_detection:
            wants.append((U.ROBOTICSFACILITY, 1))
        wants.append((U.GATEWAY, gates))
        if self.bases >= 3 and t > 420:
            wants.append((U.FORGE, 2))
        for type_id, n in wants:
            if self.count(type_id) >= n:
                continue
            if not bot.can_afford(type_id):
                if type_id != U.GATEWAY:
                    self.saving_for = type_id  # army production leaves this much money alone
                return False
            return await self.build_near_pylon(type_id)
        return False

    async def pylons(self) -> bool:
        bot = self.bot
        if bot.supply_cap >= 200:
            return False
        pending = bot.already_pending(U.PYLON)
        if bot.supply_used < 14:
            return False
        if not bot.structures(U.PYLON) and not pending:
            return await self.build_pylon()
        # Supply that production can eat during one pylon build (~18s).
        gates = bot.structures({U.GATEWAY, U.WARPGATE}).ready.amount
        robos = bot.structures(U.ROBOTICSFACILITY).ready.amount
        burn = bot.townhalls.ready.amount * 1 + gates * 2 + robos * 2 + 2
        if bot.supply_left + pending * 8 < burn and pending < 1 + bot.supply_cap // 60:
            return await self.build_pylon()
        return False

    async def build_pylon(self) -> bool:
        bot = self.bot
        if not bot.can_afford(U.PYLON):
            return False
        nexuses = bot.townhalls.ready or bot.townhalls
        if not nexuses:
            return False
        # Spread pylons: behind the nexus with the fewest pylons around it.
        nexus = min(nexuses, key=lambda n: bot.structures(U.PYLON).closer_than(12, n).amount)
        minerals = bot.mineral_field.closer_than(10, nexus)
        spot = away_from_minerals(nexus.position, minerals.center, 7) if minerals else nexus.position
        return await self.place(U.PYLON, spot, max_distance=10)

    async def assimilators(self) -> bool:
        bot = self.bot
        if bot.gas_buildings.amount + bot.worker_en_route_to_build(U.ASSIMILATOR) >= self.gas_target():
            return False
        if not bot.can_afford(U.ASSIMILATOR):
            return False
        for nexus in bot.townhalls.ready:
            for geyser in bot.vespene_geyser.closer_than(10, nexus):
                if bot.gas_buildings.closer_than(1, geyser):
                    continue
                worker = bot.economy.pick_worker(geyser.position)
                if worker is None:
                    return False
                worker.build_gas(geyser)
                return True
        return False

    async def expand(self) -> bool:
        bot = self.bot
        loc = await bot.get_next_expansion()
        if loc is None:
            return False
        worker = bot.economy.pick_worker(loc)
        if worker is None:
            return False
        worker.build(U.NEXUS, loc)
        log.info("[%s] expanding (base %d)", bot.time_formatted, self.bases + 1)
        return True

    async def build_near_pylon(self, type_id: U) -> bool:
        bot = self.bot
        if not bot.can_afford(type_id):
            return False
        if bot.tech_requirement_progress(type_id) < 1:
            return False
        # Production in the main, close to the main nexus but not in the mineral line.
        pylons = bot.structures(U.PYLON).ready
        main_pylons = pylons.closer_than(20, bot.start_location) or pylons
        pylon = main_pylons.closest_to(bot.start_location) if type_id != U.GATEWAY else main_pylons.random
        return await self.place(type_id, pylon.position.towards(bot.game_info.map_center, 3), max_distance=12)

    async def place(self, type_id: U, near: Point2, max_distance: int = 15) -> bool:
        bot = self.bot
        pos = await bot.find_placement(type_id, near, max_distance=max_distance, placement_step=2)
        if pos is None:
            return False
        # Keep the mineral lines clear.
        for nexus in bot.townhalls:
            minerals = bot.mineral_field.closer_than(10, nexus)
            if minerals and pos.distance_to(minerals.center) < nexus.distance_to(minerals.center) - 0.5:
                if pos.distance_to(nexus) < 9:
                    return False
        worker = bot.economy.pick_worker(pos)
        if worker is None:
            return False
        worker.build(type_id, pos)
        log.info("[%s] build %s", bot.time_formatted, type_id.name)
        return True
