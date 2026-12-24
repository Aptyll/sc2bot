"""Where the army stands between fights: two groups, one at each of our two outermost bases.

Before this, the whole army stood at the newest base, so with four bases the other side of our territory was
open (Noah, 2026-12-22). Now:

- Nothing going on and we have the bigger army: half of it at each of the two outermost bases, from SPLIT_FROM on,
  with SPLIT_MIN_BASES bases and at least SPLIT_MIN_GROUP units per half.
- No army lead: everyone together, but between those two bases instead of at the newest one, so both are close.
- Their army stands or walks where it could be at one post before the other half is there: everyone waits together, at the
  post it goes to, or in between while it can still go to either.
- A raid that one half clearly beats: only that half goes, the other keeps its post.
- Anything bigger: both halves join and Army._defend() decides, as for an undivided army.

"Outermost" is measured on foot from the enemy main, so it works for any number of bases on any map.
This file has no game connection (unit tested in tests/test_split.py). bot/army.py feeds it.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from bot.wall import Cell, nearest_walkable

Pos = tuple[float, float]
OUR_SPEED = 4.0     # cells a second, a group of stalkers around corners. Zealots without Charge are slower (3.15)
STEPS = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
         (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142)]


class WalkMap:
    """Walking distances on one grid. Listing the steps between its cells takes 3 ms, then every search another 3."""

    def __init__(self, walk: np.ndarray) -> None:
        self.walk = walk = np.asarray(walk, dtype=bool)
        h, w = walk.shape
        self.cells = np.nonzero(walk)       # (y, x) of every walkable cell
        self.number = np.full((h, w), -1, dtype=np.int32)
        self.number[self.cells] = np.arange(len(self.cells[0]), dtype=np.int32)
        ends, costs = [], []
        for dx, dy, cost in STEPS:
            here = slice(max(0, -dy), h - max(0, dy)), slice(max(0, -dx), w - max(0, dx))
            there = slice(max(0, dy), h - max(0, -dy)), slice(max(0, dx), w - max(0, -dx))
            ok = walk[here] & walk[there]
            if dx and dy:   # no corner cutting through cliffs
                ok &= walk[here[0], there[1]] & walk[there[0], here[1]]
            ends.append((self.number[here][ok], self.number[there][ok]))
            costs.append(np.full(len(ends[-1][0]), cost))
        n = len(self.cells[0])
        a, b = (np.concatenate(side) for side in zip(*ends))
        self.steps = csr_matrix((np.concatenate(costs), (a, b)), shape=(n, n))

    def distance(self, start: Pos) -> list[list[float]]:
        """Walking distance from `start` to every cell, [y][x], inf where unreachable."""
        dist = np.full(self.walk.shape, math.inf)
        first = nearest_walkable(self.walk, _cell(start), radius=8)
        if first is not None:
            dist[self.cells] = dijkstra(self.steps, indices=int(self.number[first[1], first[0]]))
        return dist.tolist()

    def to_any(self, goals: list[Cell], limit: float) -> tuple[np.ndarray, Callable[[int, int], Cell]]:
        """Walking distance from every cell to the closest of `goals`, [y, x], inf beyond `limit`, and a function that tells which one
        that is for a cell (x, y). One search, however many goals."""
        dist = np.full(self.walk.shape, math.inf)
        starts = [int(self.number[y, x]) for x, y in goals if self.number[y, x] >= 0]
        if not starts:
            return dist, lambda x, y: (x, y)
        way, _, source = dijkstra(self.steps, indices=starts, limit=limit, min_only=True, return_predecessors=True)
        dist[self.cells] = way
        ys, xs = self.cells

        def closest(x: int, y: int) -> Cell:
            goal = source[self.number[y, x]]
            return int(xs[goal]), int(ys[goal])

        return dist, closest


def walk_distance(walk: np.ndarray, start: Pos) -> list[list[float]]:
    """One search. For several on the same grid keep the WalkMap."""
    return WalkMap(walk).distance(start)


class Ground:
    """Walking distances on the terrain, in cells."""

    def __init__(self, walk: np.ndarray, ours: Pos, enemy: Pos) -> None:
        self.walk = walk
        self.map = WalkMap(walk)
        self.from_us = self.map.distance(ours)
        self.from_enemy = self.map.distance(enemy)
        self._paths: dict[Cell, list[Pos]] = {}

    def _at(self, field: list[list[float]], p: Pos) -> float:
        c = nearest_walkable(self.walk, _cell(p), radius=8)
        return math.inf if c is None else field[c[1]][c[0]]

    def to_us(self, p: Pos) -> float:
        return self._at(self.from_us, p)

    def to_enemy(self, p: Pos) -> float:
        return self._at(self.from_enemy, p)

    def walks_from(self, start: Pos) -> Callable[[Pos], float]:
        """Walking distance from one place to any other, inf where there is no way, to ask often. One search, 3 ms."""
        field = self.map.distance(start)
        return lambda p: self._at(field, p)

    def walks(self, start: Pos, ends: list[Pos]) -> list[float]:
        return list(map(self.walks_from(start), ends))

    def without(self, circles: list[tuple[Pos, float]]) -> Ground:
        """The same ground with these circles (middle, radius) cut out, for walks() and walk_between() around an army."""
        g = Ground.__new__(Ground)
        g.walk, g._paths = self.walk.copy(), {}
        h, w = self.walk.shape
        for (x, y), radius in circles:
            if radius > 0:
                rows = slice(max(0, int(y - radius)), min(h, int(y + radius) + 1))
                columns = slice(max(0, int(x - radius)), min(w, int(x + radius) + 1))
                ys, xs = np.ogrid[rows, columns]
                g.walk[rows, columns] &= np.hypot(xs + 0.5 - x, ys + 0.5 - y) >= radius
        g.map = WalkMap(g.walk)
        return g

    def path_to_enemy(self, start: Pos) -> list[Pos]:
        """The walk from `start` to the enemy main, one point per cell or so. A search takes 1 ms, so it is done once per start."""
        known = self._paths.get(_cell(start))
        if known is None:
            known = self._paths[_cell(start)] = self._path_to_enemy(start)
        return list(known)

    def _path_to_enemy(self, start: Pos) -> list[Pos]:
        c = nearest_walkable(self.walk, _cell(start), radius=8)
        field = self.from_enemy
        if c is None or math.isinf(field[c[1]][c[0]]):
            return []
        h, w = self.walk.shape
        x, y = c
        cells = [(x, y)]
        while field[y][x] > 0:
            x, y = min(((x + dx, y + dy) for dx, dy, _ in STEPS
                        if 0 <= x + dx < w and 0 <= y + dy < h
                        and not (dx and dy and not (self.walk[y, x + dx] and self.walk[y + dy, x]))),
                       key=lambda n: field[n[1]][n[0]])
            if field[y][x] >= field[cells[-1][1]][cells[-1][0]]:
                break
            cells.append((x, y))
        return self._straighten(cells)

    def walk_between(self, a: Pos, b: Pos) -> list[Pos]:
        """The walk from a to b inside our half (one search per call: cache the result)."""
        g = Ground.__new__(Ground)
        g.walk, g.from_enemy, g._paths = self.walk, self.map.distance(b), {}
        return g.path_to_enemy(a)

    def _straighten(self, cells: list[Cell]) -> list[Pos]:
        """Grid paths run diagonal first, then straight. Pull them tight, like a unit walks."""
        out = [cells[0]]
        i = 0
        while i < len(cells) - 1:
            j = min(i + 60, len(cells) - 1)
            while j > i + 1 and not self._clear(cells[i], cells[j]):
                j -= 3 if j > i + 4 else 1
            n = max(1, round(math.dist(cells[i], cells[j])))
            (ax, ay), (bx, by) = cells[i], cells[j]
            out += [(ax + (bx - ax) * k / n, ay + (by - ay) * k / n) for k in range(1, n + 1)]
            i = j
        return [(x + 0.5, y + 0.5) for x, y in out]

    def _clear(self, a: Cell, b: Cell) -> bool:
        n = max(1, int(2 * math.dist(a, b)))
        return all(self.walk[round(a[1] + (b[1] - a[1]) * k / n), round(a[0] + (b[0] - a[0]) * k / n)]
                   for k in range(n + 1))


def _cell(p: Pos) -> Cell:
    return int(p[0]), int(p[1])


def outer_bases(bases: list[Pos], ground: Ground, cover: float) -> list[int]:
    """Indexes of the two most exposed bases, the most exposed first.

    The first is the one with the shortest walk from the enemy. The second is the next one whose own attack path
    does not run past the first: a base behind the first is already covered by the army there. If every other
    base is behind the first, the next closest one.
    """
    order = sorted(range(len(bases)), key=lambda i: ground.to_enemy(bases[i]))
    if len(order) < 2:
        return order
    first = order[0]
    for i in order[1:]:
        path = ground.path_to_enemy(bases[i])
        if path and min(math.dist(p, bases[first]) for p in path) > cover:
            return [first, i]
    return order[:2]


def divide(units: list[tuple[int, str, Pos]], posts: list[Pos], current: dict[int, int],
           slack: int = 2) -> dict[int, int]:
    """Give every unit a post: tag -> 0 or 1. units are (tag, type name, position).

    Both halves get half of every unit type, so neither ends up as zealots only. Units keep the post they have;
    only when a type is off balance by more than `slack` do the ones closest to the other post change over.
    """
    out: dict[int, int] = {}
    by_type: dict[str, list[tuple[int, Pos]]] = {}
    for tag, kind, pos in units:
        by_type.setdefault(kind, []).append((tag, pos))
    extra = 0  # which side is ahead overall: odd units alternate instead of all going to the first post
    for kind in sorted(by_type):
        sides: list[list[tuple[int, Pos]]] = [[], []]
        fresh = []
        for tag, pos in by_type[kind]:
            if tag in current:
                sides[current[tag]].append((tag, pos))
            else:
                fresh.append((tag, pos))
        for tag, pos in fresh:
            a, b = len(sides[0]), len(sides[1])
            if a == b:
                nearer = 0 if math.dist(pos, posts[0]) <= math.dist(pos, posts[1]) else 1
                side = nearer if extra == 0 else (1 if extra > 0 else 0)
            else:
                side = 0 if a < b else 1
            sides[side].append((tag, pos))
        while abs(len(sides[0]) - len(sides[1])) > slack:
            big = 0 if len(sides[0]) > len(sides[1]) else 1
            move = min(sides[big], key=lambda t: math.dist(t[1], posts[1 - big]) - math.dist(t[1], posts[big]))
            sides[big].remove(move)
            sides[1 - big].append(move)
        extra += len(sides[0]) - len(sides[1])
        for side in (0, 1):
            for tag, _ in sides[side]:
                out[tag] = side
    return out


def match_posts(old: list[Pos], new: list[Pos]) -> bool:
    """True when the new posts should be swapped so the groups walk less."""
    straight = math.dist(old[0], new[0]) + math.dist(old[1], new[1])
    crossed = math.dist(old[0], new[1]) + math.dist(old[1], new[0])
    return crossed < straight


def local_answer(ratios: list[float | None], already_local: bool, start: float, stay: float) -> bool:
    """Can each half beat what is at its own side? ratios: strength per half, None where nothing attacks.

    False means: join up. The bar to split a defence is higher than the one to keep it split.
    """
    bar = stay if already_local else start
    return all(r is None or r >= bar for r in ratios)


def arrival(walks: Sequence[float], speeds: Sequence[float], ages: Sequence[float], values: Sequence[float], enough: float) -> float:
    """Seconds until enemies worth `enough` could be somewhere, inf if we don't know of that many.

    walks: how far each of them is from there, where we last saw it. ages: how long it may have been walking since.
    """
    times = np.maximum(0.0, np.asarray(walks, dtype=float) / np.asarray(speeds, dtype=float) - np.asarray(ages, dtype=float))
    order = np.argsort(times, kind="stable")
    k = int(np.searchsorted(np.cumsum(np.asarray(values, dtype=float)[order]), enough))
    return float(times[order][k]) if k < len(order) else math.inf


def waiting_place(first: float, second: float, between: float, spare: float, margin: float = 0.0, here: float | None = None,
                  gain: float = 0.0) -> float | None:
    """How far from the first post, on the way to the second one, everyone waits together. None: their army is so far away
    that wherever it goes, the half at the other post is there `spare` seconds before it.

    first, second: seconds until they could be at each post. between: from one post to the other. We wait where we have the
    same time left to both posts: an army that can still go either way finds us in the middle, one that has chosen finds us
    at the post it goes to. here: where we wait already. We stay as long as we can be at both posts `margin` seconds before them,
    or the best place would give us less than `gain` seconds more: walking costs the formation, and what we know of them changes
    every second.
    """
    if min(first, second) >= between / OUR_SPEED + spare:
        return None

    def left(x: float) -> float:
        return min(first - x / OUR_SPEED, second - (between - x) / OUR_SPEED)

    if here is not None and left(here) >= margin:
        return here
    ahead = max(-between, min(between, OUR_SPEED * (first - second)))      # also when they can't get to one of them
    best = (between + ahead) / 2
    return here if here is not None and left(best) - left(here) < gain else best


def gathered(units: list[Pos], where: Pos, radius: float, share: float, worth: list[float] | None = None) -> bool:
    """Is at least `share` of the army within `radius` of `where`? By number, or by what each unit is worth."""
    worth = worth or [1.0] * len(units)
    return not units or sum(w for u, w in zip(units, worth) if math.dist(u, where) <= radius) >= share * sum(worth)
