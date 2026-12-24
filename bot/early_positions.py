"""Where the first units stand, before about 6:30.

Early attacks reach a Protoss on two bases in three ways, so there are three answers:

- On the ground through the natural's opening (lings, roaches, marines and marauders, hellions,
  gateway pushes, tank pushes): the army stands in an arc just behind that opening, zealots nearest
  the gap, stalkers behind them, sentries at the back.
- Over the main's cliff (reapers): one stalker stands beside the main mineral line, on the side
  where a cliff jumper gets in soonest.
- By air into the mineral line (oracle, banshee, drops): the same stalker, which shoots up.

One reaper is the guard's job alone: the army only leaves the choke for something the guard can't
beat. Against Terran as many stalkers go as the raid needs, and the army leaves it to them
(`guards_by_need`). Research and arrival times: research/early-attacks.md.

Everything comes from the pathing grid, no per-map data. The functions at the top are pure (numpy
only) and tested on real map grids in tests/test_early_positions.py.
"""

from __future__ import annotations

import heapq
import logging
import math
from typing import TYPE_CHECKING

import numpy as np
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.units import Units

from bot import config
from bot.build_read import WORKERS, Signal
from bot.per_step import per_step
from bot.wall import Cell, _footprint, bfs, nearest_walkable

if TYPE_CHECKING:
    from bot.gate import Stage
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

STALKER = 175.0         # what one costs
BEATS_A_STALKER = {U.BANSHEE}
HOP = 5                 # a reaper crosses a cliff at most about this many cells wide
DEPTHS = {"front": 2, "mid": 4, "back": 6}  # steps behind the opening


# ------------------------------------------------------------------ pure --
def roomy(walk: np.ndarray) -> np.ndarray:
    """Cells with all eight neighbours walkable: a stalker fits there without hugging a cliff or a patch."""
    out = np.zeros_like(walk)
    out[1:-1, 1:-1] = np.logical_and.reduce(
        [walk[1 + dy:walk.shape[0] - 1 + dy, 1 + dx:walk.shape[1] - 1 + dx] for dy in (-1, 0, 1) for dx in (-1, 0, 1)])
    return out


def _cells(cells: list[Cell], shape: tuple[int, int]) -> np.ndarray:
    out = np.zeros(shape, dtype=bool)
    for x, y in cells:
        out[y, x] = True
    return out


def ground_distance(dist: np.ndarray, p: tuple[float, float]) -> float:
    """Read a bfs() grid at a base: its centre can be unwalkable (nexus), so use the nearest walkable cell."""
    c = nearest_walkable(dist >= 0, (int(p[0]), int(p[1])), radius=8)
    return float("inf") if c is None else float(dist[c[1], c[0]])


def inside_choke(walk: np.ndarray, natural: tuple[float, float], line: list[Cell], openings: list[Cell]) -> np.ndarray:
    """Steps from the opening for every cell on our side of the choke line (-1 elsewhere)."""
    closed = walk.copy()
    for x, y in line:
        closed[y, x] = False
    ours = bfs(closed, [(int(natural[0]), int(natural[1]))]) >= 0
    for x, y in line:
        ours[y, x] = True
    # A line can leave thin pockets on the far side: nobody stands further out than the line itself.
    reach = max(math.dist((x + 0.5, y + 0.5), natural) for x, y in openings)
    ys, xs = np.nonzero(ours)
    for x, y in zip(xs.tolist(), ys.tolist()):
        if math.dist((x + 0.5, y + 0.5), natural) > reach:
            ours[y, x] = False
    for x, y in openings:
        ours[y, x] = True
    depth = bfs(ours, list(openings))
    depth[~roomy(walk)] = -1
    for x, y in line:
        depth[y, x] = -1  # nobody stands in the opening itself
    return depth


