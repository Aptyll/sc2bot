"""Burrowed lurkers. Without an observer the game never lists them, but it gives their place away twice:

- One that burrows in sight stays on the list until it is down, 1.3 s.
- Every attack shows its spines, a line of points 1 cell apart. The first is 1 cell from the lurker.

Before, an army of 20 stalkers walked in and out of the reach of 5 lurkers for 100 seconds and the base behind it died: once
their last hydralisk was dead nobody knew that there was an enemy. Now the bot remembers the places. An observer goes
there and stays (bot/army.py, `blind_spots`), and until it sees them nobody but a strike walks into their reach: a strike has
its own rule (bot/strike.py, `_blind`).
"""

from __future__ import annotations

import logging
import math
from collections.abc import Hashable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
from sc2.ids.effect_id import EffectId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.wall import bfs

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

OBSERVERS = {U.OBSERVER, U.OBSERVERSIEGEMODE}
LURKER_RADIUS = 0.94


@dataclass
class Spot:
    position: Point2
    at: float                    # last time we knew it was there
    reach: float                 # how far its spines go
    listed: bool = False         # the game shows it right now: an observer is close, or it is still digging


def origin(line: Sequence[tuple[float, float]]) -> tuple[float, float]:
    """Where the lurker sits that this line of spines comes from, the points in the game's order."""
    (x0, y0), (x1, y1) = line[0], line[1]
    return 2 * x0 - x1, 2 * y0 - y1


def steps_out(walk: np.ndarray, zones: list[tuple[float, float, float]], home: tuple[int, int]) -> np.ndarray:
    """Steps on foot from every cell [y, x] to the closest one outside all zones (x, y, radius), -1 where there is no way.
    Everyone leaves to the side from which our main can be reached, unless the zones cut it off."""
    h, w = walk.shape
    ys, xs = np.mgrid[0:h, 0:w] + 0.5
    inside = np.zeros_like(walk, dtype=bool)
    for x, y, r in zones:
        inside |= np.hypot(xs - x, ys - y) < r
    safe = walk & ~inside
    ours = safe & (bfs(safe, [home]) >= 0)
    out = ours if ours.any() else safe
    edge = np.zeros_like(out)       # only cells beside the zones matter
    for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
        edge |= out & np.roll(inside, step, axis)
    y, x = np.nonzero(edge)
    return bfs(walk, list(zip(x.tolist(), y.tolist())))


def follow(steps: np.ndarray, cell: tuple[int, int], n: int) -> tuple[int, int]:
    """The cell `n` steps further out."""
    h, w = steps.shape
    x, y = cell
    for _ in range(n):
        if steps[y, x] <= 0:
            break
        around = [(steps[b, a], abs(a - x) + abs(b - y), a, b) for a in range(x - 1, x + 2) for b in range(y - 1, y + 2)
                  if 0 <= a < w and 0 <= b < h and steps[b, a] >= 0 and steps[y, a] >= 0 and steps[b, x] >= 0]
        _, _, x, y = min(around)
    return x, y


