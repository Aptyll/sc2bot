"""An enemy building or worker on the spot of our second nexus: probes clear it.

A good player who scouts with a worker puts a pylon there for 100 minerals, or an engineering bay, or just leaves the worker standing on
the spot, and no nexus can be placed. Our units tear such a building down once they are 14 supply, and with their pylon beside us the
build read said "proxy", which forbids the second base. So a pylon of 0:56 held our nexus back from 1:14 to 3:41: 42 probes instead of 61
at 6:00. An SCV that just stood there held it back for more than two minutes.

Every second without that nexus costs us about ten minerals. Eight probes kill a pylon in 12 seconds, three kill a worker in four.
They leave it alone when an enemy that can fight is near, or a finished cannon, bunker or spine crawler: bot/rush.py takes over.
In a cannon rush bot/cannon_watch.py goes for all buildings beside us. The worker that places them runs around there all the time, so it
only matters once nothing but it is in the way of a nexus that we can pay for.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import TYPE_CHECKING

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit

from bot import config

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

WORKERS = {U.PROBE, U.SCV, U.DRONE}
HALF_NEXUS = 2.5
BESIDE = 5.0                # from the middle of the nexus: they are not in its way there
PROBE_DAMAGE = 5.0
PROBE_HIT_EVERY = 1.07      # seconds


# ------------------------------------------------------------------ pure --
def overlaps(spot: Point2, at: Point2, half: float) -> bool:
    """Is something of this half width in the way of a nexus on that spot?"""
    return abs(at.x - spot.x) < HALF_NEXUS + half and abs(at.y - spot.y) < HALF_NEXUS + half


def seconds_to_kill(probes: int, hits: float, grows: float = 0.0, unfinished: float = 0.0) -> float:
    """hits: of a probe. grows: hits per second that it gains until it is finished, in so many seconds."""
    rate = probes / PROBE_HIT_EVERY
    if rate > grows and hits / (rate - grows) <= unfinished:
        return hits / (rate - grows)
    return (hits + grows * unfinished) / rate


def team_size(free: int, hits: float, grows: float = 0.0, unfinished: float = 0.0) -> int:
    """The number of probes that costs us least: more of them don't mine on the way there and back, fewer take longer. 0: not worth it."""
    def cost(n: int) -> float:
        fight = seconds_to_kill(n, hits, grows, unfinished)
        return n * (config.UNBLOCK_WALK + fight) + config.UNBLOCK_NEXUS_SECOND * fight

    best = min(range(1, free + 1), key=cost, default=0)
    return best if best and seconds_to_kill(best, hits, grows, unfinished) <= config.UNBLOCK_LONGEST else 0


