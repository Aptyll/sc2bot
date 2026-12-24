"""Burrowed lurkers. Without an observer the game never lists them, but it gives their place away twice:

- One that burrows in sight stays on the list until it is down, 1.3 s.
- Every attack shows its spines, a line of points 1 cell apart. The first is 1 cell from the lurker.

Before, an army of 20 stalkers walked in and out of the reach of 5 lurkers for 100 seconds and the base behind it died: once
their last hydralisk was dead nobody knew that there was an enemy. Now the bot remembers the places. An observer goes
there and stays, far enough away for what guards them (bot/army.py, `blind_spots`). Until it sees them everybody leaves their reach
by the closest side and stays out, unless what we can see there hurts us more. A strike has its own rule (bot/strike.py, `_blind`).

Staged, 4 lurkers and 6 hydralisks (2,100 resources) in the mineral line of our natural at 7:00, before our first observer: we
lost 9,400 before (one game), 1,100 and 1,350 with this (two games), and killed all of them.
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
    from sc2.unit import Unit
    from sc2.units import Units

    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

OBSERVERS = {U.OBSERVER, U.OBSERVERSIEGEMODE}
LURKER_RADIUS = 0.94


@dataclass
class Spot:
    position: Point2
    at: float                    # last time we knew it was there
    reach: float                 # how far its spines go
    listed: bool = False         # an observer shows it right now. Not while it digs: in a second it is gone and shoots


def origin(line: Sequence[tuple[float, float]]) -> tuple[float, float]:
    """Where the lurker sits that this line of spines comes from, the points in the game's order."""
    (x0, y0), (x1, y1) = line[0], line[1]
    return 2 * x0 - x1, 2 * y0 - y1


