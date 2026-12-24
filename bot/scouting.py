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
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.build_read import PRODUCTION, TOWNHALLS, WORKERS, BuildRead, EnemySnapshot, Signal, read_build
from bot.early_scout import CircleScout, EarlyScout

if TYPE_CHECKING:
    from bot.main import BulwarkBot

# Signals that stay on once read. Rush reads (proxy, early pool, one base) are left out on purpose:
# they hold the expansion, which must end once the rush is over.
STICKY_SIGNALS = {Signal.EARLY_POOL, Signal.LING_FLOOD, Signal.TIMING_ATTACK, Signal.AIR, Signal.CLOAK, Signal.BANELINGS}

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
        self.starts: dict[tuple[int, int], tuple[U, float]] = {}  # place -> (building, latest time it can have been started)
        self.enemy_main: Point2 | None = None
        self.seen_main = False
        self.natural_seen_at = -1.0
        self.enemy_natural_at: float | None = None  # when we first saw a townhall on their natural
        self.peak_enemy_army_value = 0.0
        self.location_seen: dict[Point2, float] = {}
        self._hunt_points: list[Point2] | None = None

        self.scout = EarlyScout(bot) if config.EARLY_SCOUT else CircleScout(bot)
        self._last_cluster_dist: float | None = None
        self._incoming: tuple[float, Point2 | None] = (-1.0, None)
        self._next_location_check = 0.0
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
        self.structures.pop(tag, None)
        self.scout.on_unit_destroyed(tag)

    def update_memory(self) -> None:
        bot = self.bot
        now = bot.time
        for u in bot.enemy_units:
            if u.is_snapshot:
                continue
            self.first_seen.setdefault(u.type_id, now)
            self.units[u.tag] = Sighting(u.type_id, u.position, now, self._value(u.type_id))
        for s in bot.enemy_structures:
            if s.type_id not in self.first_seen:
                # Build progress at first sight dates the start: early-game timing research.
                log.info("[%s] first saw enemy %s (progress %.2f)", bot.time_formatted, s.type_id.name, s.build_progress)
            self.first_seen.setdefault(s.type_id, now)
            start = now - s.build_progress * self._build_time(s.type_id)
            self.started.setdefault(s.type_id, start)
            place = (round(s.position.x), round(s.position.y))
            if place not in self.starts:
                self.starts[place] = (s.type_id, start)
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
        if self.enemy_main is not None and not self.seen_main and bot.is_visible(self.enemy_main):
            self.seen_main = True
        nat = self.enemy_natural() if self.enemy_main is not None else None
        if nat is not None and bot.is_visible(nat):
            self.natural_seen_at = now
        if nat is not None and self.enemy_natural_at is None:
            if any(s.type_id in TOWNHALLS and s.position.distance_to(nat) < 3 for s in self.structures.values()):
                self.enemy_natural_at = round(now)

        self.peak_enemy_army_value = max(self.peak_enemy_army_value, self.enemy_army_value())
        if now >= self._next_location_check:  # about once a second is plenty
            # By the clock: at normal game speed steps skip loops, and "every 22nd loop" can stay away for minutes.
            self._next_location_check = now + 0.95
            for p in bot.expansion_locations_list:
                if bot.is_visible(p):
                    self.location_seen[p] = now
            for p in self.hunt_points():
                if bot.is_visible(p):
                    self.location_seen[p] = now
        snapshot = self.snapshot()
        snapshot.remembered = set(self._remembered)
        self.read = read_build(snapshot)
        self.read.response.rush_eta = self.rush_eta()
        # A read that depends on what we can see right now flapped on and off every few seconds.
        # Once seen, keep it: a timing attack or air tech does not go away because we look away.
        self._remembered |= self.read.signals & STICKY_SIGNALS
        summary = self.read.summary()
        if summary != self._last_summary:
            log.info("[%s] build read: %s (%s)", bot.time_formatted, summary, "; ".join(self.read.reasons))
            self._last_summary = summary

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
            if self._hidden(s) or min(s.position.distance_to(h) for h in home) < 30
            and (self.enemy_main is None or s.position.distance_to(self.enemy_main) > 30)
        )
        workers_near = sum(
            1 for s in self.units.values()
            if s.type_id in WORKERS and s.last_seen > bot.time - 5
            and min(s.position.distance_to(h) for h in home) < 20
        )
        their_bases = [s.position for s in self.structures.values() if s.type_id in TOWNHALLS]
        their_bases += [p for p in (self.enemy_main, self.enemy_natural() if self.enemy_main else None) if p is not None]
        workers_away = sum(
            1 for s in self.units.values()
            if s.type_id in WORKERS and s.last_seen > bot.time - 4 and their_bases
            and min(s.position.distance_to(b) for b in their_bases) > 30
        )
        lings_away = sum(
            1 for s in self.units.values()
            if s.type_id == U.ZERGLING and s.last_seen > bot.time - 12 and their_bases
            and min(s.position.distance_to(b) for b in their_bases) > 30
        )
        return EnemySnapshot(
            race=race,
            time=bot.time,
            structures=structures,
            units=units,
            first_seen=dict(self.first_seen),
            started=dict(self.started),
            starts=list(self.starts.values()),
            bases=sum(1 for s in self.structures.values() if s.type_id in TOWNHALLS),
            seen_main=self.seen_main,
            natural_seen_at=self.natural_seen_at,
            structures_near_us=near_us,
            workers_near_us=workers_near,
            workers_away=workers_away,
            lings_away=lings_away,
            main_share_since=self.scout.main_share,
            searched_our_half=self.scout.search.came_up_empty,
        )

    def _hidden(self, s: Sighting) -> bool:
        """Production away from all of their bases, wherever that is: it is there for an attack.

        In 63 ladder games every other gateway, barracks, factory or stargate of the first five minutes stood
        within 18 cells of a base of theirs, and every hidden one at least 74 away.
        """
        if s.type_id not in PRODUCTION or self.enemy_main is None:
            return False
        bases = [self.enemy_main, self.enemy_natural()]
        bases += [b.position for b in self.structures.values() if b.type_id in TOWNHALLS]
        return all(b is None or s.position.distance_to(b) > config.HIDDEN_FROM for b in bases)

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
        self.scout.step()

    def fighters_known(self) -> int:
        """Enemy fighting units seen in the last minute."""
        return sum(1 for s in self.units.values() if s.type_id not in WORKERS and s.type_id not in NOT_ARMY)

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
        """Where an enemy push is heading (see _find_incoming). One answer per step: asking twice in a step
        compared the distance with itself, so an army walking away counted as incoming the second time."""
        if self._incoming[0] != self.bot.time:
            self._incoming = (self.bot.time, self._find_incoming())
        return self._incoming[1]

    def _find_incoming(self) -> Point2 | None:
        """Where an enemy push is heading, if one is on its way: the base it is closest to.

        A sizeable enemy group (300+ value) seen in the last 20 s within config.INCOMING_RADIUS of a base
        and closer than the last time we checked. Repeated sightings by the scouts feed this.
        """
        bot = self.bot
        cluster = self.enemy_army_cluster(max_age=20.0)
        bases = bot.townhalls
        if cluster is None or not bases:
            self._last_cluster_dist = None
            return None
        center, value, _ = cluster
        base = bases.closest_to(center)
        dist = base.distance_to(center)
        prev = self._last_cluster_dist
        self._last_cluster_dist = dist
        if value < 300 or dist > config.INCOMING_RADIUS:
            return None
        if prev is not None and dist > prev + 2 and dist > 25:
            return None  # moving away
        return base.position

    def rush_eta(self) -> float | None:
        """When the enemy group we last saw on its way can be at our natural. None if none is on its way.

        Early game only (config.RUSH_ETA_UNTIL). A group counts once it is worth 150 (6 zerglings, 3 marines) and
        well outside their own bases. Ground distance, at the speed of its fastest common unit.
        """
        bot = self.bot
        now = bot.time
        natural = getattr(bot, "natural", None)
        if now > config.RUSH_ETA_UNTIL or natural is None or self.enemy_main is None or self.scout.walk is None:
            return None
        homes = [p for p in (self.enemy_main, self.enemy_natural()) if p is not None]
        away = [s for s in self.units.values()
                if s.type_id not in WORKERS and s.type_id not in NOT_ARMY and now - s.last_seen <= 12.0
                and min(s.position.distance_to(h) for h in homes) > 22]
        if sum(s.value for s in away) < 150:
            return None
        steps = self.scout.distances(natural)
        etas = []
        for s in away:
            d = steps[int(s.position.y), int(s.position.x)]
            data = bot.game_data.units.get(s.type_id.value)
            speed = 1.4 * data._proto.movement_speed if data is not None else 0.0
            if d >= 0 and speed > 0:
                etas.append(s.last_seen + 1.1 * float(d) / speed)  # a diagonal step is longer than a straight one
        etas.sort()
        return etas[len(etas) // 4] if etas else None  # the first quarter has arrived: not one lone runner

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