# ------------------------------------------------------------------- bot --
class Unblock:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.times = 0                              # for the match tags
        self.team: set[int] = set()                 # the probes that clear the spot
        self.soon = False                           # the spot is free in a moment: the money stays for the nexus
        self.clearing = False                       # something stands there
        self._open = False                          # we still want a nexus there, and nobody dangerous is near
        self._hopeless = False                      # it would take the probes too long
        self._cannon_rush = False                   # what stands there is not ours to kill
        self._buildings: list[Unit] = []
        self._worker: Unit | None = None            # it stands on the spot
        self._worker_since: float | None = None
        self._stay = 0.0                            # seconds they stay when nothing is on the spot any more
        self._last_need = -99.0

    @property
    def just_cleared(self) -> bool:
        """The spot is being cleared, or was a moment ago."""
        return self.bot.time - self._last_need < config.UNBLOCK_NEXUS_FIRST

    def handles(self, where: Point2) -> bool:
        """Is a building there a matter for our probes? Then it is no proxy (Scouting.snapshot), and the nexus stays wanted."""
        return self._open and not self._hopeless and not self._cannon_rush and where.distance_to(self.bot.natural) < 2 * HALF_NEXUS

    def look(self) -> None:
        """What is on the spot? Before the build read, which would call a pylon there a proxy."""
        bot, spot = self.bot, self.bot.natural
        cannons = bot.army.rush.cannons
        self._cannon_rush = cannons.rushed
        if self._cannon_rush and self._buildings:
            self._send_back()                       # before the army moves: cannon_watch takes the closest probes, and that is them
        self._buildings, self._worker, self.soon, self.clearing, self._open = [], None, False, False, False
        self._open = (config.UNBLOCK and spot is not None and bool(bot.townhalls) and bot.time < config.UNBLOCK_UNTIL
                      and bot.townhalls.closest_distance_to(spot) > 2 * HALF_NEXUS and not self._too_dangerous(spot))
        if not self._open:
            return
        if not self._cannon_rush:
            self._buildings = [s for s in bot.enemy_structures if not s.is_flying and overlaps(spot, s.position, s.footprint_radius or 1.0)]
        if not self._cannon_rush or cannons.goal is None and bot.macro.saving_for is U.NEXUS and bot.can_afford(U.NEXUS):
            self._worker = self._standing(spot)
        self.clearing = bool(self._buildings or self._worker)

    def _too_dangerous(self, spot: Point2) -> bool:
        army = self.bot.army
        return (army.rush.grouped or army.rush.covered(spot)
                or any(e.type_id not in WORKERS and e.position.distance_to(spot) < config.UNBLOCK_CLEAR for e in army.enemy_fighters()))

    def _standing(self, spot: Point2) -> Unit | None:
        """An enemy worker that stays on the spot while we want to build there. One that walks across is gone in a second."""
        on_it = [w for w in self.bot.enemy_units.of_type(WORKERS) if overlaps(spot, w.position, w.radius)]
        if not on_it or self.bot.time < config.UNBLOCK_WORKER_FROM:
            self._worker_since = None
            return None
        if self._worker_since is None:
            self._worker_since = self.bot.time
        return on_it[0] if self.bot.time - self._worker_since >= config.UNBLOCK_WORKER_STAYS else None

    def step(self) -> None:
        """Who goes, and what each of them hits. After the army, so that units near the spot help."""
        bot = self.bot
        if self.clearing:
            self._last_need = bot.time
            self._stay = 0.0 if self._buildings else config.UNBLOCK_LINGER     # a worker that stepped aside comes back
        elif not self._open or bot.time - self._last_need > self._stay:
            self._send_back()
            return
        team = bot.workers.tags_in(self.team)
        self.team = team.tags
        if self.clearing:
            need, seconds = self._needed(len(team))
            self._hopeless = need == 0
            if need > len(team):
                self._send(need - len(team))
                team = bot.workers.tags_in(self.team)
            self.soon = bool(team) and seconds < config.UNBLOCK_SAVE
        self._orders(team)

    def _hits(self) -> tuple[float, float, float]:
        """Hits of a probe until all of them are gone, hits per second that they still gain, and for how many seconds."""
        hits = grows = unfinished = 0.0
        for s in self._buildings:
            damage = PROBE_DAMAGE - s.armor
            full = s.health_max / damage + s.shield_max / PROBE_DAMAGE
            hits += s.health / damage + s.shield / PROBE_DAMAGE if s.is_visible else full      # what we only remember reads as 0
            if not s.is_ready:
                takes = self.bot.game_data.units[s.type_id.value].cost.time / 22.4
                grows += 0.9 * full / takes
                unfinished = max(unfinished, (1 - s.build_progress) * takes)
        return hits, grows, unfinished

    def _needed(self, have: int) -> tuple[int, float]:
        """Probes, and the seconds they need for what stands there."""
        if not self._buildings:
            return config.UNBLOCK_ON_WORKER, 0.0
        work = self._hits()
        free = have + max(0, self.bot.workers.amount - have - config.UNBLOCK_KEEP_MINING)
        n = max(have, team_size(min(free, config.UNBLOCK_TEAM), *work))
        return n, seconds_to_kill(n, *work) if n else float("inf")

    def _send(self, more: int) -> None:
        bot, spot = self.bot, self.bot.natural
        free = [w for w in bot.army.rush.free_probes() if w.tag not in self.team and w.health + w.shield >= 20]
        chosen = sorted(free, key=lambda w: (w.is_carrying_resource, w.distance_to(spot)))[:more]
        if not chosen:
            return
        if not self.team:
            self.times += 1
            what = self._buildings[0].type_id.name if self._buildings else self._worker.type_id.name
            log.info("[%s] unblock: %d probes clear our second base, %s stands there", bot.time_formatted, len(chosen), what)
        for w in chosen:
            self.team.add(w.tag)
            bot.reserved_workers.add(w.tag)

    def _orders(self, team: Iterable[Unit]) -> None:
        bot, spot = self.bot, self.bot.natural
        team = list(team)
        targets: list[Unit] = [s for s in self._buildings if s.is_visible]
        # The SCV that builds it, or whoever dances around on the spot.
        workers = [w for w in bot.enemy_units.of_type(WORKERS) if w.position.distance_to(spot) < config.UNBLOCK_CHASE]
        close = min(workers, key=lambda w: w.position.distance_to(spot)) if workers else None
        hunters: list[Unit] = []
        if close is not None and (not targets or close.type_id == U.SCV):
            hunters = sorted(team, key=lambda w: w.distance_to(close))[:config.UNBLOCK_ON_WORKER]
        for w in team:
            target = close if w in hunters else min(targets, key=w.distance_to) if targets else None
            if target is not None:
                if w.order_target != target.tag:
                    w.attack(target)
            elif not HALF_NEXUS + 1.5 < w.distance_to(spot) < BESIDE + 1.5:
                # Beside the spot. Walking across it they kept the nexus from being placed for 4 seconds themselves.
                w.move(spot.towards(w.position, BESIDE))
        if targets:
            for u in bot.army.units():
                if bot.army.detached.get(u.tag) is None and u.distance_to(targets[0]) < config.UNBLOCK_UNITS:
                    u.attack(targets[0])

    def _send_back(self) -> None:
        for tag in self.team:
            self.bot.reserved_workers.discard(tag)
            w = self.bot.workers.find_by_tag(tag)
            if w is not None:
                w.stop()
        self.team = set()
