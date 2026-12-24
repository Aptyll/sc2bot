"""Where a group goes that leaves a fight: to one finished base, and to the same one until it is there.

It used to be the army's rally point, and that one jumps: to every nexus we start, also one in the middle of the map,
and back and forth between two bases that are equally far from the enemy. In the ladder losses to Enyo and yenniku
one unit fell before the army turned round and 62 in the 45 seconds after (research/fight-choices.md); 21 of 25 in one
of them after "home" had moved towards the enemy.
"""

from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING

import numpy as np
from sc2.position import Point2
from sc2.units import Units

from bot import config
from bot.wall import bfs, nearest_walkable

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)


def best_base(ours: list[float], theirs: list[float], to_army: list[float]) -> int:
    """Index of the base to go to. All are walking distances to each base: from the group, from the closest enemy,
    and from the rest of our army. A base the enemy reaches first lies behind them: only if there is no other."""
    def cost(i: int) -> float:
        behind = max(0.0, ours[i] - theirs[i])
        return ours[i] + 0.3 * to_army[i] + (40.0 + 2.0 * behind if behind > 0 else 0.0)

    return min(range(len(ours)), key=cost)


class WayHome:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self._fields: dict[tuple[float, float], np.ndarray] = {}     # base -> walking distance from everywhere
        self._going: dict[str, tuple[int, Point2, float]] = {}       # group -> (nexus tag, point, last asked)
        self._walk: np.ndarray | None = None

    def _distance(self, base: Point2, p: Point2) -> float:
        if self._walk is None:
            self._walk = self.bot.game_info.pathing_grid.data_numpy > 0
        field = self._fields.get(base)
        if field is None:
            field = self._fields[base] = bfs(self._walk, [(int(base.x), int(base.y))])      # 30 ms, once per base
        cell = nearest_walkable(self._walk, (int(p.x), int(p.y)), radius=4)
        steps = -1 if cell is None else int(field[cell[1], cell[0]])
        return float(steps) if steps >= 0 else 100.0 + p.distance_to(base)

    def point(self, name: str, group: Units) -> Point2:
        bot = self.bot
        now = bot.time
        bases = bot.townhalls.ready
        if not bases or not group:
            return self.army.rally_point()
        tag, spot, asked = self._going.get(name, (0, bot.start_location, -99.0))
        if now - asked < config.WAY_HOME_KEEP and bases.find_by_tag(tag) is not None:
            self._going[name] = (tag, spot, now)
            return spot
        middle = group.center
        foes = [e.position for e in self.army._enemies_around(middle, 30.0, memory=10.0)]
        rest = self.army.units().tags_not_in(self.army.detached).tags_not_in(group.tags)
        ours, theirs, to_army = [], [], []
        for b in bases:
            ours.append(self._distance(b.position, middle))
            theirs.append(min((self._distance(b.position, p) for p in foes), default=math.inf))
            to_army.append(self._distance(b.position, rest.center) if rest.amount >= 4 else 0.0)
        base = bases[best_base(ours, theirs, to_army)]
        spot = base.position.towards(Point2.center(foes) if foes else bot.scouting.enemy_main_guess, 3)
        self._going[name] = (base.tag, spot, now)
        log.info("[%s] %s leaves for the base at (%.0f, %.0f), %.0f away", bot.time_formatted, name,
                 base.position.x, base.position.y, ours[bases.index(base)])
        return spot
