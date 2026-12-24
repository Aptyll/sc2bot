"""Game side of the army split (bot/split.py) and the rovers (bot/rovers.py).

Army.step() calls these every step. They only decide where units stand and walk while no big attack is on;
a big attack goes to Army._defend() with the whole army.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable
from typing import TYPE_CHECKING

from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId as Up
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.combat import Stance, strength_ratio
from bot.rovers import escape, pick_waypoint, waypoints
from bot.shots import loaded
from bot.split import Ground, arrival, divide, gathered, local_answer, match_posts, outer_bases, waiting_place
from bot.wall_planner import _walk_grid

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)

VISION_ROLES = {"tower", "poke", "picket", "rover"}
STATIC_THREATS = {U.PHOTONCANNON: 7.0, U.BUNKER: 7.0, U.SPINECRAWLER: 7.0, U.PLANETARYFORTRESS: 7.0}


class Posts:
    """Two halves of the army at our two outermost bases."""

    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self._ground: Ground | None = None
        self._ground_open = False            # was the mineral wall gone when we made it?
        self.bases = 0
        self._outer: dict[frozenset, list[int]] = {}      # these bases -> the nexus tags of the two outermost
        self.group: dict[int, int] = {}      # unit tag -> 0 or 1
        self.posts: list[Point2] = []
        self.facing: list[Point2] = []
        self.active = False
        self.middle: Point2 | None = None    # not split: where the whole army waits, between the two bases
        self._waited: Point2 | None = None   # the same a step ago
        self._middle_key: tuple | None = None
        self._middle: Point2 | None = None
        self._way_key: tuple | None = None
        self._way_between: list[tuple[float, float]] = []
        self.local = False                   # a raid is being handled by one half
        self._together_until = -99.0
        self.both: list[Point2] = []         # in front of our two outermost bases, also while everyone waits together
        self.exposed: Point2 | None = None   # their army could be at one post before our other half: everyone waits here
        self._exposed_at = self._watched_at = -99.0
        self.joins = 0                       # times a big attack brought both halves together
        self.raids = 0                       # times one half was enough
        self.their_place: Point2 | None = None      # where we saw most of their army last
        self.front: tuple[Point2, float, float] | None = None       # the first ones of it: (where, worth of all of it, seen at)
        self._looked_at = -99.0
        self._roads: dict[tuple, list[tuple[float, float]]] = {}
        self._to_base: dict[Point2, Callable[[Point2], float]] = {}  # base -> the walk to it from anywhere

    @property
    def ground(self) -> Ground:
        """Made again once the mineral wall in front of our third base is gone (Torches): made before, everything here thought for the
        rest of the game that two bases 37 cells apart were 76 apart."""
        bot = self.bot
        if self._ground is None or self._ground_open != bot.third_base.path_open:
            self._ground_open = bot.third_base.path_open
            self._ground = Ground(_walk_grid(bot), bot.start_location, bot.scouting.enemy_main_guess)
            self._roads, self._way_key, self._middle_key, self._outer, self._to_base = {}, None, None, {}, {}
        return self._ground

    def first_on_foot(self, bases: list[Point2], start: Point2) -> Point2 | None:
        """The base somebody walking from `start` gets to first, None where no way leads to any of them.

        On Torches and Persephone our main lies behind a cliff that faces the enemy. An army walking to our second base is closer to the
        main as the crow flies, and in a practice game all of ours left the opening of the second base for the main 5 s before the attack
        came through it. They met it one by one on the way back: 1,950 lost for 600 killed, from 4,325 against 4,350."""
        ground = self.ground
        for b in bases:
            if b not in self._to_base:
                self._to_base[b] = ground.walks_from(b)
        walks = {b: self._to_base[b](start) for b in bases}
        first = min(bases, key=walks.__getitem__)
        return first if math.isfinite(walks[first]) else None

    def outer(self, ready: bool = False) -> list[Unit]:
        """Our two outermost bases, most exposed first. A nexus being built counts (the easiest one to snipe) once the
        army is big enough to guard it. But not while their army could come: in three of three practice games a 4th base was
        begun just before a big push, and everyone left a good place for the middle of the map 5 s before contact.

        ready: only finished ones, if there are enough."""
        guard = self.army.army_supply() >= config.NEXUS_GUARD_SUPPLY
        halls = [h for h in self.bot.townhalls if h.is_ready or guard]
        done = [h for h in halls if h.is_ready]
        if config.TOGETHER_READY_ONLY and (ready or self.exposed is not None) and len(done) >= config.SPLIT_MIN_BASES:
            halls = done
        self.bases = len(halls)
        key = frozenset(h.tag for h in halls)
        if key not in self._outer:
            picks = outer_bases([h.position for h in halls], self.ground, config.SPLIT_COVER_RADIUS)
            self._outer[key] = [halls[i].tag for i in picks]
        # Fresh unit objects every step: python-sc2 distances are wrong for units kept from an earlier step.
        return [h for t in self._outer[key] for h in halls if h.tag == t]

    def _post(self, base: Unit) -> tuple[Point2, Point2]:
        """(where to stand, which way to look): on the attack path in front of the base, in reach of its batteries."""
        bot = self.bot
        path = self.ground.path_to_enemy(base.position)
        ahead = Point2(path[min(8, len(path) - 1)]) if path else base.position.towards(bot.scouting.enemy_main_guess, 7)
        facing = Point2(path[min(20, len(path) - 1)]) if len(path) > 9 else bot.scouting.enemy_main_guess
        static = bot.structures.of_type({U.SHIELDBATTERY, U.PHOTONCANNON}).ready.closer_than(13, base)
        static = static.of_type(U.SHIELDBATTERY) or static
        if static:
            center = static.center
            ahead = center.towards(ahead, min(3.0, center.distance_to(ahead)))
        return ahead, facing

    def refresh(self, army: Units) -> None:
        bot = self.bot
        self._waited, self.middle = self.middle, None
        floor = 2 * config.SPLIT_MIN_GROUP - (3 if self.active else 0)
        outer = self.outer()
        home = (config.SPLIT_ARMY and bot.time >= config.SPLIT_FROM and self.army.mode.value == "defend"
                and len(outer) == 2 and self.bases >= config.SPLIT_MIN_BASES)
        lead = config.SPLIT_KEEP_LEAD if self.active else config.SPLIT_LEAD
        on = home and army.amount >= floor and self.army.value(army) >= lead * self.enemy_estimate()
        spots = [self._post(b) for b in outer] if home else []
        self.both = [s[0] for s in spots]
        exposed = None
        if home and config.TOGETHER:
            # Always the posts of finished bases. A new nexus that counted only while nobody was waiting together brought everyone
            # together, and without it they went apart again: to and fro every nine seconds.
            exposed = self._watch(self.both if all(b.is_ready for b in outer) else [self._post(b)[0] for b in self.outer(ready=True)], army)
        if exposed is not None:
            on, self.middle = False, exposed
        elif home and not on:
            self.middle = self._between(outer)
        if on != self.active:
            log.info("[%s] army split %s (%d units, %d bases)", bot.time_formatted, "on" if on else "off",
                     army.amount, bot.townhalls.amount)
        self.active = on
        if not on:
            self.group, self.posts, self.local = {}, [], False
            return
        posts = [s[0] for s in spots]
        if self.posts and match_posts(self.posts, posts):
            self.group = {t: 1 - g for t, g in self.group.items()}
        if not self.posts or max(a.distance_to(b) for a, b in zip(self.posts, posts)) > 6:
            log.info("[%s] army posts: (%.0f, %.0f) and (%.0f, %.0f)", bot.time_formatted, *posts[0], *posts[1])
        self.posts, self.facing = posts, [s[1] for s in spots]
        tags = army.tags
        current = {t: g for t, g in self.group.items() if t in tags}
        self.group = divide([(u.tag, u.type_id.name, u.position) for u in army], posts, current)

    def _watch(self, posts: list[Point2], army: Units) -> Point2 | None:
        """Where everyone waits while their army could be at one of the two posts before our other half. Looked at once a second."""
        now = self.bot.time
        if now - self._watched_at < 1.0:
            return self.exposed
        self._watched_at = now
        where = self._waiting_place(posts, army)
        if where is not None:
            self._exposed_at = now
            stands = self._stands()
            if stands is not None and where.distance_to(stands) <= config.TOGETHER_STEP and where not in posts:
                where = stands
            if where != self.exposed:
                self.exposed = where
                log.info("[%s] everyone to (%.0f, %.0f)", self.bot.time_formatted, *where)
        elif now - self._exposed_at > config.TOGETHER_HOLD:
            self.exposed = None
        return self.exposed

    def _stands(self) -> Point2 | None:
        """Where everyone waits already, if they are together."""
        return self.exposed or (self._waited if config.ONE_PLACE else None)

    def _waiting_place(self, posts: list[Point2], army: Units) -> Point2 | None:
        enough = config.TOGETHER_SHARE * self.army.value(army)
        theirs = self._their_army(enough)
        if not theirs or sum(value for _, value, _, _ in theirs) < enough:
            return None
        places, values, speeds, ages = zip(*theirs)
        stands, ground = self._stands(), self.ground
        between, here, *walks = ground.walks(posts[0], [posts[1], stands or posts[0], *places])
        times = [arrival(w, speeds, ages, values, enough) for w in (walks, ground.walks(posts[1], list(places)))]
        gain = config.TOGETHER_GAIN if config.ONE_PLACE else 0.0
        far = waiting_place(*times, between, config.TOGETHER_SPARE, config.TOGETHER_MARGIN, min(here, between) if stands is not None else None, gain)
        if far is None:
            return None
        if self.exposed is None:
            log.info("[%s] their army could be at our posts (%.0f, %.0f) and (%.0f, %.0f) in %.0f and %.0f s, they are %.0f apart",
                     self.bot.time_formatted, *posts[0], *posts[1], *times, between)
        if stands is not None and (far == min(here, between) or config.ONE_PLACE and gathered(
                [u.position for u in army], stands, config.TOGETHER_ROOM, 0.5) and arrival(
                ground.walks(stands, list(places)), speeds, ages, values, enough) < config.TOGETHER_TOO_LATE):
            return stands
        if min(far, between - far) < config.TOGETHER_SNAP:
            return posts[0 if far <= between - far else 1]      # room for an arc is there, not beside the nexus
        way = self._way(posts[0], posts[1])
        return Point2(way[round(far / between * (len(way) - 1))]) if way else posts[0 if times[0] < times[1] else 1]

    def _their_army(self, enough: float) -> list[tuple[Point2, float, float, float]]:
        """(where, value, speed, seconds it may have been walking since) of every enemy fighter that counts.

        The place and the time of the last sighting of a group are not enough: in a practice game a few Medivacs still stood
        in sight while 60 others had been walking towards us for 8 seconds, and they met half of our army.
        """
        scouting, now = self.bot.scouting, self.bot.time
        coming = scouting.incoming_army()
        front = (coming.center, coming.last_seen) if coming is not None else None
        if front is None:
            seen = scouting.enemy_army_cluster(max_age=config.TOGETHER_FRONT_SEEN)
            if (seen is not None and seen[1] >= config.TOGETHER_FRONT * enough
                    and not scouting.air_squad_at(seen[0], config.TOGETHER_FRONT_SEEN)):
                front = seen[0], seen[2]
        if front is not None:
            # Often only the front of it is in sight. Two practice pushes arrived while we still believed in the place where we had
            # seen the rest half a minute earlier. Whoever had the time to walk there is there.
            where, at = front
            value = scouting.could_be_at(where, config.TOGETHER_REMEMBER)
            if value >= enough:
                self.front = where, value, now
                return [(where, value, self._their_pace(where), now - at)]
        return scouting.whereabouts(config.TOGETHER_MEMORY)

    def behind(self, group: list[Unit]) -> float:
        """What comes behind these few: their whole army, if they are the front of it. Half of our army once left its place for the
        first 12 of 71, and met the others alone."""
        if self.front is None or self.bot.time - self.front[2] > config.TOGETHER_FRONT_SEEN:
            return 0.0
        where, value, _ = self.front
        return value if min(e.position.distance_to(where) for e in group) < config.TOGETHER_FRONT_NEAR else 0.0

    def _their_pace(self, center: Point2) -> float:
        """Cells a second of the typical unit there."""
        scouting = self.bot.scouting
        speeds = sorted(scouting.pace(s.type_id) for s in scouting.units.values() if s.position.distance_to(center) < 12)
        return speeds[len(speeds) // 2] if speeds else 3.15

    def enemy_estimate(self) -> float:
        """Value of their army: what we saw in the last minute, most of the biggest we ever saw, what is normal for the time, or
        what we think they have by now, whichever is most.

        The last one counts what they made since we looked. Without it our army split up at 5:35 because of an army we had seen
        half a minute before (1,875). They had 2,600 by then, came at 6:10, and met one half after the other."""
        sc = self.bot.scouting
        expected = config.SPLIT_EXPECTED_PER_MINUTE * max(0.0, self.bot.time / 60 - 3)
        guess = sc.army_estimate() if config.SPLIT_GUESS else 0.0
        return max(sc.enemy_army_value(), 0.7 * sc.peak_enemy_army_value, expected, guess)

    def road(self, post: Point2) -> list[tuple[float, float]]:
        """The way their army takes to this place, from the place on, a point per cell: from where we last saw most of it, or from
        their main while we don't know where it is."""
        now = self.bot.time
        if now - self._looked_at >= 1.0:
            self._looked_at = now
            cluster = self.bot.scouting.enemy_army_cluster(max_age=config.THEIR_ROAD_MEMORY)
            least = max(config.INCOMING_VALUE, config.ROAD_SHARE * self.army.value(self.army.units()))
            if cluster is None or cluster[1] < least:
                self.their_place = None
            elif self.their_place is None or self.their_place.distance_to(cluster[0]) > config.ROAD_STEP:
                self.their_place = cluster[0]
        if self.their_place is None:
            return self.ground.path_to_enemy(post)
        key = (post.rounded, self.their_place)
        if key not in self._roads:
            if len(self._roads) >= 12:
                self._roads.clear()
            self._roads[key] = self.ground.walk_between(post, self.their_place)
        return self._roads[key] or self.ground.path_to_enemy(post)

    def facing_to(self, post: Point2) -> Point2 | None:
        """Where they come from: a point on their road some way in front of this place."""
        road = self.road(post)
        return Point2(road[min(config.ROAD_AHEAD, len(road) - 1)]) if len(road) > 6 else None

    def _way(self, a: Point2, b: Point2) -> list[tuple[float, float]]:
        if (a, b) != self._way_key:
            self._way_key, self._way_between = (a, b), self.ground.walk_between(a, b)
        return self._way_between

    def _between(self, outer: list[Unit]) -> Point2 | None:
        key = tuple(b.tag for b in outer)
        if key != self._middle_key:
            self._middle_key = key
            path = self._way(self._post(outer[0])[0], self._post(outer[1])[0])
            self._middle = Point2(path[len(path) // 2]) if path else None
            if self._middle is not None:
                log.info("[%s] army waits between the outer bases at (%.0f, %.0f), %d from each",
                         self.bot.time_formatted, *self._middle, len(path) // 2)
        return self._middle

    def reinforce_point(self) -> Point2 | None:
        """New units warp in at the smaller half."""
        if not self.active or not self.posts:
            return self.middle
        ones = sum(self.group.values())
        return self.posts[1 if ones * 2 < len(self.group) else 0]

    def _strength(self, half: Units, enemies: list[Unit]) -> float:
        army = self.army
        n = len(enemies)
        center = Point2((sum(e.position.x for e in enemies) / n, sum(e.position.y for e in enemies) / n))
        # Armies walk in a line: count everything seen lately behind the first few, or we join up too late.
        known = {e.tag: e for e in army._enemies_around(center, radius=26.0, memory=20.0)}
        known.update({e.tag: e for e in enemies})
        foes = list(known.values())
        together = {u.tag: u for u in army._body(half)}
        together.update({u.tag: u for u in half if u.distance_to(center) < 13})
        body = list(together.values())
        static = army._static_side(center, foes)
        return strength_ratio(army._side(body, foes).plus(static.dps, static.hp), army._side(foes, body))

    def run(self, army: Units, threats: Units) -> bool:
        """Position both halves. False: not split right now, the caller handles the whole army."""
        bot, a = self.bot, self.army
        self.refresh(army)
        if not self.active:
            return False
        halves = [army.filter(lambda u, g=g: self.group.get(u.tag) == g) for g in (0, 1)]
        mine: list[list[Unit]] = [[], []]
        for e in threats:
            mine[0 if e.distance_to(self.posts[0]) <= e.distance_to(self.posts[1]) else 1].append(e)
        if threats:
            ratios = [self._strength(h, m) if m else None for h, m in zip(halves, mine)]
            if bot.time < self._together_until or not local_answer(
                    ratios, self.local, config.SPLIT_WIN_RATIO, config.SPLIT_KEEP_RATIO):
                self._join(ratios)
                return False
            if not self.local:
                self.raids += 1
                log.info("[%s] raid: one half handles it (strength %s)", bot.time_formatted,
                         [None if r is None else round(r, 1) for r in ratios])
            self.local = True
        else:
            self.local = False
            if bot.time < self._together_until:
                return False
            if bot.scouting.siege_threats():
                # Tanks or lurkers setting up beat one half; the caller breaks them with everyone.
                self._join([])
                return False
            coming = self._coming()
            if coming:
                where = coming[0].position
                near = 0 if where.distance_to(self.posts[0]) <= where.distance_to(self.posts[1]) else 1
                ratio = self._strength(halves[near], coming)
                if ratio < config.SPLIT_WIN_RATIO:
                    self._join([ratio])
                    return False
        # The stance belongs to a defence with the whole army.
        a.stance, a.strongpoint = Stance.HOLD, None
        alert = [a._intel_target(h) if h else None for h in halves] if not threats else [None, None]
        for g, half in enumerate(halves):
            if not half:
                continue
            post = self.posts[g]
            if mine[g]:
                target = min(mine[g], key=lambda e: e.distance_to(post)).position
                if a.answer.on or a.answer.early(half):
                    answered = a.answer.send(half, mine[g], post, post, key=g)
                    half, target = answered.rest, answered.target
                    if target is None or not half:    # only a raid, and a squad deals with it
                        if half:
                            a.stay(half, post, self.facing[g], g, tethered=a.stands_fast())
                        continue
                a._micro(half, target, post, name=f"half {g + 1}")
                continue
            spot = alert[g]
            if spot is not None and spot.distance_to(post) <= spot.distance_to(self.posts[1 - g]):
                a._micro(half, spot, post, name=f"half {g + 1}")
            elif a.enemy_fighters().closer_than(9, post):
                a._micro(half, post, post, name=f"half {g + 1}")
            else:
                a._formation(half, post, self.facing[g], g)
        return True

    def _coming(self) -> list[Unit]:
        """Their main group, if we saw it near our bases lately. Out of sight for a moment is not gone:
        splitting again while it sits next to a base is how one half got caught alone in staged games."""
        cluster = self.bot.scouting.enemy_army_cluster(max_age=30.0)
        if cluster is None or cluster[1] < 300:
            return []
        if self.bot.townhalls.closest_distance_to(cluster[0]) > config.INCOMING_RADIUS:
            return []
        return self.army._enemies_around(cluster[0], radius=14.0, memory=30.0)

    def _join(self, ratios: list[float | None]) -> None:
        now = self.bot.time
        if now >= self._together_until:
            self.joins += 1
            log.info("[%s] army joins up: one half is not enough (strength %s)", self.bot.time_formatted,
                     [None if r is None else round(r, 1) for r in ratios])
        self._together_until = now + config.SPLIT_REJOIN_SECONDS
        self.local = False


class RoverDuty:
    """Moves the rovers and gives the other lookouts their blink escape."""

    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self._sides: list[list[Point2]] | None = None
        self.side: dict[int, int] = {}                       # rover tag -> 0 left, 1 right
        self._goal: dict[int, tuple[Point2, float]] = {}     # rover tag -> (waypoint, since)
        self._hot: list[tuple[Point2, float]] = []           # places we had to leave, until when
        self._resting: set[int] = set()
        self.blinks = 0
        self.lost = 0

    def sides(self) -> list[list[Point2]]:
        if self._sides is None:
            bot = self.bot
            self._sides = waypoints(bot.scouting.hunt_points(), self.army.posts.ground, bot.start_location,
                                    bot.scouting.enemy_main_guess, *config.ROVER_BAND)
            log.info("[%s] rovers: %d places on the left, %d on the right", bot.time_formatted,
                     len(self._sides[0]), len(self._sides[1]))
        return self._sides

    def seen_share(self, seconds: float = 30.0) -> float:
        """Share of the places in the middle of the map we have looked at in the last `seconds`."""
        points = [p for side in self.sides() for p in side]
        seen = self.bot.scouting.location_seen
        now = self.bot.time
        return sum(now - seen.get(p, -999.0) <= seconds for p in points) / len(points) if points else 0.0

    def on_unit_destroyed(self, tag: int) -> None:
        if self.side.pop(tag, None) is not None:
            self.lost += 1
            self._goal.pop(tag, None)
            self._resting.discard(tag)

    def _drop(self, tag: int) -> None:
        self.side.pop(tag, None)
        self._goal.pop(tag, None)
        self._resting.discard(tag)
        if self.army.detached.get(tag) == "rover":
            del self.army.detached[tag]

    def run(self, everyone_home: bool) -> None:
        bot, a = self.bot, self.army
        for tag in [t for t in self.side if a.detached.get(t) != "rover"]:
            self._drop(tag)
        stalkers = a.units().of_type(U.STALKER)
        if not config.ROVERS or everyone_home or a.mode.value == "attack" or bot.time < config.ROVERS_FROM:
            for tag in list(self.side):
                self._drop(tag)
                a.send_home(tag)
            return
        wanted = sum(stalkers.amount >= n for n in config.ROVER_STALKERS)
        while len(self.side) > wanted:
            tag = next(iter(self.side))
            self._drop(tag)
            a.send_home(tag)
        for side in (0, 1):
            if len(self.side) >= wanted:
                break
            if side in self.side.values() or not self.sides()[side]:
                continue
            free = stalkers.filter(lambda u: a.detached.get(u.tag) in (None, "picket")
                                   and u.shield > 0.7 * u.shield_max and not a.on_watch(u.tag))
            if a.vision_room() <= 0:
                free = free.filter(lambda u: a.detached.get(u.tag) == "picket")
            if not free:
                break
            goal = pick_waypoint(bot.start_location, self.sides()[side], bot.scouting.location_seen, bot.time, [])
            pick = free.closest_to(goal)
            a.detached[pick.tag] = "rover"
            self.side[pick.tag] = side
            log.info("[%s] rover out on the %s", bot.time_formatted, "right" if side else "left")
        self._hot = [h for h in self._hot if h[1] > bot.time]
        for tag in list(self.side):
            u = stalkers.find_by_tag(tag)
            if u is None:
                self._drop(tag)
            else:
                self._rove(u)

    def danger(self, u: Unit) -> Units:
        """Enemies near enough to matter, armed buildings included."""
        near = self.army.enemy_fighters().closer_than(config.ROVER_SIGHT, u)
        static = self.bot.enemy_structures.filter(lambda s: s.type_id in STATIC_THREATS and s.distance_to(u) < 10)
        return near + static

    def leave(self, u: Unit, danger: Units) -> None:
        """Get away: blink once they are about to shoot (or already do), otherwise walk."""
        bot, a = self.bot, self.army
        foes = [(e.position, STATIC_THREATS.get(e.type_id) or
                 max(e.air_range if u.is_flying else e.ground_range, 1.0) + e.radius + u.radius) for e in danger]
        gap = min(e.distance_to(u) - r for e, (_, r) in zip(danger, foes))
        if (gap < 1.5 and bot.already_pending_upgrade(Up.BLINKTECH) == 1
                and bot.time >= a._blink_ready.get(u.tag, 0)):
            spot = escape(u.position, foes, a.posts.ground, 7.8,
                          lambda p: self._standable(p) and bot.is_visible(Point2(p)))
            if spot is not None:
                u(AbilityId.EFFECT_BLINK_STALKER, Point2(spot))
                a._blink_ready[u.tag] = bot.time + config.BLINK_COOLDOWN
                self.blinks += 1
                return
        spot = escape(u.position, foes, a.posts.ground, 5.0, self._standable)
        u.move(Point2(spot) if spot is not None else a.rally_point())

    def _standable(self, p: tuple[float, float]) -> bool:
        q = Point2(p)
        return self.bot.in_map_bounds(q) and self.bot.in_pathing_grid(q)

    def _rove(self, u: Unit) -> None:
        bot, a = self.bot, self.army
        now = bot.time
        danger = self.danger(u)
        if danger and a.value(danger) > config.PICKET_FLEE_RATIO * a.value([u]) or (danger and u.shield < 0.3 * u.shield_max):
            self._hot.append((danger.center, now + config.ROVER_COOL_OFF))
            self._goal.pop(u.tag, None)
            self.leave(u, danger)
            return
        if danger:
            in_range = danger.filter(lambda e: u.target_in_range(e))
            if loaded(u):
                u.attack(min(in_range, key=lambda e: e.health + e.shield) if in_range else danger.closest_to(u))
            elif danger.closest_to(u).ground_range < u.ground_range:
                u.move(u.position.towards(danger.closest_to(u).position, -2))
            return
        if u.tag in self._resting or u.shield < 0.4 * u.shield_max:
            self._resting.add(u.tag)
            if u.shield >= 0.8 * u.shield_max:
                self._resting.discard(u.tag)
            else:
                spot = a.posts.posts[self._near_post(u)] if a.posts.posts else a.rally_point()
                if u.distance_to(spot) > 4:
                    u.move(spot)
                return
        goal, since = self._goal.get(u.tag, (None, 0.0))
        if goal is None or u.distance_to(goal) < 4 or now - since > 30:
            if goal is not None:
                bot.scouting.location_seen[goal] = now
            goal = pick_waypoint(u.position, self.sides()[self.side[u.tag]], bot.scouting.location_seen, now, self._avoid())
            if goal is None:
                goal = a.rally_point()
            self._goal[u.tag] = (goal, now)
        if not u.is_moving or not isinstance(u.order_target, Point2) or u.order_target.distance_to(goal) > 1:
            u.move(goal)

    def _near_post(self, u: Unit) -> int:
        posts = self.army.posts.posts
        return min(range(len(posts)), key=lambda i: math.dist(u.position, posts[i]))

    def _avoid(self) -> list[tuple[Point2, float]]:
        """Stay out of their bases, of the last known place of their army, and of places we just fled."""
        bot = self.bot
        out = [(p, 14.0) for p, _ in self._hot]
        cluster = bot.scouting.enemy_army_cluster(max_age=20.0)
        if cluster is not None and cluster[1] >= 300:
            out.append((cluster[0], 15.0))
        out += [(s.position, 12.0) for s in bot.scouting.structures.values()]
        return out