class Buried:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.spots: dict[Hashable, Spot] = {}      # unit tag, or the place if we only ever saw its spines
        self._logged = -99.0
        self._steps: np.ndarray | None = None      # [y, x] steps on foot out of their reach
        self._key: tuple = ()
        self._until = -99.0

    def update(self) -> None:
        if not config.BURIED:
            return
        bot, now = self.bot, self.bot.time
        for s in self.spots.values():
            s.listed = False
        for e in bot.enemy_units.of_type({U.LURKERMP, U.LURKERMPBURROWED}):
            if e.type_id is U.LURKERMP:
                self.spots.pop(e.tag, None)        # it walks again
                self._forget(e.position, 3.0)
            elif not e.is_hallucination:
                self._forget(e.position, 1.0, but=e.tag)
                self.spots[e.tag] = Spot(e.position, now, max(e.ground_range, config.BURIED_REACH), listed=True)
        for effect in bot.state.effects:
            if effect.id is EffectId.LURKERMP and not effect.is_mine:
                line = [(p.x, p.y) for p in effect._proto.pos]      # python-sc2 makes a set of it, but the order matters
                if len(line) > 1:
                    self._spines(Point2(origin(line)), float(len(line)), now)
        observers = bot.units.of_type(OBSERVERS)
        for key, s in list(self.spots.items()):
            looked = not s.listed and now - s.at > 1.0 and any(o.distance_to(s.position) < config.BURIED_SEEN for o in observers)
            if looked or now - s.at > config.BURIED_SECONDS:
                del self.spots[key]

    def on_unit_destroyed(self, tag: int) -> None:
        self.spots.pop(tag, None)

    def _spines(self, where: Point2, reach: float, now: float) -> None:
        known = next((s for s in self.spots.values() if s.position.distance_to(where) < 1.0), None)
        if known is not None:
            known.at, known.reach = now, max(known.reach, reach)
            return
        self.spots[round(where.x), round(where.y)] = Spot(where, now, reach)

    def _forget(self, where: Point2, radius: float, but: Hashable = None) -> None:
        """Places we only know from spines, once we see the lurker itself."""
        for key, s in list(self.spots.items()):
            if key != but and isinstance(key, tuple) and s.position.distance_to(where) < radius:
                del self.spots[key]

    def hidden(self) -> list[Spot]:
        return [s for s in self.spots.values() if not s.listed]

    def step(self) -> None:
        """Overrules the orders of units that stand in the reach of lurkers they can't shoot. While what we can see does more
        damage here than the lurkers, everybody fights on. A strike has its own rule (Strike._blind)."""
        hidden = self.hidden()
        if not hidden:
            return
        bot, army = self.bot, self.bot.army
        units = army.units().filter(lambda u: army.detached.get(u.tag) != "strike")
        home = army.rally_point()
        zones = [(s.position.x, s.position.y, s.reach + LURKER_RADIUS) for s in hidden]
        steps = self._steps_out(zones)
        seen = army.enemy_fighters()
        gone = 0
        for u in units:
            if u.is_flying:
                continue
            x, y = u.position.x, u.position.y
            close = [r for zx, zy, r in zones if math.hypot(x - zx, y - zy) < r + u.radius + config.DODGE_MARGIN]
            if not close or sum(army._dps(e, u) for e in seen.closer_than(9, u)) > len(close) * config.BURIED_DPS:
                continue
            cell = int(x), int(y)
            if steps[cell[1], cell[0]] >= 0:
                a, b = follow(steps, cell, config.BURIED_STEPS)
                u.move(Point2((a + 0.5, b + 0.5)))
            else:
                u.move(home)
            gone += 1
        if gone and bot.time - self._logged > 15:
            self._logged = bot.time
            log.info("[%s] %d burrowed lurkers at (%.0f, %.0f), %d units step out of their reach until an observer is there (%d)",
                     bot.time_formatted, len(hidden), hidden[0].position.x, hidden[0].position.y, gone,
                     bot.units.of_type(OBSERVERS).amount)

    def _steps_out(self, zones: list[tuple[float, float, float]]) -> np.ndarray:
        """Two searches over the map, 8 ms: only when a lurker is new or gone, or after ten seconds of new buildings."""
        bot = self.bot
        key = tuple(sorted((round(x), round(y), round(r)) for x, y, r in zones))
        if self._steps is None or key != self._key or bot.time > self._until:
            self._key, self._until = key, bot.time + 10.0
            room = 0.625 + config.DODGE_MARGIN      # a stalker's radius
            home = bot.main_base_ramp.top_center if bot.townhalls.empty else bot.townhalls.closest_to(bot.start_location).position
            self._steps = steps_out(bot.game_info.pathing_grid.data_numpy.astype(bool), [(x, y, r + room) for x, y, r in zones],
                                    (int(home.x), int(home.y)))
        return self._steps
