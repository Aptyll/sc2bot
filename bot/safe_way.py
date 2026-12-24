"""Ways around raiders for probes that have to go, and quiet spots to wait until the raiders are gone.

Why: a probe that left its mineral line took the shortest way to the next base. In 24 recorded ladder games every road out
led past the raiders in 28 of 73 raids, and in a replayed one 10 of 12 fleeing probes ran right into the enemy army.

One search answers for every probe at once. It starts at all places a probe could go to (the bases that are open, and
the edge of everything that is far from raiders) and spreads over the walkable map. A step where raiders can shoot costs
extra, by how fast they kill. What comes out is the way that costs a probe the least: walking, the work it loses at a
crowded base or while it waits, and its share of the probes that get shot on the way.

No game connection in this file (tests/test_safe_way.py). bot/probe_safety.py feeds it and gives the orders.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from bot import config
from bot.split import WalkMap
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
    def __init__(self, walk: np.ndarray) -> None:
        self.map = WalkMap(walk)
        self.walk = self.map.walk
        steps = self.map.steps
        self._from = np.repeat(np.arange(steps.shape[0]), np.diff(steps.indptr))
        self._seconds = steps.data / PROBE_SPEED
        self._discs: dict[int, np.ndarray] = {}

    def plan(self, guns: list[Gun], bases: dict[int, tuple[Pos, float]], group: int, wait: bool = True) -> Plan:
        """bases: tag -> (where, seconds of work a probe loses there because it is crowded). group: probes on the move.
        wait: a quiet spot will do as well."""
        risk, quiet = np.zeros(self.walk.shape), self.walk.copy()
        for x, y, reach, rate in guns:
            self._disc(x, y, reach, risk, rate * (1.0 - config.WAY_EDGE_SHARE))
            self._disc(x, y, reach + config.WAY_EDGE, risk, rate * config.WAY_EDGE_SHARE)
            self._disc(x, y, max(config.HIDE_GAP, reach + config.WAY_EDGE), quiet, False)
        there = risk[self.map.cells] / (max(1, group) * config.PROBE_MINES)
        steps, n = self.map.steps, self.map.steps.shape[0]
        costs = self._seconds * (1.0 + (there[self._from] + there[steps.indices]) / 2)

        # One more node leads to every place a probe could go to, at the price of being there.
        goals: dict[int, int] = {}
        doors: dict[int, float] = {}
        for tag, (where, price) in bases.items():
            c = nearest_walkable(self.walk, (int(where[0]), int(where[1])), radius=8)
            if c is not None:
                i = int(self.map.number[c[1], c[0]])
                goals[i], doors[i] = tag, price
        loud = self.walk & ~quiet
        near_loud = np.zeros_like(loud)
        near_loud[1:] |= loud[:-1]
        near_loud[:-1] |= loud[1:]
        near_loud[:, 1:] |= loud[:, :-1]
        near_loud[:, :-1] |= loud[:, 1:]
        edge = self.map.number[quiet & near_loud] if wait else self.map.number[:0, 0]
        ends = np.concatenate([np.fromiter(doors, dtype=np.int32, count=len(doors)), edge[~np.isin(edge, list(doors))]])
        prices = np.full(len(ends), config.HIDE_SECONDS)
        prices[:len(doors)] = list(doors.values())
        graph = csr_matrix((np.concatenate([costs, prices]), np.concatenate([steps.indices, ends]),
                            np.concatenate([steps.indptr, [len(costs) + len(ends)]])), shape=(n + 1, n + 1))
        dist, came_from = dijkstra(graph, indices=n, return_predecessors=True)
        return Plan(self, risk, quiet if wait and guns else np.zeros_like(quiet), goals, dist, came_from)

    def _disc(self, x: float, y: float, reach: float, grid: np.ndarray, value: float | bool) -> None:
        """Add a value to every cell that close. For a grid of yes and no: set it."""
        r = math.ceil(reach)
        disc = self._discs.get(r)
        if disc is None:
            yy, xx = np.ogrid[-r:r + 1, -r:r + 1]
            disc = self._discs[r] = xx * xx + yy * yy <= r * r
        (h, w), cx, cy = grid.shape, int(x), int(y)
        x0, x1, y0, y1 = max(0, cx - r), min(w, cx + r + 1), max(0, cy - r), min(h, cy + r + 1)
        if x0 >= x1 or y0 >= y1:
            return
        part, there = grid[y0:y1, x0:x1], disc[y0 - cy + r:y1 - cy + r, x0 - cx + r:x1 - cx + r]
        if grid.dtype == bool:
            part[there] = value
        else:
            part[there] += value


class Plan:
    """The answers of one search."""

    def __init__(self, ways: SafeWays, risk: np.ndarray, quiet: np.ndarray, goals: dict[int, int], dist: np.ndarray,
                 came_from: np.ndarray) -> None:
        self.risk, self.quiet = risk, quiet
        self._ways, self._goals, self._dist, self._came_from = ways, goals, dist, came_from

    def way(self, pos: Pos) -> Way | None:
        """The best way for a probe that stands there. None: it cannot get anywhere."""
        walk, number = self._ways.walk, self._ways.map.number
        c = nearest_walkable(walk, (int(pos[0]), int(pos[1])), radius=8)
        if c is None:
            return None
        i, last = int(number[c[1], c[0]]), len(self._dist) - 1
        cost = float(self._dist[i])
        ys, xs = self._ways.map.cells
        cells, seconds, shot, goal = [c], 0.0, 0.0, None
        if math.isfinite(cost):
            while (j := int(self._came_from[i])) != last:
                x, y = int(xs[j]), int(ys[j])
                step = math.dist(cells[-1], (x, y)) / PROBE_SPEED
                seconds += step
                if seconds > config.EXPOSED_SECONDS:
                    shot += step * float(self.risk[y, x])
                cells.append((x, y))
                i = j
            goal = self._goals.get(i)
        elif not self.quiet[c[1], c[0]]:
            return None
        if goal is None and self.quiet[c[1], c[0]] or cost > config.HIDE_SECONDS and self.quiet[c[1], c[0]]:
            return Way(None, [c], 0.0, 0.0, config.HIDE_SECONDS)     # this spot is as good as any other
        return Way(goal, cells, seconds, shot, cost)

    def next_stop(self, way: Way) -> Pos:
        """The point to walk to now: as far ahead as a straight line is no more dangerous than the way itself."""
        walk = self._ways.walk
        (sx, sy), best, worst = way.cells[0], way.cells[min(1, len(way.cells) - 1)], 0.0
        for x, y in way.cells[1:config.WAY_LOOK + 1]:
            worst = max(worst, float(self.risk[y, x]))
            n = max(abs(x - sx), abs(y - sy))
            line = ((round(sx + (x - sx) * k / n), round(sy + (y - sy) * k / n)) for k in range(1, n + 1))
            if all(walk[cy, cx] and self.risk[cy, cx] <= worst + 1.0 for cx, cy in line):
                best = (x, y)
        return best[0] + 0.5, best[1] + 0.5
