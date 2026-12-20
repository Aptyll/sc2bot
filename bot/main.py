"""BulwarkBot: defensive macro Protoss.

Game plan in one line: out-mine the opponent (speed mining, perfect
saturation, warp prism transfers), hold every attack at home with gateway
units, cannons and shield batteries, scout with hallucinated phoenixes, and
only move out when maxed or far ahead.
"""

from __future__ import annotations

import json
import logging
import os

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
        self.reserve_vespene = 0
        self.scouting = Scouting(self)
        self.economy = Economy(self)
        self.prism = PrismLogistics(self)
        self.defense = StaticDefense(self)
        self.army = Army(self)
        self.macro = Macro(self)
        self.timeline: list[dict] = []
        self._next_stats = 60.0

    async def on_start(self) -> None:
        self.client.game_step = 2  # act every 2 game frames (~11 times per game second)
        self.scouting.on_start()
        self.defense.on_start()
        log.info("Bulwark starting on %s vs %s", self.game_info.map_name, self.enemy_race)

    async def on_step(self, iteration: int) -> None:
        self.scouting.update_memory()
        saving = self.macro.saving_for
        if saving is not None:
            cost = self.calculate_cost(saving)
            self.reserve_minerals, self.reserve_vespene = cost.minerals, cost.vespene
        else:
            self.reserve_minerals = self.reserve_vespene = 0

        await self.army.step()            # may pull workers for defense
        await self.prism.step()           # may reserve workers for a transfer
        await self.scouting.step()        # probe scout, hallucinated phoenixes
        self.economy.step()               # every remaining probe mines (with speed mining)
        await self.macro.step()           # probes, pylons, buildings, upgrades, chrono
        await self.defense.step()         # cannons and batteries
        await self.army.produce()         # spend the rest on gateway units
        if self.time >= self._next_stats:
            self._next_stats += 60
            self.timeline.append(self.stats())
            log.info("[%s] stats %s", self.time_formatted, self.timeline[-1])

    def stats(self) -> dict:
        sc = self.state.score
        return {
            "t": round(self.time),
            "workers": self.workers.amount,
            "bases": self.townhalls.ready.amount,
            "supply": self.supply_used,
            "army_supply": self.army.army_supply(),
            "income_m": round(sc.collection_rate_minerals),
            "income_g": round(sc.collection_rate_vespene),
            "collected": round(sc.collected_minerals + sc.collected_vespene),
            "killed": round(sc.killed_value_units + sc.killed_value_structures),
            "lost": round(sc.lost_minerals_army + sc.lost_vespene_army + sc.lost_minerals_economy + sc.lost_vespene_economy),
            "idle_prod": round(sc.idle_production_time),
            "read": self.scouting.read.summary(),
            "mode": self.army.mode.value,
        }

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
        out = os.environ.get("BULWARK_STATS")
        if out:
            record = {
                "result": game_result.name,
                "time": round(self.time),
                "enemy_race": self.enemy_race.name if self.enemy_race else None,
                "map": self.game_info.map_name,
                "final": self.stats(),
                "timeline": self.timeline,
                "prism": self.prism.history,
                "speed_mine_commands": self.economy.speed_mine_commands,
            }
            with open(out, "a") as f:
                f.write(json.dumps(record) + "\n")
