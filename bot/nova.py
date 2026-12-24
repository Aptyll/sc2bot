"""Disruptors: roll a shot into the thickest clump, and keep the Disruptor itself behind everybody.

Measured in the 4.10 client (2026-12-24): the ball rolls 5.95 a second for 2.1 s, turns to wherever it is told at any moment, and
goes off only when its time is over. Then it hits everything on the ground, ours too, whose edge is within 1.5 of it: 145
damage and 55 more against shields, so a stalker, a zealot or a templar dies at once. The Disruptor stands still while its
ball rolls and has the next one after 21.4 s.

Real ladder fights against Protoss staged again, three Disruptors for the money of an immortal and a few archons and
stalkers: see research/pvp-army.md.

`Nova.step` runs after the army and overrules what that told a Disruptor with a shot ready, the way bot/dodge.py does. So
it also shoots while the army leaves a fight. `Nova.walk` is the Disruptor's place in the army.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Iterable
from typing import TYPE_CHECKING

import numpy as np
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

Spot = tuple[float, float]
# Not hurt by it, or not worth a shot.
IGNORE = {U.LARVA, U.EGG, U.BROODLING, U.LOCUSTMP, U.AUTOTURRET, U.MULE, U.DISRUPTORPHASED, U.ADEPTPHASESHIFT}
SUPPORT = {U.SENTRY, U.HIGHTEMPLAR, U.DISRUPTOR}
LOOPS = 22.4       # game loops per second


def worth(health: float, shield: float, full: float, cost: float) -> float:
    """Resources one hit destroys. A unit that dies stops shooting, one that is only hurt goes on: it counts for less."""
    hit = min(health + shield, config.NOVA_DAMAGE + min(config.NOVA_SHIELD_DAMAGE, shield))
    if hit >= health + shield:
        return cost
    return config.NOVA_HURT_SHARE * cost * hit / max(full, 1.0)


def gains(spots: np.ndarray, foes: np.ndarray, friends: np.ndarray, slack: float) -> np.ndarray:
    """What a shot destroys if it goes off at each of these spots, minus what it costs us (weighted up).

    foes, friends: rows of x, y, radius, worth. slack: how far they may still walk until then. Whoever stands that much
    outside of the blast counts for nothing, whoever is inside in full, in between it falls off evenly."""
    def total(units: np.ndarray, slack: float) -> np.ndarray:
        if not len(units):
            return np.zeros(len(spots))
        gap = np.hypot(spots[:, None, 0] - units[None, :, 0], spots[:, None, 1] - units[None, :, 1])
        share = np.clip(1.0 - (gap - units[None, :, 2] - config.NOVA_RADIUS) / max(slack, 1e-3), 0.0, 1.0)
        return (share * units[None, :, 3]).sum(axis=1)

    return total(foes, slack) - config.NOVA_FRIENDLY_WEIGHT * total(friends, max(slack, config.NOVA_FRIENDLY_MARGIN))


def best_spot(origin: Spot, reach: float, foes: np.ndarray, friends: np.ndarray, slack: float = 0.0) -> tuple[Spot, float] | None:
    """Best (spot, gain) that a ball at `origin` can still reach. Tries every enemy, the middle of close pairs, and the
    middle of everyone around each of them."""
    if not len(foes):
        return None
    far = np.hypot(foes[:, 0] - origin[0], foes[:, 1] - origin[1])
    near = foes[far <= reach + config.NOVA_RADIUS]
    if not len(near):
        return None
    if len(near) > config.NOVA_MOST_FOES:
        near = near[np.argsort(-near[:, 3])[:config.NOVA_MOST_FOES]]
    places = near[:, :2]
    apart = np.hypot(places[:, None, 0] - places[None, :, 0], places[:, None, 1] - places[None, :, 1])
    i, j = np.nonzero(np.triu(apart < 2 * config.NOVA_RADIUS + near[:, 2, None] + near[None, :, 2], 1))
    around = (apart < 2.6).astype(float)
    # In this order, so that of spots that are as good the one in the middle wins: they keep moving.
    spots = np.concatenate([around @ places / around.sum(axis=1)[:, None], (places[i] + places[j]) / 2, places])
    way = spots - np.array(origin)
    length = np.hypot(way[:, 0], way[:, 1])
    spots = np.array(origin) + way * np.minimum(1.0, reach / np.maximum(length, 1e-6))[:, None]
    gain = gains(spots, near, friends, slack)
    best = int(np.argmax(gain))
    return (float(spots[best, 0]), float(spots[best, 1])), float(gain[best])


def ahead(seconds: float) -> float:
    """How far to think ahead. Nobody walks straight on for two seconds in a fight."""
    return min(seconds, config.NOVA_THINK_AHEAD)


class Nova:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.shots = 0
        self._next: dict[int, float] = {}                       # Disruptor -> when it can shoot again
        self._still: dict[int, float] = {}                      # Disruptor -> until when its ball rolls
        self._balls: set[int] = set()
        self._was: dict[int, tuple[float, float, float]] = {}   # unit -> x, y, time
        self._speed: dict[int, tuple[float, float]] = {}

    # ------------------------------------------------------------------- who is where --
    def _watch(self, units: Iterable[Unit]) -> None:
        """The game does not say who walks where, so remember where everyone was."""
        now = self.bot.time
        was, self._was = self._was, {}
        speed, self._speed = self._speed, {}
        for u in units:
            x, y = u.position.x, u.position.y
            self._was[u.tag] = (x, y, now)
            before = was.get(u.tag)
            if before is None or not 0 < now - before[2] < 1.0:
                continue
            vx, vy = (x - before[0]) / (now - before[2]), (y - before[1]) / (now - before[2])
            ox, oy = speed.get(u.tag, (vx, vy))
            self._speed[u.tag] = ((ox + vx) / 2, (oy + vy) / 2)

    def _rows(self, units: Iterable[Unit], seconds: float) -> np.ndarray:
        """Where each of them will be in so many seconds if it goes on like now, and what hitting it is worth."""
        t = ahead(seconds)
        rows = []
        for u in units:
            cost = self.bot.calculate_unit_value(u.type_id)
            vx, vy = self._speed.get(u.tag, (0.0, 0.0))
            rows.append((u.position.x + vx * t, u.position.y + vy * t, u.radius,
                         worth(u.health, u.shield, u.health_max + u.shield_max, cost.minerals + cost.vespene)))
        return np.array(rows, float).reshape(-1, 4)

    @staticmethod
    def _dies(u: Unit, spot: Spot) -> bool:
        return (math.hypot(u.position.x - spot[0], u.position.y - spot[1]) <= config.NOVA_RADIUS + u.radius
                and worth(u.health, u.shield, 1.0, 1.0) == 1.0)

    # --------------------------------------------------------------------------- step --
    def step(self) -> None:
        bot = self.bot
        balls = bot.units(U.DISRUPTORPHASED)
        ours = bot.units(U.DISRUPTOR).ready
        if not balls and not ours:
            return
        foes = [e for e in bot.enemy_units
                if not e.is_flying and not e.is_snapshot and not e.is_hallucination and e.type_id not in IGNORE]
        friends = [u for u in bot.units if not u.is_flying and not u.is_hallucination and u.type_id is not U.DISRUPTORPHASED]
        self._watch(foes + friends)
        for ball in balls:
            if ball.tag not in self._balls:         # the order went through: from now on its Disruptor reloads
                self._balls.add(ball.tag)
                if ours:
                    owner = ours.closest_to(ball).tag
                    self._next[owner] = bot.time + config.NOVA_COOLDOWN
                    self._still[owner] = bot.time + config.NOVA_SECONDS
        taken: set[int] = set()                     # dies from a ball already: the next one goes elsewhere
        for ball in sorted(balls, key=lambda b: b.buff_duration_remain):
            self._steer(ball, foes, friends, taken)
        for d in ours:
            if bot.time >= self._next.get(d.tag, 0.0):
                self._shoot(d, foes, friends, taken)

    def _steer(self, ball: Unit, foes: list[Unit], friends: list[Unit], taken: set[int]) -> None:
        left = ball.buff_duration_remain / LOOPS
        origin = (ball.position.x, ball.position.y)
        ours = self._rows(friends, left)
        found = best_spot(origin, config.NOVA_SPEED * left + 0.3, self._rows([e for e in foes if e.tag not in taken], left), ours,
                          0.1 + config.NOVA_SLACK * left)
        if found is not None and found[1] > 0:
            ball.move(Point2(found[0]))
            taken.update(e.tag for e in foes if self._dies(e, found[0]))
        elif friends:                               # nobody left to hit: away from our own
            closest = min(friends, key=lambda u: u.distance_to(ball))
            ball.move(ball.position.towards(closest.position, -6))

    def _shoot(self, d: Unit, foes: list[Unit], friends: list[Unit], taken: set[int]) -> None:
        close = [e for e in foes if e.tag not in taken and e.distance_to(d) < config.NOVA_REACH + config.NOVA_RADIUS]
        if not close:
            return
        found = best_spot((d.position.x, d.position.y), config.NOVA_REACH, self._rows(close, 1.0),
                          self._rows([u for u in friends if u.distance_to(d) < config.NOVA_REACH + 4], 1.0))
        if found is None or found[1] < config.NOVA_MIN_GAIN or not self._open(d.position, Point2(found[0])):
            return
        d(AbilityId.EFFECT_PURIFICATIONNOVA, Point2(found[0]))
        self._next[d.tag] = self.bot.time + config.NOVA_ORDER_SECONDS      # again soon, unless its ball shows up
        taken.update(e.tag for e in close if self._dies(e, found[0]))
        self.shots += 1
        log.info("[%s] disruptor shot #%d at (%.0f, %.0f) worth %.0f", self.bot.time_formatted, self.shots, *found[0], found[1])

    def _open(self, a: Point2, b: Point2) -> bool:
        """The ball rolls on the ground: no shot across a cliff."""
        return all(self.bot.in_pathing_grid(a.towards(b, i)) for i in range(1, int(a.distance_to(b))))

    # -------------------------------------------------------------------- its place --
    def loaded(self, d: Unit) -> bool:
        return self.bot.time >= self._next.get(d.tag, 0.0) - config.NOVA_COMES_BACK

    def walk(self, d: Unit, army: Units, near: Units, target: Point2) -> None:
        """Behind the front unit: close enough to shoot while it is loaded, further back while it reloads."""
        if self.bot.time < self._still.get(d.tag, 0.0):
            return
        fighters = army.exclude_type(SUPPORT)
        if not fighters:
            d.move(self.bot.army.rally_point())
            return
        if near:
            foe = near.closest_to(fighters.center)
            front = fighters.closest_to(foe)
            back = config.NOVA_BEHIND if self.loaded(d) else config.NOVA_BEHIND_EMPTY
            d.move(front.position.towards(foe.position, -back))
            return
        # Marching: follow the middle of the group, never lead it.
        middle = fighters.closest_to(fighters.center)
        spot = middle.position.towards(target, -2) if middle.distance_to(target) > 2 else middle.position
        if d.distance_to(spot) > 1.5:
            d.move(spot)
