"""Openings: where ground armies can get into the area our bases cover, and how wide each way in is.

Same idea as the natural choke in bot/wall.py (a minimum cut on the pathing grid) but for any set of bases
at once and with real lengths, so widths compare between straight and diagonal chokes. Used to choose the
third base (the one that leaves the least to defend) and to size the natural wall. No per-map data.

numpy + scipy only (scipy comes with python-sc2), no game connection: tests/test_openings.py runs it on
stored map grids.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

Cell = tuple[int, int]
Pos = tuple[float, float]

RADIUS = 26          # an opening is looked for at most this far (ground steps) from one of the bases
CORE = 9             # ...and beyond the nexus and its mineral line
# (dx, dy, weight): the sum over the edges a straight line crosses is close to its length x 949, in any direction.
_STEPS = ((1, 0, 393), (0, 1, 393), (1, 1, 278), (1, -1, 278))
_SCALE = 949.0
_INF = 10 ** 8


@dataclass
class Opening:
    width: float
    center: Pos
    cells: list[Cell]


def _edges(walk: np.ndarray):
    h, w = walk.shape
    idx = np.arange(h * w).reshape(h, w)
    for dx, dy, weight in _STEPS:
        ys, xs = np.nonzero(walk)
        nx, ny = xs + dx, ys + dy
        ok = (nx < w) & (ny >= 0) & (ny < h)
        xs, ys, nx, ny = xs[ok], ys[ok], nx[ok], ny[ok]
        ok = walk[ny, nx]
        if dx and dy:
            ok &= walk[ys, nx] & walk[ny, xs]  # no squeezing between two diagonal obstacles
        yield idx[ys[ok], xs[ok]], idx[ny[ok], nx[ok]], weight, math.hypot(dx, dy)


def _snap(walk: np.ndarray, p: Pos) -> int:
    ys, xs = np.nonzero(walk)
    i = int(np.argmin((xs + 0.5 - p[0]) ** 2 + (ys + 0.5 - p[1]) ** 2))
    return int(ys[i]) * walk.shape[1] + int(xs[i])


class GroundMap:
    """Ground distances and openings on one pathing grid (indexed [y, x])."""

    def __init__(self, walk: np.ndarray) -> None:
        from scipy.sparse import coo_matrix

        self.walk = walk.astype(bool)
        a, b, length = [], [], []
        for u, v, _, dist in _edges(self.walk):
            a += [u, v]
            b += [v, u]
            length += [np.full(len(u), dist)] * 2
        n = self.walk.size
        self._graph = coo_matrix((np.concatenate(length), (np.concatenate(a), np.concatenate(b))), shape=(n, n)).tocsr()
        self._cache: dict[int, np.ndarray] = {}

    def distances(self, p: Pos) -> np.ndarray:
        """Walking distance from p to every cell (inf where there is no path)."""
        from scipy.sparse.csgraph import dijkstra

        start = _snap(self.walk, p)
        if start not in self._cache:
            self._cache[start] = dijkstra(self._graph, indices=start).reshape(self.walk.shape)
        return self._cache[start]

    def distance(self, a: Pos, b: Pos) -> float:
        return float(self.distances(a).ravel()[_snap(self.walk, b)])

    def openings(self, bases: list[Pos], enemy: Pos, radius: float = RADIUS, core: float = CORE) -> list[Opening]:
        """The narrowest set of lines that separates all `bases` from `enemy`, widest opening first.

        Empty when the enemy has no ground path to any of them.
        """
        from scipy.ndimage import label
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import breadth_first_order, maximum_flow

        near = np.min([self.distances(b) for b in bases], axis=0)
        outside, _ = label(self.walk & (near > radius), np.ones((3, 3)))
        enemy_area = outside.ravel()[_snap(self.walk, enemy)]
        if enemy_area == 0 or not math.isfinite(near.ravel()[_snap(self.walk, enemy)]):
            return []
        local = self.walk & (near <= radius + 2)
        n = self.walk.size
        source, sink = n, n + 1
        flat = near.ravel()
        a, b, cap = [], [], []
        edges = list(_edges(local))
        for u, v, weight, _ in edges:
            # Between equally narrow lines the one closer to our bases wins.
            c = (weight * (1 + 0.004 * np.minimum(flat[u], flat[v]))).astype(np.int32)
            a += [u, v]
            b += [v, u]
            cap += [c, c]
        src = np.nonzero(local.ravel() & (flat <= core))[0]
        dst = np.nonzero(local.ravel() & (flat > radius) & (outside.ravel() == enemy_area))[0]
        a += [np.full(len(src), source), dst]
        b += [src, np.full(len(dst), sink)]
        cap += [np.full(len(src), _INF, np.int32), np.full(len(dst), _INF, np.int32)]
        graph = coo_matrix((np.concatenate(cap), (np.concatenate(a), np.concatenate(b))), shape=(n + 2, n + 2), dtype=np.int32).tocsr()
        result = maximum_flow(graph, source, sink)
        flow = result.flow if hasattr(result, "flow") else result.residual  # renamed in newer scipy versions
        residual = graph - flow
        residual.data[residual.data < 0] = 0
        residual.eliminate_zeros()
        inside = np.zeros(n + 2, dtype=bool)
        inside[breadth_first_order(residual, source, return_predecessors=False)] = True
        on_line = np.zeros(n, dtype=bool)
        length = np.zeros(n)
        for u, v, weight, _ in edges:
            crossing = inside[u] != inside[v]
            ours = np.where(inside[u], u, v)[crossing]
            on_line[ours] = True
            np.add.at(length, ours, weight / _SCALE)
        parts, count = label(on_line.reshape(self.walk.shape), np.ones((3, 3)))
        length = length.reshape(self.walk.shape)
        out = []
        for i in range(1, count + 1):
            ys, xs = np.nonzero(parts == i)
            out.append(Opening(float(length[parts == i].sum()), (float(xs.mean()) + 0.5, float(ys.mean()) + 0.5),
                               [(int(x), int(y)) for x, y in zip(xs, ys)]))
        return sorted(out, key=lambda o: -o.width)


OPENING_COST = 4.0       # one more place to watch counts like this many cells of extra width
DISTANCE_COST = 0.35     # per cell of walking distance from the natural
MAX_THIRD_DISTANCE = 60.0


def rank_third_bases(ground: GroundMap, main: Pos, natural: Pos, enemy: Pos,
                     options: list[Pos]) -> list[tuple[float, Pos, list[Opening]]]:
    """Candidate third bases, best first, as (cost, position, openings we would have to hold)."""
    ranked = []
    for p in options:
        d = ground.distance(natural, p)
        if d > MAX_THIRD_DISTANCE or d >= ground.distance(enemy, p):
            continue
        ways = ground.openings([main, natural, p], enemy)
        cost = sum(o.width for o in ways) + OPENING_COST * len(ways) + DISTANCE_COST * d
        ranked.append((cost, p, ways))
    return sorted(ranked, key=lambda r: r[0])
