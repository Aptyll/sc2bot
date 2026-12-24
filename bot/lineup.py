"""Meet an army that comes to our bases in a wide arc, not in a column.

When an army was close, everybody without an enemy near got the same target, the enemy closest to us. 35 units ran at one
Marine and arrived one behind the other. In six recorded pushes of a practice Terran who fights like a person, 50 of his
units shot in the first five seconds and 0 to 7 of ours: 1,300 to 1,500 lost for 250 killed.

So while their army is on its way and nobody can shoot yet, ours takes its places around the spot where they will be:
Zealots and Archons in front, Stalkers and Immortals in two rows, Sentries between them so that Guardian Shield covers the
front row, Colossi and Templar behind. Everybody stays there and shoots what comes in range. It is over when enough of us
have somebody in reach, when they hit us from further away than we can answer, when a base is hit, or when they don't come.
Then the usual orders of bot/army.py (`_micro`) take over.

The functions at the top are plain geometry, so they are unit tested.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING

import numpy as np
from sc2.data import Race
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units
from scipy.optimize import linear_sum_assignment

from bot import config
from bot.engage import SIEGE
from bot.shots import loaded

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)

Pos = tuple[float, float]
Free = Callable[[float, float], bool]

FRONT = {U.ZEALOT, U.ARCHON, U.DARKTEMPLAR}
ROWS = {U.STALKER, U.IMMORTAL, U.ADEPT}
SHOOTERS = ROWS | {U.COLOSSUS}
SPREAD_MOST = 6.0       # the arc is made for a group with this radius at most, a longer one comes in a column


def arc_places(focus: Pos, middle: Pos, n: int, spacing: float, widest: float, free: Free, taken: Sequence[Pos] = ()) -> list[Pos]:
    """n places on arcs around `focus`, `spacing` apart: the first row goes through `middle`, from there to both sides until
    `widest` degrees, and the next row stands behind it. free: can somebody stand there? taken: places others have."""
    radius = math.dist(focus, middle)
    if radius < 1.0 or n <= 0:
        return []
    base = math.atan2(middle[1] - focus[1], middle[0] - focus[0])
    out: list[Pos] = []
    for row in range(config.LINE_UP_ROWS):
        r = radius + row * spacing
        turn = spacing / r
        most = int(math.radians(widest) / turn)
        for k in range(2 * most + 1):
            a = base + (k + 1) // 2 * (turn if k % 2 else -turn) + (turn / 2 if row % 2 else 0.0)
            p = focus[0] + r * math.cos(a), focus[1] + r * math.sin(a)
            if free(*p) and all(math.dist(p, t) >= 0.7 * spacing for t in taken):
                out.append(p)
                if len(out) == n:
                    return out
    return out


def gaps(ours: np.ndarray, theirs: np.ndarray) -> np.ndarray:
    """How far each of ours is from the closest of theirs."""
    return np.hypot(ours[:, None, 0] - theirs[None, :, 0], ours[:, None, 1] - theirs[None, :, 1]).min(axis=1)


def _xy(units: Sequence[Unit]) -> np.ndarray:
    return np.array([(u.position.x, u.position.y) for u in units], dtype=float).reshape(-1, 2)


class LineUp:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self.on = config.LINE_UP
        self.count = 0
        self.middle: Point2 | None = None       # of our front row, None: we are not lined up
        self._places: dict[int, Point2] = {}
        self._planned_at = -99.0
        self._since = -99.0                     # when it began
        self._near_at = -99.0                   # when an army was this close last...
        self._over = False                      # ...and we are done with lining up against it
        self._hit_at: float | None = None
        self._health = 0.0
        self._came: list[tuple[float, float]] = []      # (time, distance) of the last two seconds

    def run(self, army: Units) -> bool:
        """Gives everybody in the army an order. False: nothing to line up against, or not any more."""
        if (self.on and self.bot.time >= config.LINE_UP_FROM and self.bot.macro.enemy_race() is Race.Terran
                and self._stands(army)):
            return True
        self.middle, self._places = None, {}
        return False

    def _stands(self, army: Units) -> bool:
        bot, now = self.bot, self.bot.time
        if army.amount < config.LINE_UP_UNITS or not bot.townhalls:
            return False
        body = self.army._body(army)
        center = Point2.center([u.position for u in body])
        foes = [e for e in self.army._enemies_around(center, config.LINE_UP_SEEN, memory=4.0) if not e.is_flying and not e.is_structure]
        if not foes or not self._is_an_army(foes, army):
            return False
        here, there = _xy(body), _xy(foes)
        away = gaps(there, here)
        gap, first = float(away.min()), foes[int(away.argmin())].position
        if gap > config.LINE_UP_FAR:
            return False
        if now - self._near_at > config.LINE_UP_AGAIN:
            self._over, self._hit_at, self._since, self._health, self._came = False, None, now, 0.0, []
        self._near_at = now
        if self._over:
            return False
        siege = any(e.type_id in SIEGE and d < 16 for e, d in zip(foes, away))
        why = self._why_over(army, body, there, gap, first, siege)
        if why is not None:
            self._over = True
            if self.middle is not None:
                log.info("[%s] line up: over, %s", bot.time_formatted, why)
            return False
        if self.middle is None:
            self.count += 1
        if self.middle is None or now - self._planned_at >= config.LINE_UP_EVERY or any(u.tag not in self._places for u in army):
            self._planned_at = now
            self._plan(army, center, [e.position for e in foes if e.position.distance_to(first) < 9], gap)
        self._order(army)
        return True

    def _is_an_army(self, foes: list[Unit], army: Units) -> bool:
        """A raid is no reason, and against those that fight hand to hand everybody close together is better."""
        value = self.army.value(foes)
        far = self.army.value([e for e in foes if e.ground_range >= 4])
        return value >= max(config.LINE_UP_VALUE, config.LINE_UP_SHARE * self.army.value(army)) and far >= 0.5 * value

    def _why_over(self, army: Units, body: list[Unit], there: np.ndarray, gap: float, first: Point2, siege: bool) -> str | None:
        bot, now = self.bot, self.bot.time
        if bot.townhalls.closest_distance_to(first) < config.LINE_UP_BASE or bot.workers.closer_than(6.0, first):
            return "a base is hit"
        if siege:
            return "they shoot from too far away to wait for them"
        shooters = [u for u in body if u.type_id in SHOOTERS]
        if shooters:
            reach = np.array([u.ground_range + u.radius + 0.4 for u in shooters])
            if (gaps(_xy(shooters), there) < reach + 0.5).mean() >= config.LINE_UP_IN_REACH:
                return "they are in reach"
        health = sum(u.health + u.shield for u in army)
        if self._hit_at is None and gap < 14 and health < self._health - 20:
            self._hit_at = now
        self._health = health
        if self._hit_at is not None and now - self._hit_at > config.LINE_UP_HIT:
            return "they hit us"
        self._came = [c for c in self._came if now - c[0] < 2.0] + [(now, gap)]
        if now - self._since > config.LINE_UP_WAIT and self._came[0][1] - gap <= 0.5 * (now - self._came[0][0]):
            return "they don't come"
        return None

    def _plan(self, army: Units, center: Point2, group: list[Point2], gap: float) -> None:
        bot = self.bot
        them = Point2.center(group)
        if self.middle is None:
            self.middle = self._middle(center, them, gap)
            log.info("[%s] line up at (%.0f, %.0f) against an army at (%.0f, %.0f), %.0f away", bot.time_formatted,
                     *self.middle, *them, gap)
        middle = self.middle
        spread = min(SPREAD_MOST, sum(p.distance_to(them) for p in group) / len(group))
        focus = middle.towards(them, config.LINE_UP_RANGE + spread)
        height = bot.get_terrain_z_height(middle)

        def free(x: float, y: float) -> bool:
            p = Point2((x, y))
            return bot.in_map_bounds(p) and bot.in_pathing_grid(p) and abs(bot.get_terrain_z_height(p) - height) < 1.0

        kinds: dict[str, list[Unit]] = {"front": [], "rows": [], "sentries": [], "behind": []}
        for u in army:
            kind = ("front" if u.type_id in FRONT else "rows" if u.type_id in ROWS else "sentries" if u.type_id is U.SENTRY
                    else "behind")
            kinds[kind].append(u)
        gap_ = config.LINE_UP_SPACING
        wide = config.LINE_UP_ANGLE
        behind = middle.towards(them, -gap_)
        sentries = arc_places(focus, behind, len(kinds["sentries"]), config.LINE_UP_SENTRIES, wide, free)
        rows = arc_places(focus, middle, len(kinds["rows"]), gap_, wide, free, sentries)
        deep = max((math.dist(p, focus) for p in rows), default=middle.distance_to(focus)) - middle.distance_to(focus)
        self._places = {}
        self._give(kinds["front"], arc_places(focus, middle.towards(them, 1.5), len(kinds["front"]), 1.2, wide, free))
        self._give(kinds["sentries"], sentries)
        self._give(kinds["rows"], rows)
        self._give(kinds["behind"], arc_places(focus, middle.towards(them, -deep - 1.6), len(kinds["behind"]), 2.5, wide, free))
        for u in army:
            self._places.setdefault(u.tag, behind)      # more units than places

    def _middle(self, center: Point2, them: Point2, gap: float) -> Point2:
        """Where the front row stands: in front of the base they come for if we get there before them, else where we are."""
        hall = self.bot.townhalls.closest_to(them).position
        if center.distance_to(hall) > 14 and center.distance_to(them) > hall.distance_to(them):
            goal = hall.towards(them, 7.0)
            walk = min(center.distance_to(goal), max(0.0, 0.7 * (gap - 6.0)))
            return center.towards(goal, walk)
        return center.towards(them, 2.5)

    def _give(self, units: list[Unit], places: list[Pos]) -> None:
        """Everybody gets one so that all of them together walk the least."""
        if not units or not places:
            return
        away = _xy(units)[:, None] - np.array(places)[None]
        for i, k in zip(*linear_sum_assignment((away ** 2).sum(axis=2))):
            self._places[units[i].tag] = Point2(places[k])

    def _order(self, army: Units) -> None:
        a, bot = self.army, self.bot
        enemies = a.enemy_fighters().filter(lambda e: e.can_be_attacked)
        fighters = army.exclude_type(U.SENTRY)
        for u in army:
            near = enemies.closer_than(13, u)
            place = self._places[u.tag]
            if near:
                if u.type_id is U.SENTRY and a.cast_shield(u, army, fighters, near):
                    continue
                if u.type_id is U.HIGHTEMPLAR:
                    bot.templar.templar(u, army, near, place)
                    continue
                if u.type_id in FRONT:
                    close = near.filter(lambda e: not e.is_flying and u.distance_to(e) < 3.5)
                    if close:
                        u.attack(close.closest_to(u))
                        continue
                elif u.type_id in SHOOTERS and loaded(u):
                    in_range = near.filter(lambda e, u=u: u.target_in_range(e))
                    if in_range:
                        a.shoot(u, in_range, near)
                        continue
            if u.distance_to(place) > 0.8:
                u.move(place)
