"""Mutalisks that raid our bases: some Stalkers wait between the inner mineral lines and go only for them.

In a practice game against mutalisks flown the way a human flies them we lost 59 probes (research/against-zerg.md). A few hydralisks
came to another base at the same time, and everybody at home faced those. Squads that left for the mutalisks (bot/answer.py) walked
after them from base to base, 5 to 8 seconds behind: they fly 5.6 cells a second over every cliff, a Stalker walks 4.1 around them.

So these Stalkers don't run after them. They wait where the longest way to an inner mineral line is as short as possible, and
step up to the base the flock will reach first, except for bases where the army stands anyway. On the way they blink over the cliff
between two bases. Stalkers worth as much as the flock beat it, so it leaves or dies. Everybody else takes no notice of the mutalisks,
unless these fly with their ground army.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Sequence
from typing import TYPE_CHECKING

import numpy as np
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.flak import SHOOTERS
from bot.wall import Cell, nearest_walkable

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)

ROLE = "airwatch"           # in Army.detached
LINE = 4.0                  # the mineral line: this far from the nexus, towards the minerals
KEEP = 4.0                  # another base has to be this much closer to the flock before the watch turns round
LOOSE = 3.5                 # waiting: this close to the place is good enough
JUMP = 7.8                  # Blink reaches 8


# ------------------------------------------------------------------ pure --
def middle_of(fields: Sequence[np.ndarray]) -> Cell | None:
    """The cell with the shortest longest way. fields: the way from each mineral line to every cell, [y, x], inf where there is none."""
    longest = np.max(np.stack(fields), axis=0)
    y, x = np.unravel_index(int(np.argmin(longest)), longest.shape)
    return (int(x), int(y)) if math.isfinite(longest[y, x]) else None


def next_line(lines: Sequence[tuple[float, float]], flock: tuple[float, float], speed: tuple[float, float], last: int | None) -> int:
    """Index of the mineral line they are at in a moment. speed: cells a second. last: what this said before."""
    then = flock[0] + speed[0] * config.AIRWATCH_AHEAD, flock[1] + speed[1] * config.AIRWATCH_AHEAD
    return min(range(len(lines)), key=lambda i: math.dist(lines[i], then) - (KEEP if i == last else 0.0))


def team(worth: Sequence[float], flock: float, home: float) -> int:
    """How many of these Stalkers it takes, the first ones first: as much as the flock is worth, but not half of who is at home. None if
    that is too few to do anything: the army is out, and one Stalker alone would only be fed to them."""
    need, total, n = min(config.AIRWATCH_RATIO * flock, config.AIRWATCH_SHARE * home), 0.0, 0
    for w in worth:
        if total + 0.5 * w > need:
            break
        total += w
        n += 1
    return n if total >= config.AIRWATCH_LEAST * flock else 0


# ------------------------------------------------------------------- bot --
class AirWatch:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self.on = config.AIRWATCH
        self.prey: frozenset[int] = frozenset()      # the mutalisks nobody else has to care about
        self.formed = 0
        self._raided_at = -99.0                      # they were over one of our bases, without their ground army
        self._free_until = self._chosen_at = -99.0
        self._halls: tuple[int, ...] = ()
        self._lines: dict[int, Point2] = {}
        self._ways: dict[Point2, np.ndarray] = {}
        self._place: Point2 | None = None
        self._last: Point2 | None = None             # the mineral line we stepped up to
        self._held: frozenset[int] = frozenset()     # bases where enough others stand that can shoot up
        self._track: list[tuple[float, Point2]] = []

    def step(self, threats: Units) -> Units:
        """Orders for the watch. Returns the threats that are left for everybody else."""
        army, now = self.army, self.bot.time
        self.prey = frozenset()
        halls = self.bot.townhalls.ready
        flock = [e for e in self.bot.enemy_units.of_type(U.MUTALISK) if not e.is_hallucination]
        if not self.on or not halls:
            self._dismiss()
            return threats
        raid = [e for e in flock if halls.closest_distance_to(e) < config.AIRWATCH_NEAR]
        ground = [e for e in threats if not e.is_flying]
        if len(raid) >= config.AIRWATCH_FROM and not self._with_army(raid, ground):
            self._raided_at = now
        book = [s for s in self.bot.scouting.army_book.values() if s.type_id is U.MUTALISK]
        if now - self._raided_at > config.AIRWATCH_STAY or len(book) < config.AIRWATCH_FROM or now < self._free_until:
            self._dismiss()
            return threats
        if now - self._chosen_at >= 1.0 or raid and not self._watch():
            self._chosen_at = now
            worth = max(sum(s.value for s in book), army.value(flock))
            self._choose(halls, worth)
            shooters = [u for u in army.units() if u.type_id in SHOOTERS and army.detached.get(u.tag) in (None, "homeguard")]
            self._held = frozenset(h.tag for h in halls if config.AIRWATCH_HELD * worth
                                   <= army.value([u for u in shooters if u.distance_to(h) < config.AIRWATCH_REACH]))
        watch = self._watch()
        others = [u for u in army.units() if army.detached.get(u.tag) in (None, "homeguard")]
        front = self._front(ground)
        if front and army.value(others) < front * (config.AIRWATCH_FRONT_RAIDED if raid else config.AIRWATCH_FRONT):
            # Winning at the front comes first.
            self._free_until = now + 5.0
            self._dismiss()
            return threats
        if not watch:
            return threats
        with_army = bool(flock) and self._with_army(flock, ground)
        self._orders(watch, flock, [h for h in halls if with_army or h.tag not in self._held])
        if with_army or army.value(watch) < 0.8 * army.value(raid):
            return threats
        self.prey = frozenset(e.tag for e in flock)
        return threats.tags_not_in(self.prey)

    def _with_army(self, raid: list[Unit], ground: list[Unit]) -> bool:
        center = Point2.center([e.position for e in raid])
        near = [e for e in ground if e.distance_to(center) < 12]
        return self.army.value(near) > 0.5 * self.army.value(raid)

    def _front(self, ground: list[Unit]) -> float:
        """What the ground army at our bases is worth, with those we saw near it a moment ago."""
        if not ground:
            return 0.0
        center, now = Point2.center([e.position for e in ground]), self.bot.time
        known = {e.tag: e for e in ground}
        known.update({t: u for t, (u, at) in self.army._seen.items()
                      if now - at < config.ANSWER_BEHIND and not u.is_flying and u.distance_to(center) < config.ANSWER_NEAR})
        return self.army.value(list(known.values()))

    def _watch(self) -> Units:
        return self.army.units().filter(lambda u: self.army.detached.get(u.tag) == ROLE)

    def _dismiss(self) -> None:
        for tag in [t for t, r in self.army.detached.items() if r == ROLE]:
            del self.army.detached[tag]
        self._last = None

    def _choose(self, halls: Units, flock: float) -> None:
        army = self.army
        place = self._waiting_place(halls)
        if place is None:
            self._dismiss()
            return
        home = [u for u in army.units() if army.detached.get(u.tag) in (None, ROLE)]
        around = self._last or place
        stalkers = sorted((u for u in home if u.type_id == U.STALKER and (u.tag in army.detached or u.distance_to(around) < 50)),
                          key=lambda u: u.distance_to(around) - (15.0 if u.tag in army.detached else 0.0))
        had = len(self._watch())
        chosen = {u.tag for u in stalkers[:team([army.value([u]) for u in stalkers], flock, army.value(home))]}
        for u in stalkers:
            if u.tag in chosen:
                army.detached[u.tag] = ROLE
            else:
                army.detached.pop(u.tag, None)
        if chosen and not had:
            self.formed += 1
            log.info("[%s] air watch: %d stalkers wait for mutalisks (%.0f) at (%.0f, %.0f)", self.bot.time_formatted, len(chosen), flock, *place)

    def mined(self, nexus: Unit) -> bool:
        return bool(self.bot.mineral_field.closer_than(10, nexus))

    def line(self, nexus: Unit) -> Point2:
        """The middle of its mineral line."""
        if nexus.tag not in self._lines:
            minerals = self.bot.mineral_field.closer_than(10, nexus)
            self._lines[nexus.tag] = nexus.position.towards(minerals.center, LINE) if minerals else nexus.position
        return self._lines[nexus.tag]

    def _way(self, line: Point2) -> np.ndarray:
        """The walk from every cell to this mineral line."""
        if line not in self._ways:
            self._ways[line] = np.array(self.army.posts.ground.map.distance(line))
        return self._ways[line]

    def _waiting_place(self, halls: Units) -> Point2 | None:
        """Between the mineral lines where the army doesn't stand. That is at the two outermost bases once there are three."""
        outer = {b.tag for b in self.army.posts.outer()} if len(halls) > 2 else set()
        inner = [h for h in halls if h.tag not in outer and self.mined(h)]
        key = tuple(sorted(h.tag for h in inner))
        if key != self._halls:
            cell = middle_of([self._way(self.line(h)) for h in inner]) if inner else None
            self._halls, self._place = key, Point2((cell[0] + 0.5, cell[1] + 0.5)) if cell else None
        return self._place

    def _orders(self, watch: Units, flock: list[Unit], halls: list[Unit]) -> None:
        """halls: the bases to look after."""
        now, place = self.bot.time, self._place
        if not flock:
            if self._track and now - self._track[-1][0] > 3.0:
                self._last = None
            stand = self._last or place
        else:
            center = Point2.center([e.position for e in flock])
            self._track = [(t, p) for t, p in self._track if now - t < 1.0] + [(now, center)]
            (t0, p0), dt = self._track[0], now - self._track[0][0]
            speed = ((center.x - p0.x) / dt, (center.y - p0.y) / dt) if dt > 0.2 else (0.0, 0.0)
            lines = [self.line(h) for h in halls if self.mined(h)] or [place]
            last = lines.index(self._last) if self._last in lines else None
            stand = self._last = lines[next_line(lines, center, speed, last)]
            close = [e for e in flock if e.distance_to(stand) < config.AIRWATCH_REACH]
            if close:
                self._fight(watch, Units(close, self.bot), stand)
                return
            self._hurry(watch, stand)
            return
        for u in watch:
            if u.distance_to(stand) > LOOSE:
                u.attack(stand)

    def _hurry(self, watch: Units, stand: Point2) -> set[int]:
        """To the next base, with Blink where that saves a good part of the way: up or down the cliff between two bases. Who is on the way."""
        army, bot = self.army, self.bot
        blink = bot.already_pending_upgrade(UpgradeId.BLINKTECH) == 1
        gone = set()
        for u in watch:
            far = u.distance_to(stand)
            if far <= LOOSE:
                continue
            gone.add(u.tag)
            spot = self._shortcut(u.position, stand) if blink and far > JUMP and army.blink_ready(u) else None
            if spot is None:
                u.attack(stand)
                continue
            u(AbilityId.EFFECT_BLINK_STALKER, spot)
            u.attack(stand, queue=True)
            army._blink_ready[u.tag] = bot.time + config.BLINK_COOLDOWN
        return gone

    def _shortcut(self, at: Point2, stand: Point2) -> Point2 | None:
        """Where to blink to: the cell in reach with the shortest walk left, if that saves enough."""
        way, walk = self._way(stand), self.army.posts.ground.walk
        cell = nearest_walkable(walk, (int(at.x), int(at.y)), radius=2)
        if cell is None:
            return None
        best, left = None, float(way[cell[1], cell[0]]) - config.AIRWATCH_BLINK
        for k in range(24):
            p = Point2((at.x + JUMP * math.cos(k * math.pi / 12), at.y + JUMP * math.sin(k * math.pi / 12)))
            x, y = int(p.x), int(p.y)
            if 0 <= y < walk.shape[0] and 0 <= x < walk.shape[1] and walk[y, x] and way[y, x] < left:
                if self.bot.in_pathing_grid(p) and self.bot.is_visible(p):
                    best, left = p, float(way[y, x])
        return best

    def _fight(self, watch: Units, close: Units, stand: Point2) -> None:
        """Everybody gets in range. The army's own judge (bot/judge.py) counts whoever is within 30 cells: with their ground army at the
        next base it told 13 Stalkers to keep away from 11 mutalisks."""
        army, target = self.army, close.closest_to(stand).position
        others = army.enemy_fighters().filter(lambda e: not e.is_flying)
        near = [e for e in others if e.distance_to(target) < 14]
        if army.value(watch) < 0.8 * army.value([*close, *near]):
            army._micro(watch, target, self._place, name=ROLE)
            return
        away = self._hurry(watch.filter(lambda u: not close.closer_than(12, u) and not others.closer_than(9, u)), stand)
        blink = self.bot.already_pending_upgrade(UpgradeId.BLINKTECH) == 1
        army.engage.dive(watch, close, blink)
        army._each(watch.tags_not_in(away), lambda u: army._stalker(u, close.closer_than(12, u) or others.closer_than(9, u), target,
                                                                    self._place, blink, close_in=True), target)
