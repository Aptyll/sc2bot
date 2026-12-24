"""Step out of what is landing on us: storms, ravager shots, disruptor shots, nukes, blinding clouds.

Runs last in every step and overrules what the rest of the bot told those few units, so no other part has to know
about it. Units leave by the shortest way out that they can walk, and are back under normal control one step later.

- Storm: hurts everything that stays in it, for 2.4 s in the 4.10 client and 6 s since patch 5.0.15 (and wider: the
  game tells us the radius). Our own storms hurt us just as much.
- Ravager shot: lands 1.3 s after its spot shows up, on a small circle. A loaded unit fires first if there is time.
- Disruptor shot: a ball that rolls at us and hits everything around it. Stalkers blink, the rest runs.
- Banelings: probes run from them. They are faster than one without its upgrade, and kept mining until it was there:
  three Banelings killed 13 of 43 in a second. The army shoots them instead.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from sc2.ids.ability_id import AbilityId
from sc2.ids.effect_id import EffectId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId as Up
from sc2.position import Point2
from sc2.unit import Unit

from bot import config

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

STORM, BILE, NOVA, BANELING = "storm", "bile", "nova", "baneling"
# effect -> (name, radius when the game does not say, hurts whoever's it is)
EFFECTS = {
    EffectId.PSISTORMPERSISTENT: (STORM, 1.5, True),
    EffectId.RAVAGERCORROSIVEBILECP: (BILE, 0.5, False),
    EffectId.NUKEPERSISTENT: ("nuke", 8.0, True),
    EffectId.BLINDINGCLOUDCP: ("cloud", 2.0, False),
}
IMMOBILE = {U.OBSERVERSIEGEMODE, U.WARPPRISMPHASING, U.INTERCEPTOR, U.DISRUPTORPHASED, U.ADEPTPHASESHIFT}
DIRECTIONS = [(math.cos(2 * math.pi * i / 24), math.sin(2 * math.pi * i / 24)) for i in range(24)]


@dataclass(frozen=True)
class Danger:
    x: float
    y: float
    radius: float
    kind: str = STORM
    age: float = 0.0        # seconds since we first saw it

    def depth(self, x: float, y: float, size: float) -> float:
        """How deep a unit of this size stands in it. Below 0: it stands clear by that much."""
        return self.radius + size - math.hypot(x - self.x, y - self.y)


def has_time(age: float, depth: float, speed: float) -> bool:
    """Can a unit still fire and then walk out before this ravager shot lands?"""
    return config.BILE_SECONDS - age > depth / max(speed, 0.1) + config.DODGE_SHOT_SECONDS


def way_out(x: float, y: float, size: float, dangers: Iterable[Danger], walkable: Callable[[float, float], bool],
            foes: Iterable[tuple[float, float]] = ()) -> tuple[float, float] | None:
    """The closest spot clear of every danger that can be walked to in a straight line. Of two that are about as close,
    the one further from the enemy."""
    dangers, foes = list(dangers), list(foes)
    best = None
    for dx, dy in DIRECTIONS:
        length = 0.0
        while length < config.DODGE_MAX_WALK:
            length += 0.5
            px, py = x + dx * length, y + dy * length
            if not walkable(px, py):
                break
            if all(d.depth(px, py, size) < -config.DODGE_MARGIN for d in dangers):
                near = min((math.hypot(px - fx, py - fy) for fx, fy in foes), default=0.0)
                cost = length - 0.15 * min(near, 10.0)
                if best is None or cost < best[0]:
                    best = (cost, px, py)
                break
    return None if best is None else (best[1], best[2])


def run_from(x: float, y: float, balls: Iterable[Danger], walkable: Callable[[float, float], bool]) -> tuple[float, float] | None:
    """Three cells further on, where the closest of these is furthest away, and not past one of them on the way there."""
    balls = list(balls)
    best = None
    for dx, dy in DIRECTIONS:
        way = [(x + k * dx, y + k * dy) for k in (1.0, 2.0, 3.0)]
        if not all(walkable(*p) for p in way):
            continue
        room = [min(math.hypot(px - b.x, py - b.y) for b in balls) for px, py in way]
        score = room[-1] + min(room)
        if best is None or score > best[0]:
            best = (score, *way[-1])
    return None if best is None else best[1:]


class Dodge:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.dodged: dict[str, int] = {}                    # kind -> units sent out of one, for the logs
        self._first: dict[tuple[str, float, float], float] = {}
        self._counted: dict[int, float] = {}
        self._logged = -99.0

    def step(self) -> None:
        if not config.DODGE:
            return
        dangers = self._dangers()
        if not dangers:
            return
        bot = self.bot
        foes = [(e.position.x, e.position.y) for e in bot.enemy_units if e.can_attack]
        for u in bot.units:
            if not u.is_ready or u.type_id in IMMOBILE or u.is_hallucination or self._busy(u):
                continue
            x, y = u.position.x, u.position.y
            size = u.radius
            close = [d for d in dangers if self._concerns(d, u) and d.depth(x, y, size) > -8]
            hit = [d for d in close if d.depth(x, y, size) > -config.DODGE_REACH.get(d.kind, config.DODGE_MARGIN)]
            if not hit or self._shoot_first(u, hit):
                continue
            worst = max(hit, key=lambda d: d.depth(x, y, size))
            if worst.kind == NOVA:
                spot = self._run_from(u, worst)
            elif worst.kind == BANELING:
                spot = run_from(x, y, close, self._walkable)
            else:
                walkable = (lambda *_: True) if u.is_flying else self._walkable
                near = [f for f in foes if math.hypot(f[0] - x, f[1] - y) < 12]
                spot = way_out(x, y, size, close, walkable, near)
            if spot is None:
                continue
            if worst.kind == NOVA and self._blink(u, worst):
                pass
            else:
                u.move(Point2(spot))
            self._count(u, worst)

    # ------------------------------------------------------------- what is coming --
    def _dangers(self) -> list[Danger]:
        bot, now = self.bot, self.bot.time
        found = []
        for e in bot.state.effects:
            known = EFFECTS.get(e.id)
            if known is None or (e.is_mine and not known[2]):
                continue
            for p in e.positions:
                found.append((known[0], p.x, p.y, e.radius or known[1]))
        for ball in bot.enemy_units(U.DISRUPTORPHASED):
            found.append((NOVA, ball.position.x, ball.position.y, config.NOVA_RADIUS))
        if config.DODGE_BANELINGS and bot.townhalls:
            for b in bot.enemy_units(U.BANELING):
                if bot.townhalls.closest_distance_to(b) < config.BANELING_NEAR:
                    found.append((BANELING, b.position.x, b.position.y, config.BANELING_RADIUS))
        self._first = {k: self._first.get(k, now) for k in ((n, round(x, 1), round(y, 1)) for n, x, y, _ in found)}
        return [Danger(x, y, r, n, now - self._first[n, round(x, 1), round(y, 1)]) for n, x, y, r in found]

    @staticmethod
    def _concerns(d: Danger, u: Unit) -> bool:
        if d.kind == BANELING:
            return u.type_id is U.PROBE
        return d.kind != NOVA or not u.is_flying

    # ---------------------------------------------------------------- what we do --
    def _busy(self, u: Unit) -> bool:
        """Casting or merging: a new order would cancel it."""
        templar = self.bot.templar
        return self.bot.time < max(templar._cast_until.get(u.tag, 0), templar._merging.get(u.tag, 0))

    def _shoot_first(self, u: Unit, hit: list[Danger]) -> bool:
        """At the edge, or with time left before it lands: a loaded weapon goes off first."""
        if u.weapon_cooldown > 0 or not u.can_attack or any(d.kind == BANELING for d in hit):
            return False
        for d in hit:
            depth = d.depth(u.position.x, u.position.y, u.radius)
            if depth > 0 and not (d.kind == BILE and has_time(d.age, depth, u.real_speed)):
                return False
        return any(e.can_be_attacked and u.target_in_range(e) for e in self.bot.enemy_units.closer_than(10, u))

    def _run_from(self, u: Unit, ball: Danger) -> tuple[float, float] | None:
        """Away from the ball, as straight as the ground allows."""
        x, y = u.position.x, u.position.y
        away = math.atan2(y - ball.y, x - ball.x)
        for turn in (0, 0.5, -0.5, 1.0, -1.0, 1.5, -1.5):
            px, py = x + 3 * math.cos(away + turn), y + 3 * math.sin(away + turn)
            if self._walkable(px, py):
                return px, py
        return None

    def _blink(self, u: Unit, ball: Danger) -> bool:
        army = self.bot.army
        if (u.type_id is not U.STALKER or Up.BLINKTECH not in self.bot.state.upgrades or not army.blink_ready(u)
                or ball.depth(u.position.x, u.position.y, u.radius) < -1.0):
            return False
        x, y = u.position.x, u.position.y
        far = max(math.hypot(x - ball.x, y - ball.y), 0.1)
        for turn in (0, 0.6, -0.6, 1.2, -1.2):
            angle = math.atan2((y - ball.y) / far, (x - ball.x) / far) + turn
            px, py = x + config.BLINK_RANGE * math.cos(angle), y + config.BLINK_RANGE * math.sin(angle)
            if self._walkable(px, py):
                u(AbilityId.EFFECT_BLINK_STALKER, Point2((px, py)))
                army._blink_ready[u.tag] = self.bot.time + config.BLINK_COOLDOWN
                return True
        return False

    def _walkable(self, x: float, y: float) -> bool:
        p = Point2((x, y))
        return self.bot.in_map_bounds(p) and self.bot.in_pathing_grid(p)

    def _count(self, u: Unit, d: Danger) -> None:
        now = self.bot.time
        if now - self._counted.get(u.tag, -99.0) > 3:
            self.dodged[d.kind] = self.dodged.get(d.kind, 0) + 1
        self._counted[u.tag] = now
        if now - self._logged > 20:
            self._logged = now
            log.info("[%s] stepping out of a %s at (%.0f, %.0f), so far %s", self.bot.time_formatted, d.kind, d.x, d.y,
                     self.dodged)
