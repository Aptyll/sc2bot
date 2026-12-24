"""An attack on its way: walk past what can't hurt us, and don't stop where others have to pass.

An attack order stops at every building in reach. On a ramp that is a traffic jam: the first four Stalkers shot at a Gateway
above them (Ultralove, 12:14) while 17 units waited below for 45 seconds.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from scipy.ndimage import binary_dilation

from bot import config
from bot.per_step import per_step

if TYPE_CHECKING:
    from bot.main import BulwarkBot

ARMED = {U.PHOTONCANNON, U.BUNKER, U.SPINECRAWLER, U.PLANETARYFORTRESS}
WALKERS = {U.STALKER, U.ZEALOT, U.IMMORTAL, U.COLOSSUS, U.ARCHON}      # the others have their own ways


class March:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self._ramps: np.ndarray | None = None      # [y][x]: on a ramp, or nearly

    @per_step
    def _armed(self) -> list[Point2]:
        return [s.position for s in self.bot.scouting.structures.values() if s.type_id in ARMED]

    def passes(self, u: Unit, target: Point2) -> bool:
        """Nobody to fight near this unit: should it walk on, instead of attacking the buildings beside the way?"""
        return (u.distance_to(target) > config.EARLY_WALK_PAST
                and not any(p.distance_to(u.position) < config.EARLY_ARMED for p in self._armed()))

    def near_ramp(self, p: Point2) -> bool:
        if self._ramps is None:
            grid = np.zeros_like(self.bot.game_info.pathing_grid.data_numpy, dtype=bool)
            for ramp in self.bot.game_info.map_ramps:
                for c in ramp.points:
                    grid[int(c[1]), int(c[0])] = True
            self._ramps = binary_dilation(grid, iterations=config.RAMP_CLEAR)
        return bool(self._ramps[int(p.y), int(p.x)])
