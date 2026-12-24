"""Nydus worms: shoot them before they open.

A worm comes up wherever a Zerg can see, in the middle of our main for example. 14.3 seconds later his whole army walks out of
it, one unit every 0.4 seconds. Measured in the 4.10 client (2026-12-24): it has all of its 300 hit points at once, 3 armor until it opens
and 1 after that. That is 27 seconds of shooting for one stalker, so five of them with six seconds left end the attack before it begins.

Nobody did that. In a practice game (`nydus` in tools/zerg_lab.py) the army stood 40 steps away and waited for something to come
out. The worm stayed for 80 seconds and we lost 31 probes.

`step` runs before the army gets its orders and sends the units that are there first, as many as it takes. `focus` runs after:
whoever stands next to an open worm shoots it before anything that came out of it.
"""

from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.unit import Unit

from bot import config
from bot.per_step import per_step
from bot.rush import on_its_way_to_build
from bot.shots import loaded
from bot.wall import nearest_walkable

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)

ROLE = "worm"               # in Army.detached
OPENS_AFTER = 14.3          # seconds
GAME_SPEED = 1.4
# Damage a second to it while it comes up, and once it is open.
DPS = {
    U.STALKER: (11.2, 12.7), U.ZEALOT: (11.6, 16.3), U.IMMORTAL: (45.2, 47.1), U.ARCHON: (25.6, 27.2), U.DARKTEMPLAR: (34.7, 36.4),
    U.ADEPT: (4.3, 5.6), U.SENTRY: (4.2, 7.0), U.COLOSSUS: (13.1, 16.8), U.VOIDRAY: (19.4, 25.0),
}
PROBE = (1.9, 3.7)

Helper = tuple[float, float, float]     # seconds until it shoots, damage a second before and after the worm opens


# ------------------------------------------------------------------ pure --
def dealt(helpers: list[Helper], left: float, by: float) -> float:
    """What they do to a worm that opens in `left` seconds, by second `by`."""
    return sum(before * max(0.0, min(by, left) - there) + after * max(0.0, by - max(left, there)) for there, before, after in helpers)


def dies_in(helpers: list[Helper], health: float, left: float, longest: float = 40.0) -> float:
    """Seconds until it is dead, inf if that takes longer than `longest`."""
    if dealt(helpers, left, longest) < health:
        return math.inf
    low, high = 0.0, longest
    while high - low > 0.1:
        middle = (low + high) / 2
        low, high = (low, middle) if dealt(helpers, left, middle) >= health else (middle, high)
    return high


def too_far(u: Unit, worm: Unit) -> float:
    """How many cells it is out of range, negative once it can shoot at the worm."""
    return u.distance_to(worm) - u.ground_range - u.radius - worm.radius


