"""The probe scout: see their opening, live through it, and look again when a rush would show.

The old scout ran circles through the enemy mineral line. In most ladder games it was dead by 1:30, and from
then until the attack arrived we saw nothing (research/early-scouting.md). This one:

1. leaves with the first pylon and walks a tour of their main that sees every building spot but stays off the
   mining lanes, so workers rarely catch it,
2. backs off from anything that can hurt it, before it is in range,
3. waits outside their natural, on the path an attack takes, and goes back for a look at the moments that tell
   a rush from a normal game (LOOKS below),
4. against a Zerg on two bases, counts the zerglings in the whole main from 2:50 on: that is what tells a zergling
   flood from a normal game. If it dies before it is done, a second probe stands watch on the attack path,
5. runs home ahead of an attack instead of dying to it, and goes back to mining once hallucinations take over.

If their main looks too empty for the time, a second probe walks a round through our half of the map to find
the hidden buildings (ProxySearch).

Everything it sees goes into bot/scouting.py's memory like any other sighting. No per-map data: the functions
at the top are pure and tested on real map grids in tests/test_early_scout.py.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit

from bot import config
from bot.build_read import PRODUCTION, WORKERS, Signal, cannon_rush, looks_empty, production_at_home
from bot.early_positions import roomy
from bot.layout import main_ground
from bot.split import Ground
from bot.wall import Cell, bfs, nearest_walkable

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

SIGHT = 7.5                  # a probe sees 8; a bit less so that a spot is really in view
PROBE_RADIUS = 0.375
LANE_WIDTH = 2.5             # keep this far from the lines between their townhall and its minerals and gas
# Buildings that shoot, with the reach the API does not report for bunkers.
SHOOTERS = {U.PHOTONCANNON: 7.0, U.SPINECRAWLER: 7.0, U.BUNKER: 6.0, U.PLANETARYFORTRESS: 6.0}
HARMLESS = {U.OVERLORD, U.OVERSEER, U.OVERLORDTRANSPORT, U.LARVA, U.EGG, U.MULE, U.OBSERVER, U.ADEPTPHASESHIFT, U.KD8CHARGE}


# ------------------------------------------------------------------ pure --
@dataclass
class Threat:
    position: tuple[float, float]
    reach: float                 # it hits a probe from this far, both radii included
    margin: float                # and we keep this much more distance
    fighter: bool = False        # not a worker
    fast: bool = False           # it catches a probe: a reason to break off what we are doing

    @property
    def zone(self) -> float:
        return self.reach + self.margin


def _segment_distances(shape: tuple[int, int], a, b) -> np.ndarray:
    """Distance of every cell centre to the line from a to b."""
    ys, xs = np.mgrid[0:shape[0], 0:shape[1]] + 0.5
    vx, vy = b[0] - a[0], b[1] - a[1]
    t = np.clip(((xs - a[0]) * vx + (ys - a[1]) * vy) / max(vx * vx + vy * vy, 1e-9), 0.0, 1.0)
    return np.hypot(xs - (a[0] + t * vx), ys - (a[1] + t * vy))


def lanes(shape: tuple[int, int], townhall, resources, width: float = LANE_WIDTH) -> np.ndarray:
    """Cells where their workers walk."""
    out = np.zeros(shape, dtype=bool)
    for r in resources:
        out |= _segment_distances(shape, townhall, r) < width
    return out


def tour(walk: np.ndarray, ground: set[Cell] | dict[Cell, float], entry: Cell, share: float = 0.9, sight: float = SIGHT,
         most: int = 14, least: float = 12) -> list[Point2]:
    """Places to stand so that this share of `ground` has been in view, in walking order from `entry`.

    Greedy: the next stop is the one that shows the most new ground per step of the way there, `least` or more.
    A dict says how much each cell is worth. Stops and ways stay on `walk`, so whoever calls this leaves out the cells
    to keep off.
    """
    if not ground:
        return []
    cells = np.array(sorted(ground))
    worth = np.array([ground[tuple(c)] for c in cells] if isinstance(ground, dict) else [1.0] * len(cells))
    left = np.ones(len(cells), dtype=bool)
    room = roomy(walk)
    spots = np.array([c for c in cells[::3] if room[c[1], c[0]]])
    if not len(spots):
        return []
    sees = np.hypot(spots[:, None, 0] - cells[None, :, 0], spots[:, None, 1] - cells[None, :, 1]) <= sight
    here, out = entry, []
    while worth[left].sum() > (1.0 - share) * worth.sum() and len(out) < most:
        gain = sees[:, left] @ worth[left]
        steps = bfs(walk, [here])[spots[:, 1], spots[:, 0]].astype(float)
        steps[steps < 0] = np.inf
        best = int(np.argmax(gain / (steps + 6.0)))
        if gain[best] < least or not np.isfinite(steps[best]):
            break
        here = (int(spots[best][0]), int(spots[best][1]))
        out.append(Point2((here[0] + 0.5, here[1] + 0.5)))
        left &= ~sees[best]
    return out


def descend(dist: np.ndarray, start: Cell) -> list[Cell]:
    """The cells of a shortest path from start to where the bfs() grid started."""
    h, w = dist.shape
    path, c = [start], start
    while dist[c[1], c[0]] > 0:
        x, y = c
        options = [(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                   if 0 <= x + dx < w and 0 <= y + dy < h and dist[y + dy, x + dx] == dist[y, x] - 1]
        if not options:
            break
        c = min(options, key=lambda o: abs(o[0] - x) + abs(o[1] - y))  # straight steps before diagonal ones
        path.append(c)
    return path


def along(path: list[tuple[float, float]], distances: list[float]) -> list[Point2]:
    """Points this far down a path."""
    out, walked, i = [], 0.0, 0
    for a, b in zip(path, path[1:]):
        if i >= len(distances):
            break
        walked += math.dist(a, b)
        if walked >= distances[i]:
            out.append(Point2(b))
            i += 1
    return out


def danger(p: tuple[float, float], threats: list[Threat]) -> float:
    """0 outside everybody's zone, and rising steeply inside."""
    return sum(max(0.0, t.zone - math.dist(p, t.position)) ** 2 for t in threats)


