"""Where new units warp in: at the pylon from which they reach the army first.

A pylon warps units in within 3.8 seconds when a finished nexus or gateway stands next to it, else it takes 11.4.
Measured in the game (4.10): next to a nexus means up to 6.96 cells between the centres (7.11 is slow), next to a
gateway up to 6.36 (6.52 is slow). In 24 ladder games before 2026-12-24, 36% of all warp-ins before 7:00 and 17% of
all took the slow way, because the pylon at the natural stood a little too far from its nexus or because the pylon
closest to the rally point was picked whatever its kind.

Those 7.6 seconds are as good as 31 cells of walking, so a slow pylon has to be that much closer to win.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit

from bot import config
from bot.split import walk_distance
from bot.wall import nearest_walkable

if TYPE_CHECKING:
    from bot.army import Army

FAST, SLOW = 3.8, 11.4      # seconds
NEAR_NEXUS, NEAR_GATE = 6.97, 6.4
SPEED = 4.13                # a Stalker, cells per second


def is_fast(pylon: tuple[float, float], nexuses: list, gates: list) -> bool:
    return any(math.dist(pylon, n) <= NEAR_NEXUS for n in nexuses) or any(math.dist(pylon, g) <= NEAR_GATE for g in gates)


def arrival(walk: float, fast: bool) -> float:
    """Seconds from the order until the new unit stands where it is needed."""
    return walk / SPEED + (FAST if fast else SLOW)


class WarpIn:
    """Picks the pylon. Walking distances are searched once per meeting place (about 0.1 s) and kept."""

    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self._fields: dict[tuple[int, int], list[list[float]]] = {}
        self._cells: dict[tuple[float, float], tuple[int, int] | None] = {}    # pylon position -> walkable cell beside it

    def walk(self, start: Point2, goal: Point2) -> float:
        """Walking distance from a pylon to where the unit is needed."""
        grid = self.army.posts.ground.walk
        key = (int(goal.x // 3), int(goal.y // 3))
        if key not in self._fields:
            if len(self._fields) >= 40:
                self._fields.pop(next(iter(self._fields)))
            self._fields[key] = walk_distance(grid, goal)
        if start not in self._cells:
            self._cells[start] = nearest_walkable(grid, (int(start.x), int(start.y)), radius=8)
        c = self._cells[start]
        return math.inf if c is None else self._fields[key][c[1]][c[0]]

    def pylon(self, goal: Point2, clear: float) -> Unit | None:
        """The ready pylon from which new units are at `goal` first, not one with enemies within `clear` if we can help it."""
        bot = self.bot
        pylons = bot.structures(U.PYLON).ready
        if not pylons:
            return None
        fighters = self.army.enemy_fighters()
        safe = pylons.filter(lambda p: not fighters.closer_than(clear, p)) or pylons
        if not config.FAST_WARP:
            return safe.closest_to(goal)
        nexuses = [n.position for n in bot.townhalls.ready]
        gates = [g.position for g in bot.structures.of_type({U.GATEWAY, U.WARPGATE}).ready]
        return min(safe, key=lambda p: (arrival(self.walk(p.position, goal), is_fast(p.position, nexuses, gates)),
                                        p.distance_to(goal)))