def arc_slots(depth: np.ndarray, middle: tuple[float, float], groups: list[tuple[int, int]], spacing: float,
              free=lambda x, y: True) -> list[list[Point2]]:
    """Standing spots behind an opening. groups: (units, wanted depth), front first.

    Following the depth grid bends each row around the opening, so every unit can shoot at whatever
    comes through it. Spots are at least `spacing` apart.
    """
    ys, xs = np.nonzero((depth >= 2) & (depth <= 12))
    cells = [(int(x), int(y)) for x, y in zip(xs, ys) if free(int(x), int(y))]
    taken: list[tuple[float, float]] = []
    out = []
    for count, want in groups:
        # Deeper is a smaller miss than closer: overflow goes to the back.
        def score(c: Cell) -> float:
            miss = int(depth[c[1], c[0]]) - want
            return (miss if miss >= 0 else -2.0 * miss) * 1.5 + 0.8 * math.dist((c[0] + 0.5, c[1] + 0.5), middle)

        slots = []
        for c in sorted(cells, key=score):
            if len(slots) >= count:
                break
            p = (c[0] + 0.5, c[1] + 0.5)
            if all(math.dist(p, t) >= spacing for t in taken):
                taken.append(p)
                slots.append(Point2(p))
        out.append(slots)
    return out


def cliff_entry(walk: np.ndarray, main: tuple[float, float], enemy: tuple[float, float], ramp: list[Cell],
                target: tuple[float, float]) -> Point2 | None:
    """Where a reaper from the enemy base first sets foot in our main on its shortest way to `target`.

    Shortest path over the grid, walking or hopping over unwalkable strips up to HOP wide. The ramp counts
    too: on some maps it is the quickest way in even for a reaper. ramp: its cells, closed to tell the main
    from the rest. Checked against a real reaper on 8 maps (research/early-attacks.md).
    """
    closed = walk.copy()
    for x, y in ramp:
        closed[y - 1:y + 2, x - 1:x + 2] = False
    inside = bfs(closed, [(int(main[0]), int(main[1]))]) >= 0
    start = nearest_walkable(walk, (int(enemy[0]), int(enemy[1])))
    goal = nearest_walkable(walk, (int(target[0]), int(target[1])))
    if start is None or goal is None:
        return None
    h, w = walk.shape
    interior = roomy(walk)
    steps = [(dx, dy, math.hypot(dx, dy)) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
    hops = [(dx, dy, math.hypot(dx, dy)) for dx in range(-HOP, HOP + 1) for dy in range(-HOP, HOP + 1)
            if 1.5 < math.hypot(dx, dy) <= HOP]
    cost = {start: 0.0}
    came: dict[Cell, Cell] = {}
    heap = [(math.dist(start, goal), start)]
    done = set()
    while heap:
        _, c = heapq.heappop(heap)
        if c in done:
            continue
        done.add(c)
        if c == goal:
            break
        x, y = c
        for dx, dy, d in steps if interior[y, x] else steps + hops:
            nx, ny = x + dx, y + dy
            if not (0 <= nx < w and 0 <= ny < h) or not walk[ny, nx]:
                continue
            if d > 1.5 and walk[y + round(dy / 2), x + round(dx / 2)]:
                continue  # nothing to hop over
            new = cost[c] + d
            if new < cost.get((nx, ny), float("inf")):
                cost[(nx, ny)] = new
                came[(nx, ny)] = c
                heapq.heappush(heap, (new + math.dist((nx, ny), goal), (nx, ny)))
    if goal not in done:
        return None
    c = entry = goal
    while c in came:  # walk back out of the main
        if not inside[c[1], c[0]]:
            break
        entry = c
        c = came[c]
    return Point2((entry[0] + 0.5, entry[1] + 0.5))


def guard_spot(walk: np.ndarray, nexus: tuple[float, float], minerals: list[tuple[float, float]],
               geysers: list[tuple[float, float]], entry: tuple[float, float]) -> Point2 | None:
    """Beside the mineral line on the entry's side: every patch in stalker reach, out of the probes' way."""
    # The middle of the probes' lanes, halfway between nexus and patches: behind the patches is too far out.
    cx = (sum(m[0] for m in minerals) / len(minerals) + nexus[0]) / 2
    cy = (sum(m[1] for m in minerals) / len(minerals) + nexus[1]) / 2
    reach = bfs(walk, [(int(nexus[0]), int(nexus[1]))])
    reach[~roomy(walk)] = -1
    h, w = walk.shape
    best, best_cost = None, float("inf")
    for y in range(max(0, int(cy) - 9), min(h, int(cy) + 10)):
        for x in range(max(0, int(cx) - 9), min(w, int(cx) + 10)):
            p = (x + 0.5, y + 0.5)
            if not 0 <= reach[y, x] < 25 or math.dist(p, nexus) < 4.0:
                continue
            if any(_segment_distance(p, nexus, m) < 1.8 for m in [*minerals, *geysers]):
                continue  # in the mining paths, or squeezed between patches
            far = max(math.dist(p, m) for m in minerals)
            cost = math.dist(p, entry) + 2.0 * math.dist(p, (cx, cy)) + 3.0 * max(0.0, far - 10.0)
            if cost < best_cost:
                best, best_cost = Point2(p), cost
    return best


def _segment_distance(p, a, b) -> float:
    vx, vy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / (vx * vx + vy * vy)))
    return math.dist(p, (a[0] + t * vx, a[1] + t * vy))