def safe_step(pos: tuple[float, float], threats: list[Threat], steps_to_goal, free) -> Point2 | None:
    """Where to walk now: towards the goal, but out of reach of the threats.

    steps_to_goal(p): ground distance from p to the goal. free(p): can a probe stand there.
    """
    best, best_cost = None, math.inf
    for i in range(16):
        dx, dy = math.cos(i * math.pi / 8), math.sin(i * math.pi / 8)
        for length in (3.5, 2.0):
            p = (pos[0] + dx * length, pos[1] + dy * length)
            if not all(free((pos[0] + dx * d, pos[1] + dy * d)) for d in np.arange(0.5, length + 0.01, 0.5)):
                continue
            halfway = (pos[0] + dx * length / 2, pos[1] + dy * length / 2)
            cost = steps_to_goal(p) + danger(p, threats) + 0.5 * danger(halfway, threats) - 0.5 * length
            if cost < best_cost:
                best, best_cost = Point2(p), cost
    return best


# ------------------------------------------------------------------- bot --
# When the scout goes back for another look, and what for:
#   natural  is there a second base, and which units stand there
#   gas      Terran and Protoss with one production building, no gas and no second base so far: another tour of
#            the main tells whether the money went into hidden buildings
#   warren   a Zerg: the main once more, just before its first zerglings are out. The scout's first tour is over before
#            a roach warren can stand (its pool must be finished first), and the next one, the count, is a minute later
#   main     still no second base: what is it making instead?
#   third    a Zerg on two bases: walk past the two places for a third one. With a third base it is no early attack
#   count    a Zerg on two bases: the whole main once more, counting zerglings, even if that costs the probe. At 3:00
#            the floods we lost to had 10 and every other Zerg on the ladder had 6 or fewer. Ten seconds earlier the
#            floods have 6 as well, so going in sooner tells nothing. They stand anywhere: behind the hatchery on
#            the ladder, at the front edge in our practice games.
LOOKS = ((90, "gas"), (100, "natural"), (112, "warren"), (125, "natural"), (138, "main"), (143, "third"), (172, "natural"),
         (178, "count"), (190, "natural"), (207, "natural"), (225, "natural"))
TOURS = ("gas", "warren", "main", "third", "count")


