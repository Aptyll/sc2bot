"""Scouting: remember everything seen, scout with a probe, then with hallucinated phoenixes.

The memory feeds bot/build_read.py, which turns sightings into a read of the
opponent's plan (proxy, all-in, air, cloak, greed...). Defense, macro and army
code look at `self.read.response` to adapt.

Hallucinated phoenixes: a sentry spends energy to create a fake phoenix that
gives vision but deals no damage and takes double damage. It is a cheap,
fast flier, so the bot sends one through the enemy natural, main and likely
third every so often to see production, tech and base count.
"""

from __future__ import annotations

import logging
import math
from collections import Counter, deque
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.build_read import TOWNHALLS, WORKERS, BuildRead, EnemySnapshot, Signal, read_build

if TYPE_CHECKING:
    from bot.main import BulwarkBot

# Signals that stay on once read. Rush reads (proxy, early pool, one base) are left out on purpose:
# they hold the expansion, which must end once the rush is over.
STICKY_SIGNALS = {Signal.EARLY_POOL, Signal.TIMING_ATTACK, Signal.AIR, Signal.CLOAK, Signal.BANELINGS}

log = logging.getLogger(__name__)

RACE_NAMES = {1: "Terran", 2: "Zerg", 3: "Protoss"}

# Units that do not make an army push on their own.
NOT_ARMY = {
    U.OVERLORD, U.OVERLORDTRANSPORT, U.OVERSEER, U.OBSERVER, U.OBSERVERSIEGEMODE, U.LARVA, U.EGG,
    U.MULE, U.CHANGELING, U.CHANGELINGMARINE, U.CHANGELINGMARINESHIELD, U.CHANGELINGZEALOT,
    U.CHANGELINGZERGLING, U.CHANGELINGZERGLINGWINGS, U.ADEPTPHASESHIFT, U.BROODLING, U.LOCUSTMP,
    U.LOCUSTMPFLYING, U.INTERCEPTOR, U.AUTOTURRET,
}
SIEGE_UNITS = {
    U.SIEGETANK, U.SIEGETANKSIEGED, U.LIBERATORAG, U.LURKERMPBURROWED, U.SWARMHOSTMP,
    U.SWARMHOSTBURROWEDMP, U.DISRUPTOR, U.TEMPEST, U.WIDOWMINEBURROWED, U.CYCLONE,
}


@dataclass
class Sighting:
    type_id: U
    position: Point2
    last_seen: float
    value: float


@dataclass
class ComingArmy:
    """An enemy group on its way to one of our bases."""
    base: Point2        # the base of ours it is closest to
    center: Point2
    value: float
    last_seen: float


def mirrored_base(our_main: Point2, our_base: Point2, their_main: Point2, bases: list[Point2]) -> Point2 | None:
    """The enemy's version of one of our bases. Maps are symmetric: turned by 180 degrees, or flipped along an axis.

    None if no base lies where any of those would put it (four-player maps can be turned by 90 degrees).
    """
    dx, dy = our_base.x - our_main.x, our_base.y - our_main.y
    turned, flipped_x, flipped_y = (-dx, -dy), (-dx, dy), (dx, -dy)
    if abs(our_main.x - their_main.x) < 3:
        order = [flipped_y, turned]
    elif abs(our_main.y - their_main.y) < 3:
        order = [flipped_x, turned]
    else:
        order = [turned]
    for ox, oy in order:
        spot = Point2((their_main.x + ox, their_main.y + oy))
        hit = [b for b in bases if b.distance_to(spot) < 3]
        if hit:
            return min(hit, key=lambda b: b.distance_to(spot))
    return None


