"""Ways around raiders for probes that have to go, and quiet spots to wait until the raiders are gone.

Why: a probe that left its mineral line took the shortest way to the next base. In 24 recorded ladder games every road out
led past the raiders in 28 of 73 raids, and in a replayed one 10 of 12 fleeing probes ran right into the enemy army.

One search answers for every probe at once. It starts at all places a probe could go to (the bases that are open, and
every spot where it could wait) and spreads over the walkable map. A step where raiders can shoot costs extra, by how
fast they kill, and so does waiting close to them or on their side of our bases. What comes out is the way that costs a
probe the least: walking, the work it loses at a crowded base or while it waits, and its share of the probes that get shot.

No game connection in this file (tests/test_safe_way.py). bot/probe_safety.py feeds it and gives the orders.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from bot import config
from bot.split import STEPS, WalkMap
from bot.wall import Cell, nearest_walkable

Pos = tuple[float, float]
Gun = tuple[float, float, float, float]    # x, y, how far it reaches, minerals of probes it kills per second

PROBE_SPEED = 3.94


@dataclass
class Way:
    goal: int | None      # tag of the base it leads to. None: a quiet spot to wait
    cells: list[Cell]     # every cell on the way, starting where the probe is
    seconds: float        # to walk it
    shot: float           # minerals of probes that raiders kill when a group walks it, without the first few seconds
    cost: float           # all of it, in seconds of one probe's work


class SafeWays:
    def __init__(self, walk: np.ndarray, home: Pos | None = None) -> None:
        """home: our start location. Their next units come from the other side."""
        self.map = WalkMap(walk)
        self.walk = self.map.walk
        steps = self.map.steps
        self._from = np.repeat(np.arange(steps.shape[0]), np.diff(steps.indptr))
        self._seconds = steps.data / PROBE_SPEED
        self._discs: dict[int, np.ndarray] = {}
        self._cones: dict[int, np.ndarray] = {}
        first = None if home is None else nearest_walkable(self.walk, (int(home[0]), int(home[1])), radius=8)
        self._home = (np.zeros(steps.shape[0]) if first is None
                      else dijkstra(steps, indices=int(self.map.number[first[1], first[0]])) / PROBE_SPEED)

    def seconds_home(self, pos: Pos) -> float:
        c = nearest_walkable(self.walk, (int(pos[0]), int(pos[1])), radius=8)
        return math.inf if c is None else float(self._home[self.map.number[c[1], c[0]]])

    def plan(self, guns: list[Gun], bases: dict[int, tuple[Pos, float]], group: int, wait: bool = True,
             outermost: float = math.inf) -> Plan:
        """bases: tag -> (where, seconds of work a probe loses there because it is crowded). group: probes on the move.
        wait: a spot to wait will do as well. outermost: seconds from home to our furthest base."""
        risk, near = np.zeros(self.walk.shape), np.zeros(self.walk.shape)
        for x, y, reach, rate in guns:
            self._add(self._disc(reach), x, y, risk, rate * (1.0 - config.WAY_EDGE_SHARE))
            self._add(self._disc(reach + config.WAY_EDGE), x, y, risk, rate * config.WAY_EDGE_SHARE)
            self._add(self._cone(reach), x, y, near, rate)
        share = 1.0 / (max(1, group) * config.PROBE_MINES)     # minerals of the whole group -> seconds of one probe
        there = risk[self.map.cells] * share
        steps, n = self.map.steps, self.map.steps.shape[0]
        costs = self._seconds * (1.0 + (there[self._from] + there[steps.indices]) / 2)

        # One more node leads to every place a probe could go to, at the price of being there.
        waits = np.full(n, math.inf)
        if wait and guns:
            waits = (config.HIDE_SECONDS * (1.0 + there) + config.HIDE_THREAT * share * near[self.map.cells]
                     + config.HIDE_FORWARD * np.maximum(0.0, np.nan_to_num(self._home, posinf=0.0) - outermost))
        prices, goals = waits.copy(), {}
        for tag, (where, price) in bases.items():
            c = nearest_walkable(self.walk, (int(where[0]), int(where[1])), radius=8)
            if c is not None and price < prices[i := int(self.map.number[c[1], c[0]])]:
                prices[i], goals[i] = price, tag
        ends = np.nonzero(np.isfinite(prices))[0].astype(steps.indices.dtype)
        graph = csr_matrix((np.concatenate([costs, prices[ends]]), np.concatenate([steps.indices, ends]),
                            np.concatenate([steps.indptr, [len(costs) + len(ends)]])), shape=(n + 1, n + 1))
        dist, came_from = dijkstra(graph, indices=n, return_predecessors=True)
        return Plan(self, risk, near, waits, goals, dist, came_from)

    def heading(self, dist: list[list[float]], start: Cell) -> Cell:
        """Where a unit walks first on its shortest way down these distances: the furthest cell it reaches in a straight line."""
        (x, y), h, w = start, len(dist), len(dist[0])
        best = start
        for k in range(1, config.GHOST_LOOK + 1):
            nx, ny = min(((x + dx, y + dy) for dx, dy, _ in STEPS if 0 <= x + dx < w and 0 <= y + dy < h),
                         key=lambda c: dist[c[1]][c[0]])
            if dist[ny][nx] >= dist[y][x]:
                break
            x, y = nx, ny
            if k % 6 == 0 or dist[y][x] == 0:
                if not all(self.walk[cy, cx] for cx, cy in _line(start, (x, y))):
                    break
                best = (x, y)
        return best

    def _disc(self, reach: float) -> np.ndarray:
        r = math.ceil(reach)
        if r not in self._discs:
            yy, xx = np.ogrid[-r:r + 1, -r:r + 1]
            self._discs[r] = (xx * xx + yy * yy <= r * r).astype(float)
        return self._discs[r]

    def _cone(self, reach: float) -> np.ndarray:
        """1 where they can shoot, less and less further out."""
        r = math.ceil(reach)
        if r not in self._cones:
            far = r + math.ceil(config.HIDE_GAP)
            yy, xx = np.ogrid[-far:far + 1, -far:far + 1]
            self._cones[r] = np.clip(1.0 - (np.sqrt(xx * xx + yy * yy) - r) / config.HIDE_GAP, 0.0, 1.0)
        return self._cones[r]

    @staticmethod
    def _add(what: np.ndarray, x: float, y: float, grid: np.ndarray, value: float) -> None:
        """Add this shape around a point to the grid."""
        (h, w), cx, cy, r = grid.shape, int(x), int(y), what.shape[0] // 2
        x0, x1, y0, y1 = max(0, cx - r), min(w, cx + r + 1), max(0, cy - r), min(h, cy + r + 1)
        if x0 < x1 and y0 < y1:
            grid[y0:y1, x0:x1] += value * what[y0 - cy + r:y1 - cy + r, x0 - cx + r:x1 - cx + r]


class Plan:
    """The answers of one search."""

    def __init__(self, ways: SafeWays, risk: np.ndarray, near: np.ndarray, waits: np.ndarray, goals: dict[int, int],
                 dist: np.ndarray, came_from: np.ndarray) -> None:
        self.risk = risk
        self._ways, self._near, self._waits, self._goals = ways, near, waits, goals
        self._dist, self._came_from = dist, came_from

    def way(self, pos: Pos) -> Way | None:
        """The best way for a probe that stands there. None: it cannot get anywhere."""
        walk, number = self._ways.walk, self._ways.map.number
        c = nearest_walkable(walk, (int(pos[0]), int(pos[1])), radius=8)
        if c is None:
            return None
        i, last = int(number[c[1], c[0]]), len(self._dist) - 1
        cost, here = float(self._dist[i]), float(self._waits[i])
        if math.isinf(cost):
            return None
        if here <= cost + config.HIDE_SLACK:
            return Way(None, [c], 0.0, self._threat(c), here)      # no other spot is much better than this one
        ys, xs = self._ways.map.cells
        cells, seconds, shot = [c], 0.0, 0.0
        while (j := int(self._came_from[i])) != last:
            x, y = int(xs[j]), int(ys[j])
            step = math.dist(cells[-1], (x, y)) / PROBE_SPEED
            seconds += step
            if seconds > config.EXPOSED_SECONDS:
                shot += step * float(self.risk[y, x])
            cells.append((x, y))
            i = j
        goal = self._goals.get(i)
        return Way(goal, cells, seconds, shot + (self._threat(cells[-1]) if goal is None else 0.0), cost)

    def _threat(self, c: Cell) -> float:
        """Minerals of probes that raiders this close will shoot if the group waits here."""
        return config.HIDE_THREAT * float(self._near[c[1], c[0]])

    def next_stop(self, way: Way) -> Pos:
        """The point to walk to now: as far ahead as a straight line is no more dangerous than the way itself."""
        walk = self._ways.walk
        (sx, sy), best, worst = way.cells[0], way.cells[min(1, len(way.cells) - 1)], 0.0
        for x, y in way.cells[1:config.WAY_LOOK + 1]:
            worst = max(worst, float(self.risk[y, x]))
            if all(walk[cy, cx] and self.risk[cy, cx] <= worst + 1.0 for cx, cy in _line((sx, sy), (x, y))):
                best = (x, y)
        return best[0] + 0.5, best[1] + 0.5

    def same_way(self, way: Way, there: Cell) -> bool:
        """Does somebody who walks straight to that cell stay on the next part of this way, and in no more danger?"""
        ahead = way.cells[:config.GHOST_AHEAD + 1]
        (sx, sy), far = way.cells[0], math.dist(way.cells[0], there)
        walked = min(far, sum(math.dist(a, b) for a, b in zip(ahead, ahead[1:])))
        if walked < 2:
            return False
        end = round(sx + (there[0] - sx) * walked / far), round(sy + (there[1] - sy) * walked / far)
        if min(math.dist(end, c) for c in ahead[1:]) > config.GHOST_OFF:
            return False
        worst = max(float(self.risk[y, x]) for x, y in ahead)
        return all(self.risk[y, x] <= worst + 1.0 for x, y in _line((sx, sy), end))


def _line(a: Cell, b: Cell) -> list[Cell]:
    """The cells of a straight line, without the first."""
    n = max(abs(b[0] - a[0]), abs(b[1] - a[1]))
    return [(round(a[0] + (b[0] - a[0]) * k / n), round(a[1] + (b[1] - a[1]) * k / n)) for k in range(1, n + 1)]