class EarlyScout:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.tag: int | None = None
        self.sent = False
        self.replaced = False
        self._went_home = False
        self.kind = "main"                         # what the tour we are on is for (TOURS)
        self.watching = False                      # standing on the attack path to see zerglings leave
        self.walk: np.ndarray | None = None
        self.place: np.ndarray | None = None
        self.quiet: np.ndarray | None = None       # the same without their mining lanes
        self.main: list[Cell] = []                 # their main's building ground
        self.seen_at = np.zeros(0)                 # when each of those cells was last in view
        self.tour_plan: list[Point2] = []
        self.thirds: list[Point2] = []             # in front of the places where they can take a third base
        self.stops: list[Point2] = []              # what is left of the tour we are on
        self.holds: list[Point2] = []              # waiting spots on the attack path, closest to them first
        self.starts: list[Point2] = []             # start locations still to check, when there are several
        self.looks = list(LOOKS)
        self.look: tuple[str, float] | None = None  # the one we are on, and since when
        self.kind_since = 0.0
        self.planned_for: Point2 | None = None
        self.history: list[tuple[float, str]] = []
        self._dist: dict[tuple[int, int, bool], np.ndarray] = {}
        self._closest: tuple[Point2, float, float] | None = None  # stop we walk to, fewest steps left so far, since when
        self._run_until = 0.0                      # running past a lone slow unit until then
        self._mark_next = 0.0
        self.search = ProxySearch(self)

    # --------------------------------------------------------------- setup --
    def on_start(self) -> None:
        from bot.wall_planner import _grids

        bot = self.bot
        walk, place, _ = _grids(bot)
        for p in bot.enemy_start_locations:  # their townhall is unwalkable in the grid
            walk[int(p.y) - 3:int(p.y) + 3, int(p.x) - 3:int(p.x) + 3] = True
        self.walk, self.place = walk, place
        self.starts = sorted(bot.enemy_start_locations, key=lambda s: s.distance_to(bot.start_location))
        if len(self.starts) == 1:
            self._plan(self.starts[0])

    def _plan(self, enemy: Point2) -> None:
        """Tour and waiting spots for this enemy start location."""
        bot = self.bot
        self.planned_for = enemy
        self.main = sorted(main_ground(self.place, (enemy.x, enemy.y)))
        self.seen_at = np.full(len(self.main), -1.0)
        resources = [r.position for r in bot.mineral_field.closer_than(10, enemy)]
        resources += [r.position for r in bot.vespene_geyser.closer_than(12, enemy)]
        self.quiet = self.walk & ~lanes(self.walk.shape, enemy, resources)
        self.quiet[int(enemy.y) - 3:int(enemy.y) + 3, int(enemy.x) - 3:int(enemy.x) + 3] = False
        self._dist.clear()
        from_us = self.distances(bot.start_location)
        reachable = [c for c in self.main if from_us[c[1], c[0]] >= 0]
        if reachable:
            self.tour_plan = tour(self.quiet, set(self.main), min(reachable, key=lambda c: from_us[c[1], c[0]]))
        self.stops = list(self.tour_plan)
        natural = bot.scouting.enemy_natural() or enemy
        self.thirds = self._their_thirds(natural)
        ground = Ground(self.walk, tuple(bot.start_location), tuple(enemy))
        path = ground.walk_between(tuple(natural), tuple(bot.natural or bot.start_location))
        self.holds = along(path, list(config.SCOUT_HOLD_DISTANCES))
        log.info("probe scout: %d stops in their main (%d cells), waits at %s", len(self.tour_plan), len(self.main),
                 [tuple(h.rounded) for h in self.holds])

    def _their_thirds(self, natural: Point2) -> list[Point2]:
        """The two base spots with the shortest walk from their natural, seen from a few steps in front of each."""
        near = self.distances(natural)
        spots = []
        for p in self.bot.expansion_locations_list:
            cell = nearest_walkable(self.walk, (int(p.x), int(p.y)), radius=6)
            if cell is None or near[cell[1], cell[0]] < 0 or min(p.distance_to(natural), p.distance_to(self.planned_for)) < 5:
                continue
            spots.append((int(near[cell[1], cell[0]]), cell))
        out = []
        for steps, cell in sorted(spots)[:2]:
            way = descend(near, cell)
            x, y = way[min(6, len(way) - 1)]
            out.append(Point2((x + 0.5, y + 0.5)))
        return out

    def distances(self, p: Point2, quiet: bool = False) -> np.ndarray:
        """Ground steps from p to every cell, around their mining lanes if quiet."""
        key = (int(p.x), int(p.y), quiet)
        if key not in self._dist:
            self._dist[key] = bfs(self.quiet if quiet and self.quiet is not None else self.walk, [key[:2]])
        return self._dist[key]

    # ------------------------------------------------------------- queries --
    def main_cells(self, enemy: Point2) -> list[Cell]:
        """The building ground of a main (bot/recon.py looks at all of it)."""
        if self.planned_for == enemy or self.place is None:
            return self.main
        return sorted(main_ground(self.place, (enemy.x, enemy.y)))

    def main_share(self, since: float = 0.0) -> float:
        """How much of their main's building ground we have had in view, at this time or later."""
        return float((self.seen_at >= since).mean()) if len(self.seen_at) else 0.0

    def threats(self, scout: Unit) -> list[Threat]:
        """Everything close that could hurt the scout."""
        bot = self.bot
        out = []
        for e in bot.enemy_units:
            if e.type_id in HARMLESS or e.distance_to(scout) > 16:  # also those that shoot from ground we can't see
                continue
            if e.type_id in WORKERS:
                # One that has left its mining lane is after us. The others don't care.
                if e.distance_to(scout) < 5 and (self.quiet is None or self.quiet[int(e.position.y), int(e.position.x)]):
                    out.append(Threat(tuple(e.position), 1.0, 1.5))
            elif e.can_attack_ground or e.type_id in (U.BANELING, U.WIDOWMINE):
                fast = e.movement_speed * 1.4 > 3.9
                margin = config.SCOUT_MARGIN_FAST if fast else config.SCOUT_MARGIN_SLOW
                out.append(Threat(tuple(e.position), e.ground_range + e.radius + PROBE_RADIUS, margin, True, fast))
        for s in bot.enemy_structures:
            if s.type_id in SHOOTERS and s.build_progress > 0.9 and s.distance_to(scout) < 16:
                out.append(Threat(tuple(s.position), SHOOTERS[s.type_id] + s.radius + PROBE_RADIUS, 1.0, True))
        return out

    # ---------------------------------------------------------------- step --
    def step(self) -> None:
        bot = self.bot
        if self.walk is None:
            return
        self._mark_seen()
        self.search.step()
        if not self.sent:
            if bot.structures(U.PYLON) or bot.supply_used >= config.PROBE_SCOUT_SUPPLY:
                worker = bot.economy.pick_worker(bot.enemy_start_locations[0])
                if worker is not None:
                    self.sent, self.tag = True, worker.tag
                    bot.reserved_workers.add(worker.tag)
                    self.note("sent")
            return
        scout = bot.workers.find_by_tag(self.tag) if self.tag is not None else None
        if scout is None:
            if self.tag is None and not self.replaced and self._replacement_wanted():
                self._send_replacement()
            return
        threats = self.threats(scout)
        goal = self._goal(scout, threats)
        if goal is None:
            self.release("back to mining")
        else:
            if self.stops and self.kind == "count":  # zerglings catch a probe anyway: only step around queens
                threats = [t for t in threats if not t.fast]
            if self.watching:                      # see them all go past before leaving
                threats = []
            if bot.time < self._run_until:
                threats = [t for t in threats if t.fast]
            self.drive(scout, goal, threats)

    def _replacement_wanted(self) -> bool:
        """The scout is dead and what decides the game is still to come.

        A Zerg can turn into a zergling flood until about 3:30. Unless the count was finished, the replacement goes
        in to count, or if it is too late for that, stands on the attack path and sees them leave. Against the
        others the question is whether there is a second base, asked at 2:05.
        """
        s = self.bot.scouting.snapshot()
        if self.bot.scouting.enemy_main is None or self._went_home:
            return False
        if s.race == "Zerg":
            counted = self.main_share(config.SCOUT_COUNT_FROM) >= 0.75
            return s.time < config.SCOUT_REPLACE_UNTIL and s.bases <= 2 and not counted and not self._flood_known()
        return s.time < config.ONE_BASE_FROM - 25 and s.bases <= 1

    def _send_replacement(self) -> None:
        self.replaced = True
        worker = self.bot.economy.pick_worker(self.bot.natural or self.bot.start_location)
        if worker is None:
            return
        self.tag = worker.tag
        self.bot.reserved_workers.add(worker.tag)
        self.look, self.stops, self._closest = None, [], None
        if self.bot.scouting.snapshot().race != "Zerg":
            self.looks = [look for look in self.looks if look[1] == "natural"]
            self.note("a second one goes to look for a second base")
        elif self.bot.time < config.SCOUT_COUNT_AGAIN_UNTIL:
            self.looks, self.kind, self.stops = [], "count", list(self.tour_plan)
            self.note("a second one goes to count zerglings")
        else:
            self.looks, self.watching = [], True
            self.note("a second one goes to stand watch")

    def _flood_known(self) -> bool:
        return self.bot.scouting.read.has(Signal.LING_FLOOD)

    def _over(self) -> bool:
        """Time to go back to mining. A Zerg is watched for longer: from two bases its zerglings leave at 3:20 to 3:50, from three at
        3:30 to 4:30."""
        now = self.bot.time
        if now > config.SCOUT_HOME_AT or self._flood_known():
            return True
        s = self.bot.scouting.snapshot()
        after = config.SCOUT_HOME_AFTER_HALLUCINATION
        if s.race == "Zerg" and (s.bases <= 2 or config.FLOOD_THIRD):
            after = config.SCOUT_HOME_ZERG
        return now > after and bool(self.bot.recon.hallucinations())

    def note(self, what: str) -> None:
        self.history.append((round(self.bot.time, 1), what))
        log.info("[%s] probe scout: %s", self.bot.time_formatted, what)

    def _mark_seen(self) -> None:
        now = self.bot.time
        if now < self._mark_next or not self.main or now > 360:
            return
        self._mark_next = now + 0.35  # by the clock: at normal game speed steps skip loops, and "every 8th loop" may never come
        visible = self.bot.state.visibility.data_numpy
        self.seen_at[[visible[y, x] == 2 for x, y in self.main]] = now

    # ---------------------------------------------------------------- goals --
    def _goal(self, scout: Unit, threats: list[Threat]) -> Point2 | None:
        bot = self.bot
        now = bot.time
        if self._over():
            return None
        if bot.scouting.enemy_main is None:
            return self._search_starts(scout)
        if self.planned_for != bot.scouting.enemy_main:
            self._plan(bot.scouting.enemy_main)
        fighters = [t for t in threats if t.fighter]
        in_danger = danger(tuple(scout.position), fighters) > 0
        if self.watching:
            return self.holds[0] if self.holds else None
        if self.stops and self.kind == "gas" and (
                not looks_empty(bot.scouting.snapshot()) or self.main_share(self.kind_since) >= 0.55):
            self.stops = []                        # the answer is clear
        if self.stops and self.kind == "third" and bot.scouting.snapshot().bases > 2:
            self.stops = []
        if self.stops:
            goal = self._next_stop(scout, fighters)
            if goal is not None:
                return goal
            if self.watching:                      # the count is over
                return self.holds[0] if self.holds else None
        return self._look(scout, in_danger) or self._hold()

    def _search_starts(self, scout: Unit) -> Point2:
        """Several possible start locations: check them one after the other."""
        while len(self.starts) > 1 and scout.distance_to(self.starts[0]) < 9:
            self.starts.pop(0)
        return self.starts[0]

    def _next_stop(self, scout: Unit, fighters: list[Threat]) -> Point2 | None:
        """The next stop of the tour through their main, or None when it is over.

        A marine or a zealot is walked around, and stops under its guns are left out. Zerglings, reapers and
        stalkers catch a probe, so those end the tour, and so does having lost our shields. The count goes on
        until everything has been seen or the probe is dead.
        """
        here = tuple(scout.position)
        counting = self.kind == "count"
        if counting:
            fighters = [t for t in fighters if not t.fast]
        if self.bot.time < self._run_until:
            fighters = [t for t in fighters if t.fast]
        chased = danger(here, [t for t in fighters if t.fast]) > 0
        weak = scout.health + scout.shield <= 22 and not counting
        # Out in the open there is room to step around them (drive); in their main there is not.
        if chased and self.kind != "third" or weak and danger(here, fighters) > 0:
            self.note("tour ended by enemy units, %d%% of the main seen so far" % (100 * self.main_share()))
            self.stops = []
            return None
        if self._blocked(scout, config.SCOUT_BLOCKED_AFTER * (0.5 if counting else 1.0)):
            # A guard on the way in, something on the spot, or a walled ramp. One slow unit is worth running past
            # while our shields are up; it gets a few shots off at most.
            self._closest = None
            slow = [t for t in fighters if not t.fast]
            if counting and slow or len(slow) == 1 and len(fighters) == 1 and scout.health + scout.shield >= 38:
                self.note("running past a guard")
                self._run_until = self.bot.time + config.SCOUT_RUN_SECONDS
                return self.stops[0]
            self.stops.pop(0)
        while self.stops and (scout.distance_to(self.stops[0]) < 2.5 or danger(tuple(self.stops[0]), fighters) > 4.0):
            self.stops.pop(0)
        if not self.stops:
            if counting:
                self.watching = True
                self.note("%d zerglings counted in %d%% of the main" % (
                    self.bot.scouting.snapshot().units.get(U.ZERGLING, 0), 100 * self.main_share(config.SCOUT_COUNT_FROM)))
            else:
                self.note("tour done, %d%% of the main seen so far" % (100 * self.main_share()))
            return None
        return self.stops[0]

    def _blocked(self, scout: Unit, seconds: float) -> bool:
        """The scout has not come closer to its next stop for this long, even if it is moving about."""
        now = self.bot.time
        stop = self.stops[0]
        left = float(self.distances(stop)[int(scout.position.y), int(scout.position.x)])
        if self._closest is None or self._closest[0] != stop or 0 <= left < self._closest[1] - 0.9:
            self._closest = (stop, left if left >= 0 else math.inf, now)
            return False
        return now - self._closest[2] > seconds

    def _look(self, scout: Unit, in_danger: bool) -> Point2 | None:
        """Where the look that is due now takes us, or None while there is none."""
        bot = self.bot
        sc = bot.scouting
        now = bot.time
        natural = sc.enemy_natural()
        if natural is None:
            return None
        if self.look is None:
            walk = scout.distance_to(natural) / 3.94
            while self.looks and (now > self.looks[0][0] + config.SCOUT_LOOK_LATE or not self._worth_it(self.looks[0][1])):
                self.looks.pop(0)
            if not self.looks or now < self.looks[0][0] - walk:
                return None
            kind = self.looks.pop(0)[1]
            if kind in TOURS:
                self.note({"count": "going in to count zerglings", "third": "looking for a third base",
                           "warren": "looking for an early roach warren"}.get(kind, "another tour of their main"))
                self.kind, self.kind_since = kind, now
                self.stops, self._closest = list(self.thirds if kind == "third" else self.tour_plan), None
                return self.stops[0] if self.stops else None
            self.look = (kind, now)
        if bot.is_visible(natural) or in_danger or now - self.look[1] > config.SCOUT_LOOK_TIMEOUT:
            how = "in view" if bot.is_visible(natural) else "driven off" if in_danger else "gave up"
            self.note("their natural %s, %d bases and %d fighters known" % (how, sc.snapshot().bases, sc.fighters_known()))
            self.look = None
            return None
        return natural

    def _worth_it(self, kind: str) -> bool:
        s = self.bot.scouting.snapshot()
        if kind == "main":
            return s.bases <= 1
        if kind == "gas":
            return looks_empty(s)
        if kind == "warren":
            return s.race == "Zerg" and U.ROACHWARREN not in s.structures
        if kind in ("third", "count"):
            return s.race == "Zerg" and s.bases <= 2 and not self._flood_known()
        return True

    def _hold(self) -> Point2:
        """The waiting spot closest to them that nothing dangerous is near: further back every time we get chased."""
        now = self.bot.time
        recent = [s for s in self.bot.scouting.units.values()
                  if s.type_id not in WORKERS and s.type_id not in HARMLESS and now - s.last_seen < 5.0]
        for h in self.holds:
            if all(s.position.distance_to(h) > 11 for s in recent):
                return h
        return self.holds[-1] if self.holds else self.bot.start_location

    # -------------------------------------------------------------- driving --
    def drive(self, scout: Unit, goal: Point2, threats: list[Threat]) -> None:
        near = [t for t in threats if math.dist(tuple(scout.position), t.position) < t.zone + 3.0]
        if near:
            grid = self.distances(goal)

            def steps(p) -> float:
                d = grid[int(p[1]), int(p[0])]
                return float(d) if d >= 0 else 999.0

            step = safe_step(tuple(scout.position), near, steps, lambda p: self.bot.in_pathing_grid(Point2(p)))
            if step is not None:
                scout.move(step)
                return
        goal = self._waypoint(scout, goal)
        target = scout.order_target
        if not isinstance(target, Point2) or target.distance_to(goal) > 0.5:
            scout.move(goal)

    def _waypoint(self, scout: Unit, goal: Point2) -> Point2:
        """The goal itself, or in their main a point on the way that keeps us off the mining lanes."""
        if goal not in self.stops or self.planned_for is None or scout.distance_to(self.planned_for) > 30:
            return goal
        grid = self.distances(goal, quiet=True)
        here = (int(scout.position.x), int(scout.position.y))
        if grid[here[1], here[0]] < 7:
            return goal
        ahead = descend(grid, here)[6]
        return Point2((ahead[0] + 0.5, ahead[1] + 0.5))

    # --------------------------------------------------------------- ending --
    def on_unit_destroyed(self, tag: int) -> None:
        self.search.on_unit_destroyed(tag)
        if tag == self.tag:
            self.note("died, %d%% of the main seen" % (100 * self.main_share()))
            self.bot.reserved_workers.discard(tag)
            self.tag = None

    def release(self, why: str) -> None:
        self._went_home = True
        if self.tag is not None:
            self.note(why)
            send_home(self.bot, self.tag)
            self.tag = None