class Scouting:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.units: dict[int, Sighting] = {}
        self.structures: dict[int, Sighting] = {}
        self.first_seen: dict[U, float] = {}
        self._naturals: dict[Point2, Point2 | None] = {}
        self.started: dict[U, float] = {}           # building type -> when the first one we saw was started, at the latest
        self.read = BuildRead()
        self._remembered: set = set()
        self.enemy_main: Point2 | None = None
        self.seen_main = False
        self.natural_seen_at = -1.0
        self.enemy_natural_at: float | None = None  # when we first saw a townhall on their natural
        self.peak_enemy_army_value = 0.0
        self.location_seen: dict[Point2, float] = {}
        self._hunt_points: list[Point2] | None = None

        self.scout_tag: int | None = None
        self.scout_sent = False
        self.scout_route: list[Point2] = []
        self._trail: dict[int, deque[tuple[float, Point2]]] = {}   # enemy army unit -> where it was seen, last seconds
        self._incoming: tuple[float, ComingArmy | None] = (-1.0, None)
        self._logged_bases: set[tuple[int, int]] = set()
        self._last_summary = "standard"

    # ------------------------------------------------------------------ setup --
    def on_start(self) -> None:
        starts = self.bot.enemy_start_locations
        if len(starts) == 1:
            self.enemy_main = starts[0]

    @property
    def enemy_main_guess(self) -> Point2:
        if self.enemy_main is not None:
            return self.enemy_main
        return self.bot.enemy_start_locations[0]

    def enemy_natural(self) -> Point2 | None:
        main = self.enemy_main_guess
        if main not in self._naturals:
            options = [p for p in self.bot.expansion_locations_list if p.distance_to(main) > 5]
            ours = getattr(self.bot, "natural", None)
            found = None if ours is None else mirrored_base(self.bot.start_location, ours, main, options)
            # The closest base in a straight line can lie behind a cliff: on Torches the scout got stuck looking for it.
            self._naturals[main] = found or (min(options, key=lambda p: p.distance_to(main)) if options else None)
        return self._naturals[main]

    # ----------------------------------------------------------------- memory --
    def on_unit_destroyed(self, tag: int) -> None:
        self.units.pop(tag, None)
        self._trail.pop(tag, None)
        self.structures.pop(tag, None)
        if tag == self.scout_tag:
            self._release_scout()

    def update_memory(self) -> None:
        bot = self.bot
        now = bot.time
        self._remember_units()
        for s in bot.enemy_structures:
            if s.type_id not in self.first_seen:
                # Build progress at first sight dates the start: early-game timing research.
                log.info("[%s] first saw enemy %s (progress %.2f)", bot.time_formatted, s.type_id.name, s.build_progress)
            self.first_seen.setdefault(s.type_id, now)
            self.started.setdefault(s.type_id, now - s.build_progress * self._build_time(s.type_id))
            if s.tag not in self.structures:
                # Same building seen again under a new tag (snapshot, morph): drop the old entry.
                for tag in [t for t, o in self.structures.items() if o.position.distance_to(s.position) < 1.0]:
                    del self.structures[tag]
            self.structures[s.tag] = Sighting(s.type_id, s.position, now, self._value(s.type_id))
            spot = (round(s.position.x), round(s.position.y))
            if s.type_id in TOWNHALLS and spot not in self._logged_bases:
                self._logged_bases.add(spot)
                log.info("[%s] intel: enemy base at (%.0f, %.0f), %d known", bot.time_formatted,
                         s.position.x, s.position.y, len(self._logged_bases))
            if self.enemy_main is None and s.type_id in TOWNHALLS:
                for start in bot.enemy_start_locations:
                    if s.distance_to(start) < 6:
                        self.enemy_main = start
        # A structure we expected to see, at a spot we can see now, is gone.
        for tag, sight in list(self.structures.items()):
            if bot.is_visible(sight.position) and not bot.enemy_structures.find_by_tag(tag):
                del self.structures[tag]
        # Forget units not seen for a while: they may be dead or far away.
        cutoff = now - config.ENEMY_UNIT_MEMORY_SECONDS
        for tag in [t for t, s in self.units.items() if s.last_seen < cutoff]:
            del self.units[tag]
            self._trail.pop(tag, None)
        if self.enemy_main is not None and not self.seen_main and bot.is_visible(self.enemy_main):
            self.seen_main = True
        nat = self.enemy_natural() if self.enemy_main is not None else None
        if nat is not None and bot.is_visible(nat):
            self.natural_seen_at = now
        if nat is not None and self.enemy_natural_at is None:
            if any(s.type_id in TOWNHALLS and s.position.distance_to(nat) < 3 for s in self.structures.values()):
                self.enemy_natural_at = round(now)

        self.peak_enemy_army_value = max(self.peak_enemy_army_value, self.enemy_army_value())
        if bot.state.game_loop % 22 == 0:  # about once a second is plenty
            for p in bot.expansion_locations_list:
                if bot.is_visible(p):
                    self.location_seen[p] = now
            for p in self.hunt_points():
                if bot.is_visible(p):
                    self.location_seen[p] = now
        snapshot = self.snapshot()
        snapshot.remembered = set(self._remembered)
        self.read = read_build(snapshot)
        # A read that depends on what we can see right now flapped on and off every few seconds.
        # Once seen, keep it: a timing attack or air tech does not go away because we look away.
        self._remembered |= self.read.signals & STICKY_SIGNALS
        summary = self.read.summary()
        if summary != self._last_summary:
            log.info("[%s] build read: %s (%s)", bot.time_formatted, summary, "; ".join(self.read.reasons))
            self._last_summary = summary

    def _remember_units(self) -> None:
        """All of them, also those that shoot at us from ground we can't see: the game shows where they stand."""
        now = self.bot.time
        for u in self.bot.enemy_units:
            self.first_seen.setdefault(u.type_id, now)
            self.units[u.tag] = Sighting(u.type_id, u.position, now, self._value(u.type_id))
            if u.type_id not in WORKERS and u.type_id not in NOT_ARMY:
                self._note_position(u.tag, u.position)

    def _build_time(self, type_id: U) -> float:
        """Seconds this building takes, from the game's own data."""
        data = self.bot.game_data.units.get(type_id.value)
        return (data.cost.time or 0) / 22.4 if data is not None else 0.0

    def _value(self, type_id: U) -> float:
        try:
            cost = self.bot.calculate_unit_value(type_id)
            return cost.minerals + cost.vespene
        except (KeyError, AttributeError):
            return 0.0

    def snapshot(self) -> EnemySnapshot:
        bot = self.bot
        race = "Unknown"
        if bot.enemy_race is not None and bot.enemy_race.value in RACE_NAMES:
            race = RACE_NAMES[bot.enemy_race.value]
        structures = Counter(s.type_id for s in self.structures.values())
        units = Counter(s.type_id for s in self.units.values())
        home = [th.position for th in bot.townhalls] or [bot.start_location]
        near_us = Counter(
            s.type_id
            for s in self.structures.values()
            if min(s.position.distance_to(h) for h in home) < 30
            and (self.enemy_main is None or s.position.distance_to(self.enemy_main) > 30)
        )
        workers_near = sum(
            1 for s in self.units.values()
            if s.type_id in WORKERS and s.last_seen > bot.time - 5
            and min(s.position.distance_to(h) for h in home) < 20
        )
        return EnemySnapshot(
            race=race,
            time=bot.time,
            structures=structures,
            units=units,
            first_seen=dict(self.first_seen),
            started=dict(self.started),
            bases=sum(1 for s in self.structures.values() if s.type_id in TOWNHALLS),
            seen_main=self.seen_main,
            natural_seen_at=self.natural_seen_at,
            structures_near_us=near_us,
            workers_near_us=workers_near,
        )

    def hunt_points(self) -> list[Point2]:
        """Base locations plus a grid over the playable area: hidden or floating buildings sit in corners."""
        if self._hunt_points is None:
            bot = self.bot
            area = bot.game_info.playable_area
            grid = []
            step = 14
            for x in range(area.x + 4, area.x + area.width - 3, step):
                for y in range(area.y + 4, area.y + area.height - 3, step):
                    p = Point2((x, y))
                    if bot.in_pathing_grid(p) or bot.in_placement_grid(p):
                        grid.append(p)
            self._hunt_points = list(bot.expansion_locations_list) + grid
        return self._hunt_points

    def stalest_hunt_points(self, origin: Point2, count: int, skip: set) -> list[Point2]:
        """Places not looked at for the longest (never seen first); ties go to the closest."""
        pts = [p for p in self.hunt_points() if p not in skip]
        pts.sort(key=lambda p: (self.location_seen.get(p, -1.0), p.distance_to(origin)))
        return pts[:count]

    def stalest_location(self, origin: Point2) -> Point2:
        """Base location seen longest ago (never seen counts as oldest); ties go to the closest."""
        locs = self.bot.expansion_locations_list
        return min(locs, key=lambda p: (self.location_seen.get(p, -1.0), p.distance_to(origin)))

    def enemy_army_value(self) -> float:
        """Rough value of enemy fighting units seen in the last minute."""
        return sum(s.value for s in self.units.values() if s.type_id not in WORKERS)

    # ------------------------------------------------------------ probe scout --
    async def step(self) -> None:
        self._probe_scout()

    def _probe_scout(self) -> None:
        bot = self.bot
        if not self.scout_sent:
            has_gate = bot.structures(U.GATEWAY) or bot.already_pending(U.GATEWAY)
            if bot.supply_used >= config.PROBE_SCOUT_SUPPLY and has_gate:
                worker = bot.economy.pick_worker(bot.enemy_start_locations[0])
                if worker is not None:
                    self.scout_tag = worker.tag
                    self.scout_sent = True
                    bot.reserved_workers.add(worker.tag)
                    self.scout_route = self._probe_route()
            return
        if self.scout_tag is None:
            return
        scout = bot.workers.find_by_tag(self.scout_tag)
        if scout is None:
            return
        # Come home when hurt or after the opening is over.
        if bot.time > 210 or (scout.shield == 0 and scout.health < 15):
            self._release_scout()
            return
        # Drop other start locations once their main is found.
        if self.enemy_main is not None:
            self.scout_route = [p for p in self.scout_route if not self._is_other_start(p)]
        while self.scout_route and scout.distance_to(self.scout_route[0]) < 3:
            self.scout_route.pop(0)
        nat = self.enemy_natural()
        if (nat is not None and self.seen_main
                and config.ONE_BASE_FROM - 15 < bot.time < config.ONE_BASE_FROM + 5 and self.enemy_natural_at is None):
            scout.move(nat)  # look at it at the right moment: a missing second base is the earliest sign of a rush
            return
        if not self.scout_route:
            self.scout_route = self._circle(self.enemy_main_guess, 7) + ([nat] if nat is not None else [])
        scout.move(self.scout_route[0])

    def _is_other_start(self, p: Point2) -> bool:
        return any(
            p.distance_to(s) < 14 for s in self.bot.enemy_start_locations if s != self.enemy_main
        )

    def _probe_route(self) -> list[Point2]:
        route: list[Point2] = []
        starts = sorted(self.bot.enemy_start_locations, key=lambda s: s.distance_to(self.bot.start_location))
        for s in starts:
            route.extend(self._circle(s, 7))
        nat = self.enemy_natural()
        if nat is not None:
            route.append(nat)
        return route

    @staticmethod
    def _circle(center: Point2, radius: float, points: int = 6) -> list[Point2]:
        return [
            Point2((center.x + radius * math.cos(2 * math.pi * i / points), center.y + radius * math.sin(2 * math.pi * i / points)))
            for i in range(points)
        ]

    def _release_scout(self) -> None:
        if self.scout_tag is None:
            return
        scout = self.bot.workers.find_by_tag(self.scout_tag)
        self.bot.reserved_workers.discard(self.scout_tag)
        if scout is not None:
            scout.move(self.bot.start_location)
        self.scout_tag = None

    # ------------------------------------------------------------- intel --
    def enemy_army_cluster(self, max_age: float = 30.0) -> tuple[Point2, float, float] | None:
        """(center, value, last seen) of the most valuable group of enemy fighters seen recently.

        Groups are units within 12 of each other's anchor; the anchor with the most value around it wins.
        """
        now = self.bot.time
        fighters = [s for s in self.units.values()
                    if s.type_id not in WORKERS and s.type_id not in NOT_ARMY and now - s.last_seen <= max_age]
        if not fighters:
            return None
        best = None
        for a in fighters:
            group = [s for s in fighters if s.position.distance_to(a.position) < 12]
            value = sum(s.value for s in group)
            if best is None or value > best[1]:
                n = len(group)
                center = Point2((sum(s.position.x for s in group) / n, sum(s.position.y for s in group) / n))
                best = (center, value, max(s.last_seen for s in group))
        return best

    def incoming(self) -> Point2 | None:
        """The base an enemy push is heading for, if one is on its way."""
        army = self.incoming_army()
        return army.base if army else None

    def incoming_army(self) -> ComingArmy | None:
        """The biggest enemy group on its way to one of our bases. Worked out once per step."""
        if self._incoming[0] != self.bot.time:
            self._incoming = (self.bot.time, self._find_incoming())
        return self._incoming[1]

    def _find_incoming(self) -> ComingArmy | None:
        """A group within config.INCOMING_RADIUS of a base that walks towards it, or already stands in front of it.

        An army standing at its own base does not count, however close that base is. It used to: distances were compared
        with 0.09 s earlier, and in one game 28 of 33 alarms were followed by nothing. Each one held our attack back
        or called it home. A few units are a raid, not an army: what counts grows with our own army.
        """
        bases = [n.position for n in self.bot.townhalls]
        if not bases:
            return None
        now, army = self.bot.time, self.bot.army
        least = max(config.INCOMING_VALUE, config.INCOMING_SHARE * army.value(army.units()))
        near = [(tag, s) for tag, s in self.units.items()
                if now - s.last_seen <= config.INCOMING_MEMORY and s.type_id not in WORKERS and s.type_id not in NOT_ARMY
                and min(s.position.distance_to(b) for b in bases) <= config.INCOMING_RADIUS]
        while near:
            where = np.array([(s.position.x, s.position.y) for _, s in near])
            value = np.array([s.value for _, s in near])
            together = np.hypot(*(where[:, None] - where[None, :]).transpose(2, 0, 1)) < 12
            anchor = int((together @ value).argmax())
            group = [unit for unit, close in zip(near, together[anchor]) if close]
            total = sum(s.value for _, s in group)
            if total < least:
                return None  # the others are worth less
            center = Point2(tuple(float(c) for c in where[together[anchor]].mean(axis=0)))
            base = min(bases, key=center.distance_to)
            if self._comes_closer(group, total, center, base):
                return ComingArmy(base, center, total, max(s.last_seen for _, s in group))
            near = [unit for unit, close in zip(near, together[anchor]) if not close]
        return None

    def _comes_closer(self, group: list[tuple[int, Sighting]], total: float, center: Point2, base: Point2) -> bool:
        coming = leaving = 0.0
        for tag, s in group:
            speed = self._approach_speed(tag, base)
            if speed is not None and speed >= config.APPROACH_SPEED:
                coming += s.value
            elif speed is not None and speed <= -config.APPROACH_SPEED:
                leaving += s.value
        if center.distance_to(base) < config.INCOMING_CLOSE:
            return leaving < 0.5 * total
        return coming >= config.APPROACH_SHARE * total

    def _approach_speed(self, tag: int, base: Point2) -> float | None:
        """How fast this unit came closer to `base` while we last saw it, cells a second. None: seen too briefly."""
        trail = self._trail.get(tag)
        if not trail or trail[-1][0] - trail[0][0] < 0.9:
            return None
        (t0, first), (t1, last) = trail[0], trail[-1]
        return (first.distance_to(base) - last.distance_to(base)) / (t1 - t0)

    def _note_position(self, tag: int, where: Point2) -> None:
        """Keep the last few seconds of movement, two positions a second."""
        now = self.bot.time
        trail = self._trail.setdefault(tag, deque())
        if trail and now - trail[-1][0] < 0.5:
            return
        if trail and now - trail[-1][0] > config.APPROACH_WINDOW:
            trail.clear()  # out of sight in between: it may have been anywhere
        trail.append((now, where))
        while now - trail[0][0] > config.APPROACH_WINDOW:
            trail.popleft()

    def siege_threats(self, radius: float = 26.0) -> list[Sighting]:
        """Siege units (tanks, liberator zones, lurkers, swarm hosts...) seen near our bases: a contain."""
        bot = self.bot
        bases = bot.townhalls
        if not bases:
            return []
        now = bot.time
        return [s for s in self.units.values()
                if s.type_id in SIEGE_UNITS and now - s.last_seen < 40
                and bases.closest_distance_to(s.position) < radius]
