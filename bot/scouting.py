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
from collections import Counter, deque
from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
from sc2.ids.buff_id import BuffId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.build_read import LIFTED, PRODUCTION, TOWNHALLS, WORKERS, BuildRead, EnemySnapshot, Signal, flood_from_three, harmless_pool, read_build
from bot.early_scout import CircleScout, EarlyScout
from bot.per_step import per_step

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

STIMMED = {U.MARINE, U.MARAUDER}


@dataclass
class Sighting:
    type_id: U
    position: Point2
    last_seen: float
    value: float
    flying: bool = False


@dataclass
class ComingArmy:
    """An enemy group on its way to one of our bases."""
    base: Point2        # the base of ours it gets to first
    center: Point2
    value: float
    last_seen: float


def flying_share(group: Iterable[Sighting]) -> float:
    """How much of the value of these units flies. 0 for nobody."""
    group = list(group)
    total = sum(s.value for s in group)
    return sum(s.value for s in group if s.flying) / total if total else 0.0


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


def estimate_army(known: list[tuple[float, float]]) -> float:
    """Their army's value from the (value, seconds since seen) of the units we know of. A bit is always out of sight,
    and more was made since we looked."""
    total = sum(v for v, _ in known)
    age = sum(v * a for v, a in known) / total if total else 0.0
    return config.ARMY_UNSEEN_FACTOR * total + config.ARMY_UNSEEN + config.ARMY_GROWTH * age / 60


class PhoenixDoubts:
    """Which enemy Phoenixes may be hallucinations? A good Protoss scouts with them, and the game client shows a fake one exactly
    like a real one: health, shields, energy, everything.

    A real one lives on. So it counts once we have seen the same one for longer than a hallucination lasts, and all of them
    count once we know of a Stargate, have seen three at a time or one of ours was lifted."""

    def __init__(self) -> None:
        self._since: dict[int, float] = {}      # Phoenix -> when we first saw it
        self._real: set[int] = set()
        self.over = not config.FAKE_PHOENIXES   # they do have Phoenixes

    def look(self, now: float, tags: set[int], proof: bool) -> None:
        many = len(tags) > config.FAKE_PHOENIXES_UP_TO
        for tag in tags:
            if many or now - self._since.setdefault(tag, now) > config.HALLUCINATION_DURATION + 1:
                self._real.add(tag)
        self.over = self.over or proof or bool(self._real)

    def ran_out(self, tag: int, now: float) -> bool:
        """It was never seen for that long, so by now it is gone if it was a fake one."""
        return (config.FAKE_PHOENIXES and tag in self._since and tag not in self._real
                and now - self._since[tag] > config.HALLUCINATION_DURATION + 1)