def hiding_worth(steps: int, detour: int) -> float:
    """How much the search wants to see a place this far from our natural and this far off the way between the naturals.

    On the ladder hidden barracks stood 29 to 39 steps from our natural and 6 to 13 off the way, hidden stargates 38 to
    43 and 30 off the way.
    """
    nearest, furthest = config.SCOUT_PROXY_USUAL
    if not nearest <= steps <= furthest or detour > config.SCOUT_PROXY_DETOUR[1]:
        return 0.15
    return 1.0 if detour <= config.SCOUT_PROXY_DETOUR[0] else 0.5


def send_home(bot: BulwarkBot, tag: int) -> None:
    bot.reserved_workers.discard(tag)
    probe = bot.workers.find_by_tag(tag)
    if probe is not None:
        probe.move(bot.start_location)


class ProxySearch:
    """One probe walks a round through the ground near our natural when their main looks too empty.

    Hidden barracks and gateways stand 30-60 steps from our natural (Firo's were 53-57 cells from our main in two
    ladder losses, and we never saw them). Finding them turns "one base" into "proxy" with a direction.
    """

    def __init__(self, scout: EarlyScout) -> None:
        self.scout = scout
        self.bot = scout.bot
        self.tag: int | None = None
        self.started = False
        self.stops: list[Point2] = []
        self.planned = 0                           # stops in the whole round
        self.came_up_empty = False                 # walked most of the round and found nothing
        self._next_check = 0.0
        self._rest: tuple[Point2, float] | None = None

    def wanted(self) -> bool:
        """Sooner than build_read calls it a proxy: a look costs one probe half a minute, a false alarm much more."""
        s = self.bot.scouting.snapshot()
        if cannon_rush(s):                         # bot/cannon_watch.py looks for those, closer to us
            return False
        # Enough of their main seen to say so, or no way into it at all.
        informed = self.scout.main_share(60) >= 0.6 or (s.time > 95 and self.scout.main_share() < 0.2)
        if any(k in PRODUCTION for k in s.structures_near_us):
            return False
        if config.SCOUT_PROXY_FROM < s.time < config.SCOUT_PROXY_UNTIL and looks_empty(s) and informed:
            return True
        # With gas it can be a hidden stargate or factory. The second tour has shown whether there is more at home.
        since, until = config.SCOUT_PROXY_AGAIN
        return (since < s.time < until and s.race != "Zerg" and s.bases <= 1 and production_at_home(s) <= 1
                and self.scout.main_share(config.ONE_BASE_FROM) >= 0.6)

    def plan(self) -> list[Point2]:
        """The round: building ground on our side of the map that we don't see anyway, the likely places first."""
        bot = self.bot
        sc = self.scout
        natural = bot.natural or bot.start_location
        near = sc.distances(natural)
        theirs = sc.distances(bot.scouting.enemy_natural() or bot.scouting.enemy_main_guess)
        detour = near + theirs - (near + theirs)[(near >= 0) & (theirs >= 0)].min(initial=999)
        own_main = main_ground(sc.place, tuple(bot.start_location))
        visible = bot.state.visibility.data_numpy
        ys, xs = np.nonzero(sc.place & (near >= 14) & (near <= config.SCOUT_PROXY_REACH) & (near < theirs) & (visible != 2))
        ground = {(x, y): hiding_worth(near[y, x], detour[y, x])
                  for x, y in zip(xs.tolist(), ys.tolist()) if (x, y) not in own_main}
        around = sc.walk & (near >= 0) & (near <= config.SCOUT_PROXY_REACH + 12)  # the rest of the map only costs time
        start = nearest_walkable(around, (int(natural.x), int(natural.y)), radius=8)
        if start is None:
            return []
        return tour(around, ground, start, share=0.92, most=20, least=2.5)

    def step(self) -> None:
        bot = self.bot
        if not self.started:
            if bot.time < self._next_check:
                return
            self._next_check = bot.time + 0.35
            if not self.wanted():
                return
            self.started = True
            self.stops = self.plan()
            self.planned = len(self.stops)
            worker = bot.economy.pick_worker(bot.natural or bot.start_location)
            if worker is None or not self.stops:
                return
            self.tag = worker.tag
            bot.reserved_workers.add(worker.tag)
            self.began = bot.time
            self.scout.note("their main looks empty: a second probe looks for hidden buildings, %d stops" % len(self.stops))
            return
        probe = bot.workers.find_by_tag(self.tag) if self.tag is not None else None
        if probe is None:
            return
        found = [k.name for k in bot.scouting.snapshot().structures_near_us if k in PRODUCTION]
        now = bot.time
        if self._rest is None or probe.distance_to(self._rest[0]) > 1.0:
            self._rest = (probe.position, now)
        if self.stops and (probe.distance_to(self.stops[0]) < 2.5 or now - self._rest[1] > 1.5):
            self.stops.pop(0)
        if found or not self.stops or now - self.began > config.SCOUT_PROXY_SECONDS:
            self.came_up_empty = not found and len(self.stops) <= 0.3 * self.planned
            self.scout.note("search over: %s" % (", ".join(found) or "nothing found"))
            send_home(bot, self.tag)
            self.tag = None
            return
        self.scout.drive(probe, self.stops[0], self.scout.threats(probe))

    def on_unit_destroyed(self, tag: int) -> None:
        if tag == self.tag:
            self.scout.note("the searching probe died")
            self.bot.reserved_workers.discard(tag)
            self.tag = None


