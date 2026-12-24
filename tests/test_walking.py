"""The two searches for walking distances against the plain way to write them, on random ground."""

import heapq
import math

import numpy as np

from bot.split import STEPS, WalkMap, walk_distance
from bot.wall import bfs


def plain(walk, start, diagonal):
    """Walk from cell to cell, always on from the closest one. diagonal: what a slanted step costs."""
    h, w = walk.shape
    dist = {start: 0.0}
    heap = [(0.0, start)]
    while heap:
        d, (x, y) = heapq.heappop(heap)
        if d > dist[x, y]:
            continue
        for dx, dy, _ in STEPS:
            n = x + dx, y + dy
            if not (0 <= n[0] < w and 0 <= n[1] < h and walk[n[1], n[0]]):
                continue
            if dx and dy and not (walk[y, n[0]] and walk[n[1], x]):
                continue    # no corner cutting through cliffs
            far = d + (diagonal if dx and dy else 1.0)
            if far < dist.get(n, math.inf):
                dist[n] = far
                heapq.heappush(heap, (far, n))
    return dist


def grounds():
    rng = np.random.default_rng(5)
    for blocked in (0.1, 0.25, 0.4):
        for _ in range(6):
            walk = rng.random((23, 31)) > blocked
            walk[11, 15] = True
            yield walk


def test_steps_in_cells():
    for walk in grounds():
        want = np.full(walk.shape, -1)
        for (x, y), d in plain(walk, (15, 11), 1.0).items():
            want[y, x] = d
        assert np.array_equal(bfs(walk, [(15, 11)]), want)


def test_steps_from_several_starts_and_from_none():
    walk = next(grounds())
    walk[2, 3] = walk[20, 28] = True
    one, other = bfs(walk, [(3, 2)]), bfs(walk, [(28, 20)])
    both = bfs(walk, [(3, 2), (28, 20)])
    reached = (one >= 0) & (other >= 0)
    assert np.array_equal(both[reached], np.minimum(one, other)[reached])
    assert (bfs(np.zeros((9, 9), dtype=bool), [(4, 4)]) == -1).all()


def test_walking_distance():
    for walk in grounds():
        far = np.array(walk_distance(walk, (15.5, 11.5)))
        want = np.full(walk.shape, math.inf)
        for (x, y), d in plain(walk, (15, 11), 1.4142).items():
            want[y, x] = d
        assert np.allclose(far, want)


def test_one_map_many_searches():
    walk = next(grounds())
    kept = WalkMap(walk)
    for start in ((15.2, 11.9), (3.0, 4.0), (29.9, 20.1)):
        assert kept.distance(start) == walk_distance(walk, start)
    assert np.isinf(np.array(WalkMap(np.zeros((9, 9), dtype=bool)).distance((4.0, 4.0)))).all()