# ------------------------------------------------------------------- bot --
class Worms:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self.on = config.WORMS
        self._opens: dict[int, float] = {}      # worm -> when it opens
        self._way: dict[int, list[list[float]]] = {}    # worm -> how far every cell is on foot
        self._team: dict[int, set[int]] = {}    # worm -> our units on it
        self._probes: set[int] = set()

    @per_step
    def here(self) -> list[Unit]:
        """The worms at our bases that we know of, the one that opens first comes first."""
        ours, now = self.bot.structures, self.bot.time
        if not self.on or not ours:
            return []
        worms = [w for w in self.bot.enemy_structures(U.NYDUSCANAL) if ours.closest_distance_to(w) < config.WORM_NEAR]
        for w in worms:
            if w.is_visible or w.tag not in self._opens:
                self._opens[w.tag] = now + (0.0 if w.is_ready else (1.0 - w.build_progress) * OPENS_AFTER)
        return sorted(worms, key=lambda w: self._opens[w.tag])

    def step(self) -> None:
        worms = self.here()
        for tag in [t for t in self._team if t not in {w.tag for w in worms}]:
            log.info("[%s] worm: gone", self.bot.time_formatted)
            self._leave(tag)
        if not worms:
            self._let_probes_go()
            return
        for worm in worms:
            if worm.tag not in self._team:
                self._team[worm.tag] = set()
                self._way[worm.tag] = self.army.posts.ground.map.distance(worm.position)
            self._send(worm, self._opens[worm.tag] - self.bot.time)

    def _seconds(self, u: Unit, worm: Unit) -> float:
        """Until this unit shoots at it."""
        way = u.distance_to(worm)
        if not u.is_flying:
            on_foot, x, y = self._way[worm.tag], int(u.position.x), int(u.position.y)
            if math.isinf(on_foot[y][x]):       # it stands on a building or in a mineral line
                x, y = nearest_walkable(self.army.posts.ground.walk, (x, y), radius=4) or (x, y)
            way = max(way, on_foot[y][x])
        return max(0.0, way - u.ground_range - u.radius - worm.radius) / max(1.0, u.movement_speed * GAME_SPEED)

    def _send(self, worm: Unit, left: float) -> None:
        """As many as it takes to kill it before it opens. If that is too late for all of them, everyone who is close, and probes."""
        bot, army, team = self.bot, self.army, self._team[worm.tag]
        others = {t for w, tags in self._team.items() if w != worm.tag for t in tags}
        helpers = []
        for u in army.units():
            if u.type_id in DPS and u.is_ready and u.tag not in others and (
                    u.tag in team or left > 0 and army.detached.get(u.tag) in (None, "homeguard", "strike")):
                helpers.append((self._seconds(u, worm), u))
        helpers.sort(key=lambda h: (h[1].tag not in team, h[0]))        # those on their way stay on it
        sent: list[tuple[float, Unit]] = []
        for there, u in helpers:
            if u.tag not in team and dealt(self._sides(sent), left, left - config.WORM_SPARE) >= worm.health:
                break
            if u.tag in team or there < left + config.WORM_LATE:
                sent.append((there, u))
        until = dies_in(self._sides(sent), worm.health, left)
        crew = self._crew(worm, left, sent, until)
        if left <= 0 and until > config.WORM_SHOOT:                     # open, and too few of us: that is a fight for the whole army
            for tag in team:
                self._back(tag)
            team.clear()
            return
        if not team and sent:
            log.info("[%s] worm: opens at (%.0f, %.0f) in %.0f s, %d units and %d probes go, dead in %.0f s", bot.time_formatted,
                     worm.position.x, worm.position.y, left, len(sent), len(crew), until)
        for _, u in sent:
            team.add(u.tag)
            army.detached[u.tag] = ROLE
        self._shoot([u for _, u in sent], worm)

    def _shoot(self, group: list[Unit], worm: Unit) -> None:
        """The front ones walk on between two shots as long as others of the team are still behind them.

        The first stalker in range used to stop where it stood. That was a gap between a gateway and a geyser, 13 others could
        not get past it for 15 seconds, and 39 units came out of the worm.
        """
        team = self.army.units().tags_in(self._team.get(worm.tag, ()))
        queue = any(0 < too_far(u, worm) < config.WORM_QUEUE for u in team)
        for u in group:
            if (queue and not u.is_flying and not loaded(u) and too_far(u, worm) <= 0
                    and u.distance_to(worm) > u.radius + worm.radius + config.WORM_CLOSE):
                u.move(worm.position)
            else:
                u.attack(worm if worm.is_visible else worm.position)

    @staticmethod
    def _sides(sent: list[tuple[float, Unit]]) -> list[Helper]:
        return [(there, *DPS[u.type_id]) for there, u in sent]

    def _crew(self, worm: Unit, left: float, sent: list[tuple[float, Unit]], until: float) -> list[Unit]:
        """Probes, when the units alone are too late and probes make up for it."""
        bot = self.bot
        if until <= left + config.WORM_SPARE and not self._probes:
            return []
        free = [w for w in bot.workers if w.health + w.shield > config.WORM_PROBE_HP
                and (w.tag in self._probes or w.tag not in bot.reserved_workers and not on_its_way_to_build(w))]
        near = sorted(((self._seconds(w, worm), w) for w in free), key=lambda h: h[0])[:config.WORM_PROBES]
        together = dies_in(self._sides(sent) + [(there, *PROBE) for there, _ in near], worm.health, left)
        if together > left + config.WORM_SHOOT or together > until - 1.0:
            self._let_probes_go()
            return []
        crew = [w for _, w in near]
        for w in crew:
            if w.tag not in self._probes:
                self._probes.add(w.tag)
                bot.reserved_workers.add(w.tag)
            w.attack(worm)
        return crew

    def focus(self) -> None:
        """An open worm lets a unit out every 0.4 seconds. Ten stalkers next to it kill it in 2.4."""
        for worm in self.here():
            if self._opens[worm.tag] > self.bot.time or not worm.is_visible:
                continue
            close = [u for u in self.army.units() if u.type_id in DPS and too_far(u, worm) < config.WORM_REACH]
            if sum(DPS[u.type_id][1] for u in close) * config.WORM_SHOOT >= worm.health:
                self._shoot(close, worm)

    # ------------------------------------------------------------------ done --
    def _back(self, tag: int) -> None:
        if self.army.detached.get(tag) == ROLE:
            del self.army.detached[tag]

    def _leave(self, worm: int) -> None:
        for tag in self._team.pop(worm):
            self._back(tag)
        self._way.pop(worm, None)
        self._opens.pop(worm, None)

    def _let_probes_go(self) -> None:
        for w in self.bot.workers.tags_in(self._probes):
            w.stop()
        self.bot.reserved_workers -= self._probes
        self._probes.clear()