def steps_out(walk: np.ndarray, zones: list[tuple[float, float, float]], home: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    """Steps on foot from every cell [y, x] to the closest one outside all zones (x, y, radius), -1 where there is no way. First to
    the side from which our main can be reached without them, then to any side."""
    h, w = walk.shape
    ys, xs = np.mgrid[0:h, 0:w] + 0.5
    inside = np.zeros_like(walk, dtype=bool)
    for x, y, r in zones:
        inside |= np.hypot(xs - x, ys - y) < r
    safe = walk & ~inside
    beside = np.zeros_like(walk)        # only cells beside the zones matter
    for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
        beside |= np.roll(inside, step, axis)
    out = []
    for side in (safe & (bfs(safe, [home]) >= 0), safe):
        y, x = np.nonzero(side & beside)
        out.append(bfs(walk, list(zip(x.tolist(), y.tolist()))))
    return out[0], out[1]


def way(to_ours: np.ndarray, to_any: np.ndarray, cell: tuple[int, int]) -> np.ndarray:
    """Which of the two a unit in this cell should take. Our side, but not through the middle of them: beside 4 lurkers in our
    natural, stalkers on its outer edge walked 15 cells past all four to get to the side of our main."""
    x, y = cell
    return to_ours if 0 <= to_ours[y, x] <= to_any[y, x] + config.BURIED_DETOUR else to_any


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


def nests(places: list[tuple[float, float]]) -> list[int]:
    """Which of them sit together: the same number for all that are connected by gaps shorter than config.BURIED_NEST."""
    nest = list(range(len(places)))
    for i, a in enumerate(places):
        for j in range(i):
            if nest[i] != nest[j] and math.dist(a, places[j]) < config.BURIED_NEST:
                nest = [nest[j] if n == nest[i] else n for n in nest]
    return nest


class OutOfReach:
    """Keeps units out of circles (x, y, radius), and lets them fight from outside."""

    def __init__(self, bot: BulwarkBot, belt: float) -> None:
        self.bot = bot
        self.belt = belt            # who is this close to a circle doesn't walk in either
        self._steps: tuple[np.ndarray, np.ndarray] | None = None      # [y, x] steps on foot out of their reach, see steps_out
        self._key: tuple = ()
        self._until = -99.0

    def _out(self, u: Unit, zones: list[tuple[float, float, float]]) -> bool:
        """Further out. False if it is as far away as it needs to be: some cells beyond their reach. All of them stopped right
        at the edge, 20 units on three cells, and those behind them could not get out."""
        cell = int(u.position.x), int(u.position.y)
        steps = way(*self._steps_out(zones), cell)
        left = steps[cell[1], cell[0]]
        if left > 0:
            a, b = follow(steps, cell, config.BURIED_STEPS)
            u.move(Point2((a + 0.5, b + 0.5)))
        elif left < 0:
            u.move(self.bot.army.rally_point())
        return left != 0

    def _wait(self, u: Unit, seen: Units, zones: list[tuple[float, float, float]]) -> None:
        """Out of their reach, but close: shoot what is in range from here, or go for those who came out to us. The army's own
        order would lead it back in, half a step at every other look."""
        def safe(p: Point2) -> bool:
            return all(math.dist(p, (x, y)) > r + u.radius + config.DODGE_MARGIN for x, y, r in zones)

        def way_is_safe(to: Point2) -> bool:
            return all(safe(u.position.towards(to, step)) for step in range(1, int(u.distance_to(to)))) and safe(to)

        around = [e for e in seen.closer_than(self.belt + 9, u) if e.can_be_attacked]
        shots = [e for e in around if u.target_in_range(e)]
        came_out = [e for e in around if way_is_safe(e.position.towards(u.position, min(u.ground_range, u.distance_to(e))))]
        if shots:
            u.attack(min(shots, key=lambda e: e.health + e.shield))
        elif came_out:
            u.attack(min(came_out, key=u.distance_to))
        elif self._out(u, zones):
            pass
        elif any(e.target_in_range(u, 0.5) for e in around):
            x, y, _ = min(zones, key=lambda z: math.dist(u.position, z[:2]) - z[2])
            u.move(u.position.towards(Point2((x, y)), -2))
        else:
            u.hold_position()

    def _steps_out(self, zones: list[tuple[float, float, float]]) -> tuple[np.ndarray, np.ndarray]:
        """Three searches over the map, 12 ms: only when a lurker is new or gone, or after ten seconds of new buildings."""
        bot = self.bot
        key = tuple(sorted((round(x), round(y), round(r)) for x, y, r in zones))
        if self._steps is None or key != self._key or bot.time > self._until:
            self._key, self._until = key, bot.time + 10.0
            room = 0.625 + config.DODGE_MARGIN + self.belt - 1.0      # a stalker's radius, and past the edge
            home = bot.main_base_ramp.top_center if bot.townhalls.empty else bot.townhalls.closest_to(bot.start_location).position
            self._steps = steps_out(bot.game_info.pathing_grid.data_numpy.astype(bool), [(x, y, r + room) for x, y, r in zones],
                                    (int(home.x), int(home.y)))
        return self._steps


class Buried(OutOfReach):
    def __init__(self, bot: BulwarkBot) -> None:
        super().__init__(bot, config.BURIED_BELT)
        self.spots: dict[Hashable, Spot] = {}      # unit tag, or the place if we only ever saw its spines
        self._logged = -99.0

    def update(self) -> None:
        if not config.BURIED:
            return
        bot, now = self.bot, self.bot.time
        for s in self.spots.values():
            s.listed = False
        observers = bot.units.of_type(OBSERVERS)

        def looks_at(where: Point2) -> bool:
            return any(o.distance_to(where) < config.BURIED_SEEN for o in observers)

        for e in bot.enemy_units.of_type({U.LURKERMP, U.LURKERMPBURROWED}):
            if e.type_id is U.LURKERMP:
                self.spots.pop(e.tag, None)        # it walks again
                self._forget(e.position, 3.0)
            elif not e.is_hallucination:
                self._forget(e.position, 1.0, but=e.tag)
                self.spots[e.tag] = Spot(e.position, now, max(e.ground_range, config.BURIED_REACH),
                                         listed=e.is_revealed or looks_at(e.position))
        for effect in bot.state.effects:
            if effect.id is EffectId.LURKERMP and not effect.is_mine:
                line = [(p.x, p.y) for p in effect._proto.pos]      # python-sc2 makes a set of it, but the order matters
                if len(line) > 1:
                    self._spines(Point2(origin(line)), float(len(line)), now)
        for key, s in list(self.spots.items()):
            looked = not s.listed and now - s.at > 1.0 and looks_at(s.position)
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

    def places(self) -> list[tuple[Point2, float]]:
        """Every group of lurkers, shown or not: (middle, how far the outermost sits from it)."""
        at = [s.position for s in self.spots.values()]
        nest, out = nests(at), []
        for n in dict.fromkeys(nest):
            group = [p for p, m in zip(at, nest) if m == n]
            middle = Point2.center(group)
            out.append((middle, max(middle.distance_to(p) for p in group)))
        return out

    def hidden(self) -> list[Spot]:
        return [s for s in self.spots.values() if not s.listed]

    def step(self) -> None:
        """Overrules the orders of units in or beside the reach of lurkers they can't shoot. While what we can see does more
        damage there than the lurkers, everybody fights on. A strike has its own rule (Strike._blind).

        One answer for everyone beside the same lurkers. When each unit decided for itself, those that only one of four
        lurkers could reach went back in, and those in reach of all four stepped out: beside 4 lurkers and 6 hydralisks 20
        stalkers walked to and fro for 25 seconds, and died without a single shot. Those that are out stay out: the army still
        wants the hydralisks between the lurkers, and sent them back in at the next look."""
        hidden = self.hidden()
        if not hidden:
            return
        bot, army = self.bot, self.bot.army
        zones = [(s.position.x, s.position.y, s.reach + LURKER_RADIUS) for s in hidden]
        nest = nests([(x, y) for x, y, _ in zones])
        beside: dict[int, dict[int, tuple[Unit, float]]] = {}      # nest -> our units there, and how far they are out of its reach
        for u in army.units():
            if u.is_flying or army.detached.get(u.tag) == "strike":
                continue
            for n, (x, y, r) in zip(nest, zones):
                room = math.dist(u.position, (x, y)) - r - u.radius - config.DODGE_MARGIN
                if room < config.BURIED_BELT and room < beside.get(n, {}).get(u.tag, (u, math.inf))[1]:
                    beside.setdefault(n, {})[u.tag] = u, room
        seen = army.enemy_fighters()
        leaving: dict[int, Unit] = {}
        waiting: dict[int, Unit] = {}
        for n, ours in beside.items():
            reached = [u for u, room in ours.values() if room < 0] or [u for u, _ in ours.values()]
            others = {e.tag: e for u in reached for e in seen.closer_than(9, u)}.values()
            if sum(army._dps(e, min(reached, key=e.distance_to)) for e in others) <= nest.count(n) * config.BURIED_DPS:
                leaving |= {tag: u for tag, (u, room) in ours.items() if room < 0}
                waiting |= {tag: u for tag, (u, room) in ours.items() if room >= 0}
        for u in leaving.values():
            self._out(u, zones)
        for tag, u in waiting.items():
            if tag not in leaving:
                self._wait(u, seen, zones)
        gone = len(leaving)
        if gone and bot.time - self._logged > 15:
            self._logged = bot.time
            log.info("[%s] %d burrowed lurkers at (%.0f, %.0f), %d units step out of their reach until an observer is there (%d)",
                     bot.time_formatted, len(hidden), hidden[0].position.x, hidden[0].position.y, gone,
                     bot.units.of_type(OBSERVERS).amount)