def guards_wanted(race: str, time: float, stalkers: int, air: bool) -> int:
    """Stalkers kept beside the main mineral line.

    Terran, or a Random player we haven't seen yet: from the first stalker, because reapers arrive around
    then. Protoss: from the time a proxied oracle can arrive. Zerg: early attacks walk, so none.
    Air tech or air units seen: one against any race, two once we can spare them.
    """
    if stalkers == 0 or time >= config.EARLY_POSITIONS_UNTIL:
        return 0
    if air:
        return 2 if stalkers >= 6 else 1
    if race == "Zerg":
        return 0
    if race == "Protoss" and (time < config.ORACLE_GUARD_FROM or stalkers < 2):
        return 0
    return 1


def guards_by_need(posted: int, raid: float, front: float, ours: float, pressing: float = 0.0, pack: int = 1) -> int | None:
    """Against Terran: how many stalkers stay in the main. None: everybody goes there.

    posted: how many stand there without a raid. raid: what came into our main is worth, front: what stands in front of our bases,
    pressing: those of them who are at our buildings already, ours: our whole army. pack: fewer than this only die there.
    """
    if not raid:
        return 0 if front > config.GUARD_JOINS_VALUE else posted
    need = max(pack, posted, math.ceil(config.GUARD_NEED * raid / STALKER))
    spare = int(max(0.0, ours - config.GUARD_FRONT * front) // STALKER)
    if spare >= need:
        return need
    if pack > 1:
        return spare if spare >= pack else None if raid > pressing else 0
    return None if raid > front else spare


# ------------------------------------------------------------------- bot --
class EarlyPositions:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.enemy_dist: np.ndarray | None = None   # ground steps to the enemy start
        self._enemy_walks: dict[int, float] = {}    # the same from each of our bases
        self.depth: np.ndarray | None = None        # steps behind the natural's opening
        self.middle: Point2 | None = None           # centre of the opening
        self.ramp: tuple[np.ndarray, Point2] | None = None    # the same two for the top of our ramp
        self.entry: Point2 | None = None            # where a reaper jumps into our main
        self.spot: Point2 | None = None             # where the guard stands
        self.guards: set[int] = set()
        self._helpers: set[int] = set()             # stalkers that shoot an intruder next to them along with the guards
        self._needed = (0, -99.0)                   # how many the last raid took, and when it was last seen
        self._front = 0                             # tag of the front base

    def on_start(self) -> None:
        bot = self.bot
        walk = bot.game_info.pathing_grid.data_numpy.astype(bool).copy()
        start, enemy = bot.start_location, bot.enemy_start_locations[0]
        for p in (start, enemy):  # start townhalls are unwalkable in the grid
            walk[int(p.y) - 3:int(p.y) + 3, int(p.x) - 3:int(p.x) + 3] = True
        for m in bot.mineral_field:
            walk[int(m.position.y), int(m.position.x) - 1:int(m.position.x) + 1] = False
        self.enemy_dist = bfs(walk, [(int(enemy.x), int(enemy.y))])
        wall = bot.wall
        if wall is not None and wall.line and bot.natural is not None:
            gap = wall.gap or wall.line
            self.depth = inside_choke(walk, bot.natural, wall.line, gap)
            self.middle = Point2((sum(x for x, _ in gap) / len(gap) + 0.5, sum(y for _, y in gap) / len(gap) + 0.5))
        self.ramp = self._top_of_ramp(walk)
        minerals = [m.position for m in bot.mineral_field.closer_than(10, start)]
        if minerals:
            center = Point2((sum(m.x for m in minerals) / len(minerals), sum(m.y for m in minerals) / len(minerals)))
            ramp = bot.main_base_ramp
            cells = [(int(p.x), int(p.y)) for p in ramp.points]
            self.entry = cliff_entry(walk, start, enemy, cells, center)
            geysers = [g.position for g in bot.vespene_geyser.closer_than(10, start)]
            self.spot = guard_spot(walk, start, minerals, geysers, self.entry or enemy)
        log.info("early positions: choke %s, cliff entry %s, guard at %s", self.middle, self.entry, self.spot)

    def _top_of_ramp(self, walk: np.ndarray) -> tuple[np.ndarray, Point2] | None:
        """Steps from the upper end of our ramp into the main, and that upper end."""
        ramp = self.bot.main_base_ramp
        closed = walk.copy()
        for p in ramp.points:
            closed[int(p.y), int(p.x)] = False
        top = ramp.top_center
        depth = bfs(closed, [(int(p.x), int(p.y)) for p in ramp.upper])
        depth[~roomy(walk)] = -1
        return depth, Point2((top.x + 0.5, top.y + 0.5))

    def narrow(self, gate: Stage) -> None:
        """One more pylon closes a part of the opening (bot/gate.py): stand behind what is left of it."""
        bot = self.bot
        walk = bot.game_info.pathing_grid.data_numpy.astype(bool).copy()
        for pylon in gate.pylons:
            for x, y in _footprint(pylon, 2):
                walk[y, x] = False
        self.depth = inside_choke(walk & (gate.ours | _cells(gate.cells, walk.shape)), bot.natural, gate.cells, gate.cells)
        self.middle = Point2(gate.middle)

    # ---------------------------------------------------------------- army --
    def front_base(self, bases: Units):
        """The base an army walking from the enemy main reaches first. Straight-line distance is wrong on
        maps where our main lies behind a cliff facing the enemy (Torches, Persephone)."""
        if self.enemy_dist is None:
            return bases.closest_to(self.bot.scouting.enemy_main_guess)
        for b in bases:
            if b.tag not in self._enemy_walks:
                self._enemy_walks[b.tag] = ground_distance(self.enemy_dist, b.position)
        distance = {b.tag: self._enemy_walks[b.tag] for b in bases}
        front = min(bases, key=lambda b: distance[b.tag])
        # Two bases can be equally far (Incorporeal): stay with one, or the army walks back and forth between them.
        if distance.get(self._front, math.inf) > distance[front.tag] + 3:
            self._front = front.tag
        return bases.by_tag(self._front)

    def hold_point(self) -> Point2 | None:
        """The middle of the stalker row behind the natural's opening. None when the map has no choke there."""
        return None if self.depth is None or self.middle is None else self._row((self.depth, self.middle))

    @per_step
    def ramp_point(self) -> Point2 | None:
        """The same on top of our ramp, for as long as our second base waits (bot/two_gates.py)."""
        return None if self.ramp is None else self._row(self.ramp)

    def _row(self, opening: tuple[np.ndarray, Point2]) -> Point2 | None:
        slots = arc_slots(*opening, [(1, DEPTHS["mid"])], 1.0, self._free)
        return slots[0][0] if slots[0] else None

    def opening(self, center: Point2) -> tuple[np.ndarray, Point2] | None:
        """Does the army that waits here stand behind an opening? Then which one: steps from it, and its middle."""
        hold = self.hold_point()
        if hold is not None and center.distance_to(hold) < 1.5:
            return self.depth, self.middle
        top = self.ramp_point()
        return self.ramp if top is not None and center.distance_to(top) < 1.5 else None

    def hold_slots(self, opening: tuple[np.ndarray, Point2], counts: dict[str, int]) -> dict[str, list[Point2]]:
        names = [n for n in DEPTHS if counts.get(n)]
        slots = arc_slots(*opening, [(counts[n], DEPTHS[n]) for n in names], config.FORMATION_SPACING, self._free)
        return dict(zip(names, slots))

    def _free(self, x: int, y: int) -> bool:
        return self.bot.in_pathing_grid(Point2((x + 0.5, y + 0.5)))

    # --------------------------------------------------------------- guard --
    def leave_to_guards(self, threats: Units) -> Units:
        """Assign the mineral line guards and drive them. Returns the threats the army has to deal with."""
        bot = self.bot
        army = bot.army
        for tag in self._helpers:
            army.detached.pop(tag, None)
        self._helpers = set()
        if self.spot is None:
            return threats
        stalkers = army.units().of_type(U.STALKER)
        read = bot.scouting.read
        race = bot.scouting.snapshot().race
        by_need = config.GUARDS_BY_NEED and race == "Terran" and bool(stalkers)
        wanted = guards_wanted(race, bot.time, stalkers.amount, read.has(Signal.AIR))
        ships = army.shipwatch.ships(threats)           # not for the few who stand here
        pair = army.linewatch.at(bot.townhalls.closest_to(bot.start_location)) if bot.townhalls else 0      # stand beside the minerals too
        intruders = threats.filter(lambda e: self._intruder(e, by_need) and e.type_id not in WORKERS and e.tag not in ships)
        guards = stalkers.tags_in(self.guards)
        others = threats.tags_not_in(intruders.tags)
        push = bot.scouting.incoming_army() if config.WATCH_LINE and not read.has(Signal.AIR) else None
        if by_need:
            front = max(self._in_front(others.tags_not_in(ships)), push.value if push else 0.0)
            wanted = self._as_many_as_needed(wanted, intruders, front, self._pressing(others))
            if wanted is None:
                wanted, others = 0, threats         # too much for a few, and nobody else is at our buildings: everybody
        # Too much for the guards, or a real fight elsewhere: they fight with the army.
        elif (intruders and army.value(intruders) > config.GUARD_ALONE_RATIO * max(army.value(guards), 1.0)
                or others and army.value(others) > config.GUARD_JOINS_VALUE
                or push and push.value > config.GUARD_JOINS_VALUE       # on its way already: it takes 12 seconds to the third base
                or army.rush.all_hands and not read.has(Signal.AIR)):  # every unit counts
            wanted = 0
        wanted = max(0, wanted - pair)
        free = stalkers.tags_not_in(set(army.detached))
        while guards.amount < wanted and free:
            fit = free.filter(lambda u: u.health + u.shield >= config.GUARD_FIT) if by_need else free
            pick = (fit or free).closest_to(self.spot)
            self.guards.add(pick.tag)
            guards.append(pick)
            free = free.tags_not_in({pick.tag})
        for u in guards[wanted:]:
            self.guards.discard(u.tag)
            army.detached.pop(u.tag, None)
        guards = guards[:wanted]
        self.guards = {u.tag for u in guards}
        if not guards:
            return others if by_need and not (wanted and intruders) else threats
        prey = intruders.filter(self._within_reach) if by_need else intruders
        for u in guards:
            army.detached[u.tag] = "guard"
            if by_need and prey and self._wait_for_the_pack(u, prey, guards):
                continue
            if prey:
                army.guard_attack(u, prey)
            elif u.distance_to(self.spot) > 2:
                u.move(self.spot)
        # A stalker alone lets some reapers get away. With only a few other units there is no line to hold yet.
        rest = army.units().tags_not_in(self.guards)
        if rest.amount < config.GUARD_ALONE_FROM_ARMY and not by_need:
            return threats
        # Whoever is next to the intruder helps. Four stalkers were shooting at a Banshee when it came close enough to
        # our main to be the guards' business. They walked back to their posts, it cloaked and killed 28 probes.
        targets = prey.filter(lambda e: e.can_be_attacked)
        for u in free if targets and not (by_need and self._pressing(others)) else ():
            if targets.closest_distance_to(u) < config.GUARD_HELP_RADIUS:
                self._helpers.add(u.tag)
                army.detached[u.tag] = "guard"
                army.guard_attack(u, targets)
        return others

    def _as_many_as_needed(self, posted: int, intruders: Units, front: float, pressing: float) -> int | None:
        """guards_by_need, and the additional ones stay for a few seconds: a Reaper comes and goes."""
        army, now = self.bot.army, self.bot.time
        met = army.value([u for u in army.units() if army.detached.get(u.tag) == "drop"])       # bot/drops.py sent some already
        intruders = intruders.filter(self._within_reach)
        if not self.bot.units(U.OBSERVER):
            intruders = intruders.filter(lambda e: e.can_be_attacked)       # nobody will show it to them
        strong = intruders.of_type(BEATS_A_STALKER)
        raid = army.value(intruders) + (config.GUARD_BANSHEE - 1) * army.value(strong)
        wanted = guards_by_need(posted, max(0.0, raid - met), front, army.value(army.units()), pressing,
                                config.GUARD_PACK if strong else 1)
        if intruders:
            self._needed = wanted or 0, now
        elif front <= config.GUARD_JOINS_VALUE and now - self._needed[1] < config.GUARD_STAY_AFTER:
            wanted = max(wanted, self._needed[0])
        return wanted

    def _pressing(self, others: Units) -> float:
        """What those in front are worth who are at our buildings, or were seen there a moment ago."""
        ours = self.bot.structures
        return self.bot.army.value([e for e in others if ours and ours.closest_distance_to(e.position) < config.GUARD_PRESSING])

    def _wait_for_the_pack(self, u, prey: Units, guards: list) -> bool:
        """A Banshee beats one stalker and is a match for two, and while no observer shows it nobody can shoot it: guards stay out of
        its range until enough of them are there. One by one, 15 of them died for seven Banshees in three practice games."""
        strong = prey.of_type(BEATS_A_STALKER)
        if not strong:
            return False
        e = strong.closest_to(u)
        here = sum(g.position.distance_to(e.position) < config.GUARD_NEAR for g in guards)
        if e.can_be_attacked and here >= min(config.GUARD_PACK, len(guards)):
            return False
        away = u.position.distance_to(e.position)
        if away < config.GUARD_OFF:
            halls = self.bot.townhalls.filter(lambda h: h.position.distance_to(e.position) > config.GUARD_OFF)
            u.move(halls.closest_to(u).position if halls else u.position.towards(e.position, -3))
        elif away > config.GUARD_NEAR - 1:
            u.move(e.position)
        else:
            u.hold_position()
        return True

    def _in_front(self, others: Units) -> float:
        """What stands in front of our bases, with those who went out of sight there a moment ago."""
        army, ours, now = self.bot.army, self.bot.structures, self.bot.time
        gone = [u for tag, (u, at) in army._seen.items() if tag not in others.tags and now - at <= config.GUARD_FRONT_SEEN
                and u.type_id not in WORKERS and not self._intruder(u, True)
                and ours and ours.closest_distance_to(u.position) < config.ANSWER_NEAR]
        return army.value(others) + army.value(gone)

    def _intruder(self, e, by_need: bool) -> bool:
        """In our main, or in the air over it. By need also in the air behind it."""
        start = self.bot.start_location
        away = e.position.distance_to(start)
        if away < 22 and self._in_main_or_air(e):
            return True
        halls = self.bot.townhalls if by_need and e.is_flying and away < config.GUARD_BEHIND else None
        return bool(halls) and halls.closest_distance_to(e.position) >= away - 1

    def _within_reach(self, e) -> bool:
        """Not a Banshee that hovers behind the edge of our main: one of them held three stalkers and the observer there for 30 s,
        while the new ones died at the natural one by one."""
        bot = self.bot
        return (not e.is_flying or bot.in_pathing_grid(e.position)
                or bool(bot.structures) and bot.structures.closest_distance_to(e.position) < config.GUARD_FLYER_NEAR)

    def _in_main_or_air(self, e) -> bool:
        if e.is_flying:
            return True
        start = self.bot.start_location
        return abs(self.bot.get_terrain_z_height(e) - self.bot.get_terrain_z_height(start)) < 1.0
