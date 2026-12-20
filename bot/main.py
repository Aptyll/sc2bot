"""BulwarkBot: defensive macro Protoss.

Game plan in one line: out-mine the opponent (speed mining, perfect
saturation, warp prism transfers), hold every attack at home with gateway
units, cannons and shield batteries, scout with hallucinated phoenixes, and
only move out when maxed or far ahead.
"""

from __future__ import annotations

import logging

from sc2.bot_ai import BotAI
from sc2.data import Result
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.unit import Unit

from bot.army import Army
from bot.defense import StaticDefense
from bot.economy import Economy
from bot.macro import Macro
from bot.prism import PrismLogistics
from bot.scouting import Scouting

log = logging.getLogger(__name__)


class BulwarkBot(BotAI):
    NAME = "Bulwark"

    def __init__(self) -> None:
        super().__init__()
        self.reserved_workers: set[int] = set()
        self.reserve_minerals = 0
        self.scouting = Scouting(self)
        self.economy = Economy(self)
        self.prism = PrismLogistics(self)
        self.defense = StaticDefense(self)
        self.army = Army(self)
        self.macro = Macro(self)

    async def on_start(self) -> None:
        self.client.game_step = 2  # act every 2 game frames (~11 times per game second)
        self.scouting.on_start()
        self.defense.on_start()
        log.info("Bulwark starting on %s vs %s", self.game_info.map_name, self.enemy_race)

    async def on_step(self, iteration: int) -> None:
        self.scouting.update_memory()
        self.reserve_minerals = 400 if self.macro.want_nexus() and self.minerals < 400 else 0

        await self.army.step()            # may pull workers for defense
        await self.prism.step()           # may reserve workers for a transfer
        await self.scouting.step()        # probe scout, hallucinated phoenixes
        self.economy.step()               # every remaining probe mines (with speed mining)
        await self.macro.step()           # probes, pylons, buildings, upgrades, chrono
        await self.defense.step()         # cannons and batteries
        await self.army.produce()         # spend the rest on gateway units

    def prism_cargo_workers(self) -> list[int]:
        prism = self.prism.prism
        if prism is None:
            return []
        return [t for t in prism.passengers_tags if t in self.prism.job.workers] if self.prism.job else []

    async def on_unit_destroyed(self, unit_tag: int) -> None:
        self.reserved_workers.discard(unit_tag)
        self.army.worker_defenders.discard(unit_tag)
        self.economy.on_unit_destroyed(unit_tag)
        self.scouting.on_unit_destroyed(unit_tag)
        self.prism.on_unit_destroyed(unit_tag)

    async def on_building_construction_complete(self, unit: Unit) -> None:
        if unit.type_id == U.NEXUS:
            self.prism.on_nexus_complete(unit)

    async def on_end(self, game_result: Result) -> None:
        log.info("Game over: %s at %s", game_result, self.time_formatted)
        log.info("Speed-mining commands issued: %d", self.economy.speed_mine_commands)
        for row in self.prism.history:
            log.info("Prism transfer: %s", row)