class CircleScout(EarlyScout):
    """The scout we had before, kept as the other side of A/B tests (BULWARK_EARLY_SCOUT=0).

    It circles their townhall until 3:30 or until it is nearly dead. It never tells how much of their main it has seen,
    so the reads that need to know that stay off too.
    """

    def __init__(self, bot: BulwarkBot) -> None:
        super().__init__(bot)
        self.route: list[Point2] = []

    def main_share(self, since: float = 0.0) -> float:
        return 0.0

    @staticmethod
    def _circle(center: Point2) -> list[Point2]:
        return [Point2((center.x + 7 * math.cos(i * math.pi / 3), center.y + 7 * math.sin(i * math.pi / 3))) for i in range(6)]

    def step(self) -> None:
        bot, sc = self.bot, self.bot.scouting
        natural = sc.enemy_natural()
        last = [natural] if natural is not None else []
        if not self.sent:
            if bot.supply_used >= config.PROBE_SCOUT_SUPPLY and (bot.structures(U.GATEWAY) or bot.already_pending(U.GATEWAY)):
                worker = bot.economy.pick_worker(bot.enemy_start_locations[0])
                if worker is not None:
                    self.sent, self.tag = True, worker.tag
                    bot.reserved_workers.add(worker.tag)
                    starts = sorted(bot.enemy_start_locations, key=lambda s: s.distance_to(bot.start_location))
                    self.route = [p for s in starts for p in self._circle(s)] + last
            return
        scout = bot.workers.find_by_tag(self.tag) if self.tag is not None else None
        if scout is None:
            return
        if bot.time > 210 or (scout.shield == 0 and scout.health < 15):
            self.release("back to mining")
            return
        if sc.enemy_main is not None:  # their main is found: the other start locations don't matter any more
            others = [s for s in bot.enemy_start_locations if s != sc.enemy_main]
            self.route = [p for p in self.route if all(p.distance_to(s) >= 14 for s in others)]
        while self.route and scout.distance_to(self.route[0]) < 3:
            self.route.pop(0)
        if (last and sc.seen_main and sc.enemy_natural_at is None
                and config.ONE_BASE_FROM - 15 < bot.time < config.ONE_BASE_FROM + 5):
            scout.move(natural)
            return
        if not self.route:
            self.route = self._circle(sc.enemy_main_guess) + last
        scout.move(self.route[0])
