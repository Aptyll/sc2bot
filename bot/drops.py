"""Loaded Medivacs, Warp Prisms and Overlords on their way into our bases.

They have no weapon, so to the rest of the bot they were no enemies. Against a Terran who drops two Medivacs full of Marines into our
mineral lines the way a person does (tools/bio_lab.py --drops) every landing found nobody there. Two Stalkers left when the first two
Marines stood between the probes, the army came nine seconds after the landing, and by then everybody was back on board and on the way
to the next base. Nobody ever shot at a Medivac.

So one that comes near our bases without its army counts from the first moment

- as an enemy, worth as much as it probably carries: the units that can shoot up leave in time, and enough of them (bot/answer.py);
- as the best target there is, as long as somebody is inside: who has not got out yet dies with it;
- for the probes as those who will get out of it: they leave the mineral line it flies to before the first shot (bot/probe_safety.py).

Before bot/answer.py sends out squads (6:30) everybody stays together. `Drops.meet` sends Stalkers to an early drop, and only those.

The game doesn't tell what an enemy transport carries. We take it for full, and count who gets out of it, and who of those dies.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Iterable
from typing import TYPE_CHECKING

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.build_read import WORKERS
from bot.per_step import per_step

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)

ROLE = "dropguard"       # in Army.detached
PRISMS = {U.WARPPRISM, U.WARPPRISMPHASING}
TRANSPORTS = {U.MEDIVAC, U.OVERLORDTRANSPORT} | PRISMS
BESIDE = 8.0             # transports this close to each other fly together
GETS_OUT = 6.0           # who shows up this close to one came out of it
TRACK_SECONDS = 0.6      # its speed is measured over this long...
TRACK_LEAST = 0.15       # ...and at least this long


# ------------------------------------------------------------------ pure --
def closest_pass(at: tuple[float, float], speed: tuple[float, float], spot: tuple[float, float], seconds: float) -> float:
    """How close something comes to a spot within that time, if it flies on as it does."""
    dx, dy = speed[0] * seconds, speed[1] * seconds
    length = dx * dx + dy * dy
    share = 0.0 if length < 1e-6 else ((spot[0] - at[0]) * dx + (spot[1] - at[1]) * dy) / length
    share = min(1.0, max(0.0, share))
    return math.hypot(at[0] + share * dx - spot[0], at[1] + share * dy - spot[1])


def lands_at(at: tuple[float, float], speed: tuple[float, float], line: tuple[float, float]) -> bool:
    """Will it be over this mineral line in a moment, or is it there and not on its way out?"""
    now = math.dist(at, line)
    then = math.dist((at[0] + speed[0], at[1] + speed[1]), line)
    if now <= config.DROP_OVER:
        return then < now + 1.5
    return closest_pass(at, speed, line, config.DROP_RUN_SECONDS) <= config.DROP_OVER


# ------------------------------------------------------------------- bot --
class Landing(Point2):
    """Who will get out of a transport over a mineral line, with what bot/probe_safety.py asks of a raider."""

    type_id: U
    is_flying = can_be_attacked = True
    radius, movement_speed, ground_range = 0.375, 0.0, 5.0      # Marines

    def __new__(cls, spot: Point2, transport: Unit, base: int, share: float) -> Landing:
        landing = super().__new__(cls, spot)
        landing.type_id, landing.share = transport.type_id, share
        landing.tag = ("landing", transport.tag, base)      # another base is another landing: they don't come after the probes
        return landing

    @property
    def dps(self) -> float:
        return self.share * config.DROP_LOAD_DPS

    @property
    def worth(self) -> float:
        return self.share * config.DROP_LOAD


class Drops:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self.on = config.DROPS
        self.count = 0                                        # how often one came, for the match report
        self.last = -99.0                                     # when we last saw one
        self._with_army_at: dict[int, float] = {}
        self._seen_at: dict[int, float] = {}
        self._came_at: dict[int, float] = {}
        self._hangs: dict[int, tuple[Point2, float]] = {}     # it has been around this place since then
        self._track: dict[int, list[tuple[float, Point2]]] = {}
        self._from: dict[int, tuple[int, float]] = {}         # who got out: its tag -> (transport, what it is worth)
        self._died: dict[int, float] = {}                     # transport -> what those of its load were worth that died
        self._inside: dict[int, float] = {}                   # transport -> what it still carries
        self._stay_until = -99.0                              # those who met one wait for the next until then...
        self._line: Point2 | None = None                      # ...at this mineral line

    # ----------------------------------------------------------- who comes --
    @per_step
    def coming(self) -> list[Unit]:
        """The transports near our bases that are not there with their army."""
        bot, now = self.bot, self.bot.time
        flying = [e for e in bot.enemy_units.of_type(TRANSPORTS) if not e.is_hallucination] if self.on else []
        self._inside = {t: load for t, load in self._inside.items() if now - self._came_at.get(t, -99.0) < config.DROP_STAY}
        if not flying or not bot.structures:
            return []
        ground = [(u, at) for u, at in self.army._seen.values()
                  if now - at <= config.DROP_ESCORT_SECONDS and not u.is_flying and u.type_id not in WORKERS]
        out = []
        for e in flying:
            self._watch(e, now)
            beside = sum(o.distance_to(e) < BESIDE for o in flying)
            near = [u for u, _ in ground if math.dist(u.position, e.position) < config.DROP_ESCORT]
            rounds = config.DROP_WARPS if e.type_id in PRISMS else config.DROP_ESCORT_WORTH
            most = rounds * config.DROP_LOAD * beside
            if bot.structures.closest_distance_to(e) > config.THREAT_RADIUS:
                most = config.DROP_ESCORT_ROAD      # out there nobody gets out: who walks beside it is its army
            if self.army.value(near) > most:
                self._with_army_at[e.tag] = now
            if now - self._with_army_at.get(e.tag, -99.0) < config.DROP_AFTER_ARMY:
                continue
            if not self._close(e, now):
                continue
            if near:
                self._hangs[e.tag] = e.position, now
            if now - self._hangs[e.tag][1] > config.DROP_IDLE:
                continue        # it hangs around, for its sight or because it is empty
            out.append(e)
            self._came_at[e.tag] = now
        if out:
            if now - self.last > 20.0:
                self.count += 1
            self.last = now
            self._count_the_load(out, [u for u, _ in ground])
        return out

    def _close(self, e: Unit, now: float) -> bool:
        """Near our bases, or on its way there. From one base to the next they fly around outside."""
        gap = self.bot.structures.closest_distance_to(e)
        if gap <= config.THREAT_RADIUS:
            return True
        if gap > config.DROP_FAR:
            return False
        speed = self.speed(e)
        return now - self._came_at.get(e.tag, -99.0) < config.DROP_STAY or speed is not None and closest_pass(
            e.position, speed, self.bot.structures.closest_to(e).position, config.DROP_SOON) <= config.THREAT_RADIUS

    def _watch(self, e: Unit, now: float) -> None:
        if now - self._seen_at.get(e.tag, now) > config.DROP_REFILL:
            self._died.pop(e.tag, None)
        self._seen_at[e.tag] = now
        track = [(t, p) for t, p in self._track.get(e.tag, []) if now - t <= TRACK_SECONDS]
        self._track[e.tag] = track + [(now, e.position)]
        place, _ = self._hangs.get(e.tag, (None, now))
        if place is None or not track or e.position.distance_to(place) > config.DROP_HANGS:
            self._hangs[e.tag] = e.position, now

    def _count_the_load(self, transports: list[Unit], ground: list[Unit]) -> None:
        """What is still inside: a full load without those who are out, and without those of them who died."""
        for u in ground:
            if u.tag not in self._from:
                closest = min(transports, key=lambda e: math.dist(e.position, u.position))
                if math.dist(closest.position, u.position) < GETS_OUT:
                    self._from[u.tag] = closest.tag, self.army.value([u])
        out: dict[int, float] = {}
        for u in ground:
            transport, worth = self._from.get(u.tag, (0, 0.0))
            out[transport] = out.get(transport, 0.0) + worth
        for e in transports:
            self._inside[e.tag] = max(0.0, config.DROP_LOAD - out.get(e.tag, 0.0) - self._died.get(e.tag, 0.0))

    def on_unit_destroyed(self, tag: int) -> None:
        if tag in self._from:
            transport, worth = self._from.pop(tag)
            self._died[transport] = self._died.get(transport, 0.0) + worth

    # -------------------------------------------------------- what it means --
    def inside(self, units: Iterable[Unit]) -> float:
        """What the transports among these still carry, in resources."""
        self.coming()
        return sum(self._inside.get(u.tag, 0.0) for u in units)

    def menace(self, e: Unit) -> float:
        """Damage per second that gets out of it if we let it."""
        return self.inside([e]) / config.DROP_LOAD * config.DROP_LOAD_DPS

    def brings(self, e: Unit) -> bool:
        """Is it a transport that is here without its army?"""
        self.coming()
        return e.tag in self._inside

    def is_drop(self, group: list[Unit]) -> bool:
        """Are most of these transports, or units that just got out of one?"""
        self.coming()
        dropped = [u for u in group if u.tag in self._inside or self._from.get(u.tag, (0,))[0] in self._inside]
        inside = self.inside(group)
        return self.army.value(dropped) + inside > 0.7 * (self.army.value(group) + inside)

    def speed(self, e: Unit) -> tuple[float, float] | None:
        """Cells a second, as it really flies. None: we have only just seen it."""
        track = self._track.get(e.tag)
        if not track or track[-1][0] - track[0][0] < TRACK_LEAST:
            return None
        (t0, a), (t1, b) = track[0], track[-1]
        return (b.x - a.x) / (t1 - t0), (b.y - a.y) / (t1 - t0)

    def meet(self, threats: Units) -> None:
        """An early drop, before anybody else sends squads: the closest Stalkers go, unless there is a fight somewhere else."""
        army, now = self.army, self.bot.time
        coming = [] if army.answer.on else self.coming()
        if coming:
            self._stay_until, self._line = now + config.DROP_STAY, self.goal(coming)
        everyone = army.units()
        team = everyone.filter(lambda u: army.detached.get(u.tag) == ROLE)
        ours = army.value(everyone)
        fight = army.value([e for e in threats if e.tag not in self._from])
        if self._line is None or now > self._stay_until or army.answer.on or fight > config.DROP_FIGHT * ours:
            for u in team:
                del army.detached[u.tag]
            return
        if coming:
            worth, had, team = army.value(coming) + self.inside(coming), team.tags, []
            need = min(config.ANSWER_SQUAD * worth, config.DROP_RAID * ours)
            free = [u for u in everyone if u.type_id is U.STALKER and (u.tag in had or u.tag not in army.detached)]
            for u in sorted(free, key=lambda u: self.walk(u, self._line) - (config.DROP_KEEP if u.tag in had else 0.0)):
                if need > 0:
                    need -= army.value([u])
                    army.detached[u.tag] = ROLE
                    team.append(u)
                else:
                    army.detached.pop(u.tag, None)
            if team and not had:
                log.info("[%s] %d stalkers go to meet a drop (%.0f) at (%.0f, %.0f)", self.bot.time_formatted, len(team), worth, *self._line)
        if team:
            army._micro(Units(team, self.bot), self._line, army.rally_point(), name=ROLE)

    def walk(self, u: Unit, line: Point2) -> float:
        """How far u has to walk to a mineral line. The way over a cliff looks short: seven Stalkers once followed two Medivacs along
        the edge of the main into a dead end, and these landed in the natural."""
        way = self.army.airwatch.way(line)
        x, y = int(u.position.x), int(u.position.y)
        far = float(way[y, x]) if 0 <= y < way.shape[0] and 0 <= x < way.shape[1] else math.inf
        return far if math.isfinite(far) else config.DROP_DETOUR * u.distance_to(line)

    @per_step
    def landings(self) -> list[Landing]:
        """Where somebody is about to get out: over the mineral lines of our bases."""
        out = []
        for e in self.coming():
            share, speed = min(1.0, self._inside.get(e.tag, 0.0) / config.DROP_LOAD), self.speed(e)
            if share < config.DROP_LEFT or speed is None:
                continue
            for nexus in self.bot.townhalls.ready:
                line = self.army.airwatch.line(nexus)
                if lands_at(e.position, speed, line):
                    out.append(Landing(line, e, nexus.tag, share))
        return out

    def goal(self, group: list[Unit]) -> Point2 | None:
        """The mineral line a group of transports flies to, for those who go to meet it. None: somebody is on the ground already."""
        self.coming()
        if not group or any(e.tag not in self._inside for e in group):
            return None
        halls = [h for h in self.bot.townhalls.ready if self.army.airwatch.mined(h)]
        if not halls:
            return None
        center = Point2.center([e.position for e in group])
        speeds = [s for e in group if (s := self.speed(e)) is not None]
        speed = tuple(sum(s[i] for s in speeds) / len(speeds) for i in (0, 1)) if speeds else (0.0, 0.0)
        return min(map(self.army.airwatch.line, halls), key=lambda p: closest_pass(center, speed, p, config.DROP_AHEAD))
