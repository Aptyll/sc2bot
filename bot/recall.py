"""Bring a group home at once: the recall of the Nexus.

Why this exists: a group that has to walk home comes too late or in pieces. Against yenniku (9:57, 2026-12-23) 11 units
at home fought 35 alone while the 18 of the strike needed 25 seconds to walk back; together we had more than they did.
And of the 25 times we turned round on the ladder on 2026-12-23, the 10 in lost games cost 78 units during the walk.

What it does, measured in the 4.10 client: 50 energy, from anywhere on the map. Every unit that touches the circle of
2.5 cells around the cast point (17 to 20 stalkers out of a clump of 30) stands beside that nexus 3.57 seconds later.
Whom it takes is settled at the cast: until then they may walk and shoot, they are taken wherever they are. One cast per
130 seconds for all our nexuses together. Probe production goes on.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Sequence
from typing import TYPE_CHECKING

import numpy as np
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.build_read import WORKERS
from bot.shots import loaded
from bot.strike import ROLE

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)
Pos = tuple[float, float]

ENERGY = 50
RADIUS = 2.45           # the unit's own radius comes on top; 2.5 in the game, a little less because units keep moving
DELAY = 3.57            # seconds from the cast until they stand at home
COOLDOWN = 130.0
REGAIN = 65.0           # seconds a nexus needs for 50 energy
SPEED = 4.13            # a Stalker, cells per second
DETOUR = 1.25           # walking distance against the straight line


def best_circle(points: list[Pos], reach: list[float], weight: list[float]) -> tuple[Pos, list[int]]:
    """The cast point that takes the most weight, and which units it takes. reach: how far each unit may be from it. A unit with
    a negative weight had better not be in it.

    Tries every unit and the middle between any two that fit into one circle."""
    p, r, w = np.array(points, float), np.array(reach, float), np.array(weight, float)
    gap = np.hypot(p[:, None, 0] - p[None, :, 0], p[:, None, 1] - p[None, :, 1])
    i, j = np.nonzero(np.triu(gap < r[:, None] + r[None, :], 1))
    spots = np.vstack([p, (p[i] + p[j]) / 2]) if len(i) else p
    inside = np.hypot(spots[:, None, 0] - p[None, :, 0], spots[:, None, 1] - p[None, :, 1]) <= r[None, :]
    k = int((inside @ w).argmax())
    return (float(spots[k][0]), float(spots[k][1])), [int(n) for n in np.nonzero(inside[k])[0]]


def saves_time(group_to_base: float, nexus_to_base: float) -> bool:
    """Are they where they are needed clearly sooner than on foot? Straight distances."""
    on_foot = group_to_base * DETOUR / SPEED
    recalled = DELAY + nexus_to_base * DETOUR / SPEED
    return recalled + config.RECALL_MIN_GAIN <= on_foot


class Recall:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self.on = config.RECALL
        self.times = 0
        self.brought = 0                                  # units, all casts together
        self._next = 0.0                                  # the cooldown is over then
        self._cast: tuple[float, int, float] | None = None     # (when, nexus, its energy before) until we know it worked
        self._away: set[int] = set()                      # units the running recall takes
        self._home_at = -99.0
        self._bunch: dict[str, tuple[float, float]] = {}  # group -> (since, last asked)

    # ---------------------------------------------------------------- energy --
    def ready(self) -> bool:
        """A group could be brought home right now."""
        return (self.on and self.bot.time >= max(config.RECALL_FROM, self._next)
                and any(n.energy >= ENERGY for n in self.bot.townhalls.ready))

    def reserve(self) -> set[int]:
        """Tags of the nexuses that keep their last 50 energy for this (Macro.chrono): the one where the army stands, later
        all of them. They bring a group to where they stand, so the closer to the attack the better. It costs each of them
        one chrono boost, once: above 50 they regain energy just as fast."""
        bases, now = self.bot.townhalls.ready, self.bot.time
        if not self.on or bases.amount < 2 or now < max(config.RECALL_KEEP_FROM, self._next - REGAIN):
            return set()
        if now >= config.RECALL_KEEP_ALL_FROM:
            return {n.tag for n in bases}
        return {bases.closest_to(self.army.rally_point()).tag}

    # ------------------------------------------------------------------ cast --
    def bring(self, name: str, group: Units, where: Point2, called: bool = False, need: float = math.inf,
              least: int = config.RECALL_MIN_UNITS, stay: Sequence[Unit] = ()) -> set[int]:
        """Call this every step while a group is on its way home to `where`. Returns the units it gives orders to itself:
        those that bunch up for a moment before the cast, and those already on their way.

        called: they are needed at home. Otherwise only a group with enemies at its heels is worth the energy.
        need: the value that must arrive for home to hold. If one cast brings that much, the others may walk.
        least: not for fewer units than this.
        stay: ours who fight on where they are. The cast takes everyone in its circle, so the group first walks clear of them."""
        now = self.bot.time
        if self._away:
            flying = group.tags_in(self._away)
            self._shoot_and_step_back(flying, where)
            return flying.tags
        if not self.ready() or group.amount < least:
            return set()
        nexus = self._nexus(where)
        far = group.filter(lambda u: saves_time(u.distance_to(where), nexus.distance_to(where)))
        if far.amount < least:
            return set()
        chased = self._chased(far)
        if not (called or chased):
            return set()
        units, others = list(far), [u for u in stay if far.closest_distance_to(u) < 2 * RADIUS + 1]
        weights = self._weights(units)
        spot, inside = best_circle([u.position for u in units + others], [RADIUS + u.radius for u in units + others],
                                   weights + [-self.army.value([u]) for u in others])
        along = [others[i - len(units)] for i in inside if i >= len(units)]
        inside = [i for i in inside if i < len(units)]
        if self.army.value(along) > config.RECALL_ALONG * self.army.value([units[i] for i in inside]):
            return set()
        since, asked = self._bunch.get(name, (now, now))
        since = now if now - asked > 2.0 else since
        self._bunch[name] = (since, now)
        patience = config.RECALL_BUNCH_SECONDS * (1.0 if chased else 2.0)
        full = len(inside) >= config.RECALL_FULL_SHARE * min(len(units), config.RECALL_FULL)
        # A group nobody follows is not torn apart: the first half would meet the enemy at home without the second.
        together = (chased or sum(weights[i] for i in inside) >= config.RECALL_TOGETHER * sum(weights)
                    or self.army.value([units[i] for i in inside]) >= need)
        if len(inside) >= least and together and (full or now - since >= patience):
            self._do(name, nexus, Point2(spot), [units[i] for i in inside], len(units))
            return set()
        if now - since > patience + 1.0:
            return set()      # they don't come together: walk, and cast if it happens to fit on the way
        closer = far.closer_than(8, Point2(spot))
        for u in closer:
            u.move(Point2(spot))
        return closer.tags

    def _do(self, name: str, nexus: Unit, spot: Point2, units: list[Unit], of: int) -> None:
        now = self.bot.time
        nexus(AbilityId.EFFECT_MASSRECALL_NEXUS, spot)
        self._cast = (now, nexus.tag, nexus.energy)
        self._next, self._home_at = now + COOLDOWN, now + DELAY
        self._away = {u.tag for u in units} | {u.tag for u in self.army.units() if u.distance_to(spot) < RADIUS + u.radius}
        self._bunch.pop(name, None)
        self.times += 1
        self.brought += len(units)
        log.info("[%s] recall: %d of %d units of the %s, value %.0f, from (%.0f, %.0f) to the nexus at (%.0f, %.0f), %.0f away",
                 self.bot.time_formatted, len(units), of, name, self.army.value(units), *spot, *nexus.position,
                 spot.distance_to(nexus))

    def step(self) -> None:
        """Every step: did the cast work, and have they arrived?"""
        now = self.bot.time
        if self._cast is not None and now - self._cast[0] > 0.4:
            when, tag, before = self._cast
            nexus = self.bot.townhalls.find_by_tag(tag)
            self._cast = None
            if nexus is None or nexus.energy > before - ENERGY / 2:
                log.info("[%s] recall failed, units walk", self.bot.time_formatted)
                self._away, self._next = set(), now + 5.0
                self.times -= 1
        if self._away and now > self._home_at + 0.2:
            # They are home: no longer on a strike, but part of the army there.
            for tag in self._away:
                if self.army.detached.get(tag) == ROLE:
                    del self.army.detached[tag]
            self._away = set()

    # --------------------------------------------------------------- choices --
    def _nexus(self, where: Point2) -> Unit:
        """The one with enough energy closest to where they are needed, not in the middle of the enemy if we can help it."""
        able = self.bot.townhalls.ready.filter(lambda n: n.energy >= ENERGY)
        fighters = self.army.enemy_fighters()
        return (able.filter(lambda n: not fighters.closer_than(9, n)) or able).closest_to(where)

    def _chased(self, group: Units) -> bool:
        """A real part of the enemy army is at them."""
        foes = [e for e in self.army.enemy_fighters() if e.type_id not in WORKERS and group.closest_distance_to(e) < 13]
        return self.army.value(foes) >= config.RECALL_CHASED * self.army.value(group)

    def _weights(self, units: list[Unit]) -> list[float]:
        """What a unit costs, half as much again for those in the fight: the others can still walk."""
        fighters = self.army.enemy_fighters()
        return [self.army.value([u]) * (1.5 if fighters.closer_than(8, u) else 1.0) for u in units]

    def _shoot_and_step_back(self, units: Units, base: Point2) -> None:
        enemies = self.army.enemy_fighters()
        for u in units:
            near = enemies.filter(lambda e, u=u: u.target_in_range(e)) if loaded(u) else None
            if near:
                u.attack(self.army._stalker_target(u, near) if u.type_id is U.STALKER
                         else min(near, key=lambda e: e.health + e.shield))
            elif u.distance_to(base) > 5:
                u.move(base)