class Scouting:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.units: dict[int, Sighting] = {}
        self.structures: dict[int, Sighting] = {}
        self.first_seen: dict[U, float] = {}
        self.doubts = PhoenixDoubts()
        self._naturals: dict[Point2, Point2 | None] = {}
        self.started: dict[U, float] = {}           # building type -> when the first one we saw was started, at the latest
        self.read = BuildRead()
        self._remembered: set = set()
        self._flood_until = -1.0                   # a flood from three bases was read: it counts until then
        self._pool_excused = False
        self.starts: dict[tuple[int, int], tuple[U, float]] = {}  # place -> (building, latest time it can have been started)
        self.enemy_main: Point2 | None = None
        self.seen_main = False
        self.natural_seen_at = -1.0
        self.pool_over = False            # their early pool was only an opening (set by bot/rush.py)
        self.enemy_natural_at: float | None = None  # when we first saw a townhall on their natural
        self.peak_enemy_army_value = 0.0
        self.army_book: dict[int, Sighting] = {}     # enemy army units not seen to die; see army_estimate()
        self.location_seen: dict[Point2, float] = {}
        self._hunt_points: list[Point2] | None = None

        self.scout = EarlyScout(bot) if config.EARLY_SCOUT else CircleScout(bot)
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
        self.army_book.pop(tag, None)
        self._trail.pop(tag, None)
        self.structures.pop(tag, None)
        self.scout.on_unit_destroyed(tag)

    def update_memory(self) -> None:
        bot = self.bot
        now = bot.time
        self._remember_units()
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
        for tag in [t for t, s in self.units.items() if s.last_seen < cutoff or self.doubts.ran_out(t, now)]:
            del self.units[tag]
            self._trail.pop(tag, None)
        old = now - config.ARMY_BOOK_SECONDS
        for tag in [t for t, s in self.army_book.items() if s.last_seen < old or self.doubts.ran_out(t, now)]:
            del self.army_book[tag]
        if self.enemy_main is not None and not self.seen_main and bot.is_visible(self.enemy_main):
            self.seen_main = True
        nat = self.enemy_natural() if self.enemy_main is not None else None
        if nat is not None and bot.is_visible(nat):
            self.natural_seen_at = now
        if nat is not None and self.enemy_natural_at is None:
            if any(s.type_id in TOWNHALLS and s.position.distance_to(nat) < 3 for s in self.structures.values()):
                self.enemy_natural_at = round(now)

        self.peak_enemy_army_value = max(self.peak_enemy_army_value, self.enemy_army_value())
        if bot.new_second:  # often enough
            for p in bot.expansion_locations_list:
                if bot.is_visible(p):
                    self.location_seen[p] = now
            for p in self.hunt_points():
                if bot.is_visible(p):
                    self.location_seen[p] = now
        snapshot = self.snapshot()
        if config.EARLY_SCOUT and harmless_pool(snapshot):
            self._pool_excused = True
            self._remembered.discard(Signal.EARLY_POOL)
        snapshot.pool_excused = self._pool_excused
        snapshot.remembered = set(self._remembered)
        self._note_flood(snapshot)
        self.read = read_build(snapshot)
        if self.read.has(Signal.EARLY_POOL):
            self._pool_excused = False
        # A read that depends on what we can see right now flapped on and off every few seconds.
        # Once seen, keep it: a timing attack or air tech does not go away because we look away.
        self._remembered |= self.read.signals & STICKY_SIGNALS
        summary = self.read.summary()
        if summary != self._last_summary:
            log.info("[%s] build read: %s (%s)", bot.time_formatted, summary, "; ".join(self.read.reasons))
            self._last_summary = summary

    def _note_flood(self, snapshot: EnemySnapshot) -> None:
        """A flood of zerglings from three bases is read for a while after we last knew of so many: half of them die or run out
        of sight in the first seconds of a fight, and the next ones are on their way."""
        if flood_from_three(snapshot):
            self._flood_until = snapshot.time + config.FLOOD_THIRD_SECONDS
        snapshot.flood_until = self._flood_until

    def _remember_units(self) -> None:
        """All of them, also those that shoot at us from ground we can't see: the game shows where they stand."""
        now = self.bot.time
        phoenixes = {u.tag for u in self.bot.enemy_units if u.type_id == U.PHOENIX}
        lifted = bool(phoenixes) and not self.doubts.over and any(u.has_buff(BuffId.GRAVITONBEAM) for u in self.bot.units)
        self.doubts.look(now, phoenixes, lifted or U.STARGATE in self.first_seen)
        for u in self.bot.enemy_units:
            if u.type_id == U.PHOENIX and not self.doubts.over:
                continue
            self.first_seen.setdefault(u.type_id, now)
            self.units[u.tag] = Sighting(u.type_id, u.position, now, self._value(u.type_id), u.is_flying)
            if u.type_id not in WORKERS and u.type_id not in NOT_ARMY:
                self._note_position(u.tag, u.position)
                if not u.is_hallucination:
                    self.army_book[u.tag] = self.units[u.tag]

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

    @per_step
    def snapshot(self) -> EnemySnapshot:
        bot = self.bot
        race = "Unknown"
        if bot.enemy_race is not None and bot.enemy_race.value in RACE_NAMES:
            race = RACE_NAMES[bot.enemy_race.value]
        structures = Counter(s.type_id for s in self.structures.values())
        units = Counter(s.type_id for s in self.units.values())
        home = [th.position for th in bot.townhalls] or [bot.start_location]
        natural = getattr(bot, "natural", None) if config.CANNON_WATCH else None    # also before we have taken it
        near_us = Counter(
            s.type_id
            for s in self.structures.values()
            if (self._hidden(s) or (min(s.position.distance_to(h) for h in home) < 30
                                    or natural is not None and s.position.distance_to(natural) < config.CANNON_NEAR_NATURAL)
                and (self.enemy_main is None or s.position.distance_to(self.enemy_main) > 30))
            and not bot.unblock.handles(s.position)
        )
        workers_near = sum(
            1 for s in self.units.values()
            if s.type_id in WORKERS and s.last_seen > bot.time - 5
            and min(s.position.distance_to(h) for h in home) < 20
        )
        workers_away = sum(
            1 for s in self.units.values()
            if s.type_id in WORKERS and s.last_seen > bot.time - 4 and self.away_from_their_bases(s.position)
        )
        lings_away = sum(
            1 for s in self.units.values()
            if s.type_id == U.ZERGLING and s.last_seen > bot.time - 12 and self.away_from_their_bases(s.position)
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
            pool_over=self.pool_over,
        )

    def _hidden(self, s: Sighting) -> bool:
        """Production away from all of their bases, wherever that is: it is there for an attack.

        In 63 ladder games every other gateway, barracks, factory or stargate of the first five minutes stood
        within 18 cells of a base of theirs, and every hidden one at least 74 away.
        """
        return s.type_id in PRODUCTION and self.away_from_their_bases(s.position)

    def away_from_their_bases(self, where: Point2) -> bool:
        """More than config.HIDDEN_FROM from their main, their natural and every townhall of theirs we know.

        False while we don't know where they live. Units closer than this are at home, not on their way to us.
        """
        if self.enemy_main is None:
            return False
        bases = [self.enemy_main, self.enemy_natural()]
        bases += [b.position for b in self.structures.values() if b.type_id in TOWNHALLS]
        return all(b is None or where.distance_to(b) > config.HIDDEN_FROM for b in bases)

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

    @per_step
    def base_count(self) -> int:
        """Their bases that we know of and that still stand. In 14 test games this was right in 33 of 42 looks after 8:00 and
        never more than two short."""
        return sum(1 for s in self.structures.values() if s.type_id in TOWNHALLS and s.type_id not in LIFTED)

    @per_step
    def army_estimate(self) -> float:
        """Value of their whole army right now: every unit we have seen and not seen die, plus what we usually miss.

        Checked against ladder replays (research/finishing.md): this follows their real army closely, up and down.
        The biggest army ever seen does not go down when it dies, and a guess from the clock knows nothing about it.
        """
        now = self.bot.time
        return estimate_army([(s.value, now - s.last_seen) for s in self.army_book.values()])

    def army_seen(self) -> float:
        """The same without what they usually make in the time since we looked: only new sightings change it."""
        return estimate_army([(s.value, 0.0) for s in self.army_book.values()])

    def army_located(self, seconds: float = config.PRESS_LOCATED_SECONDS) -> bool:
        """Did we see a good part of the army we know of a moment ago? If not, it can be anywhere, also on its way to us."""
        known = sum(s.value for s in self.army_book.values())
        lately = self.bot.time - seconds
        return sum(s.value for s in self.army_book.values() if s.last_seen >= lately) >= config.PRESS_LOCATED * known

    def army_over_there(self) -> bool:
        """Was most of the army we know of on their half of the map when we saw it last? The first few in front of our base say
        nothing about how many come behind them."""
        ours, theirs = self.bot.start_location, self.enemy_main_guess
        known = sum(s.value for s in self.army_book.values())
        there = sum(s.value for s in self.army_book.values() if s.position.distance_to(theirs) < s.position.distance_to(ours))
        return known > 0 and there >= 0.5 * known

    def army_info_fresh(self) -> bool:
        """Have we looked at their army, main or natural lately? If not, an empty book means nothing."""
        now = self.bot.time
        looks = [s.last_seen for s in self.army_book.values()]
        looks += [self.location_seen.get(p, -999.0) for p in (self.enemy_main_guess, self.enemy_natural()) if p is not None]
        return now - max(looks) <= config.ARMY_INFO_SECONDS

    # ------------------------------------------------------------ probe scout --
    async def step(self) -> None:
        plan = self.bot.four_gate
        if not plan.on or plan.late:        # else we know whom we play, and two other probes are over there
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
        where = np.array([(s.position.x, s.position.y) for s in fighters])
        value = np.array([s.value for s in fighters])
        together = np.hypot(*(where[:, None] - where[None, :]).transpose(2, 0, 1)) < 12
        group = together[int((together @ value).argmax())]
        center = Point2(tuple(float(c) for c in where[group].mean(axis=0)))
        return center, float(value[group].sum()), max(s.last_seen for s, inside in zip(fighters, group) if inside)

    def could_be_at(self, where: Point2, max_age: float) -> float:
        """Value of the enemy fighters seen in the last `max_age` seconds that stand here, or had the time to walk here since."""
        now, total = self.bot.time, 0.0
        for s in self.units.values():
            ago = now - s.last_seen
            if s.type_id in WORKERS or s.type_id in NOT_ARMY or ago > max_age:
                continue
            if s.position.distance_to(where) <= 12 + self.pace(s.type_id) * ago:
                total += s.value
        return total

    def elsewhere(self, where: Point2, max_age: float, soon: float = 0.0) -> float:
        """Value of the enemy fighters seen in the last `max_age` seconds that can't be here `soon` seconds from now."""
        now = self.bot.time
        return sum(s.value for s in self.army_book.values() if now - s.last_seen <= max_age
                   and s.position.distance_to(where) > 12 + self.pace(s.type_id) * (now - s.last_seen + soon))

    def pace(self, type_id: U) -> float:
        """How many cells a second they can come closer, on open ground."""
        data = self.bot.game_data.units
        speed = 1.4 * data[type_id.value]._proto.movement_speed if type_id.value in data else 3.15
        if type_id in STIMMED and self.bot.time >= config.STIMPACK_FROM:
            speed *= 1.5
        return max(2.0, speed)      # sieged tanks can't walk now, but they will

    def whereabouts(self, max_age: float) -> list[tuple[Point2, float, float, float]]:
        """(where we last saw it, value, speed, seconds it may have been walking since) of the enemy fighters seen lately.

        At home they stay until we see them elsewhere, or see that the place is empty now.
        """
        bot, out = self.bot, []
        for s in self.units.values():
            ago = bot.time - s.last_seen
            if s.type_id in WORKERS or s.type_id in NOT_ARMY or ago > max_age:
                continue
            if ago > 0 and not self.away_from_their_bases(s.position) and not bot.is_visible(s.position):
                ago = 0.0
            out.append((s.position, s.value, self.pace(s.type_id), ago))
        return out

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
            if self._comes_closer(group, total, center, base) and not self.is_air_squad(s for _, s in group):
                if config.FIRST_ON_FOOT and len(bases) > 1 and flying_share(s for _, s in group) < 0.5:
                    base = self.bot.army.posts.first_on_foot(bases, center) or base
                return ComingArmy(base, center, total, max(s.last_seen for _, s in group))
            near = [unit for unit, close in zip(near, together[anchor]) if not close]
        return None

    def is_air_squad(self, group: Iterable[Sighting]) -> bool:
        """Flyers on their own, of an enemy whose army walks: a raid, whatever they are worth, and nobody comes behind them.

        In a test game three Banshees flew to one of our outer bases while the rest of their army stood 60 cells away. We took them for
        its front: all lookouts went home, 35 units walked to that base, and 10 seconds later the real push met 12 of them at the other one."""
        return (config.AIR_SQUADS and flying_share(group) >= config.AIR_SQUAD_SHARE
                and flying_share(self.army_book.values()) < config.AIR_FORCE_SHARE)

    def air_squad_at(self, center: Point2, max_age: float) -> bool:
        """The same for the enemies seen around this place a moment ago."""
        return self.is_air_squad(s for s in self.units.values() if self.bot.time - s.last_seen <= max_age
                                 and s.type_id not in WORKERS and s.type_id not in NOT_ARMY and s.position.distance_to(center) < 12)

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
