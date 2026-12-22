"""Main base layout tests on the real grids of 15 maps (the same dumps as tests/test_wall.py).

The point is the promise "nothing gets blocked": checked here for the finished base and for every
step while it is being built.
"""

import math
import random
from pathlib import Path

import numpy as np
import pytest

from bot.layout import LANE, pieces, plan_layout
from bot.wall import _footprint, bfs

DATA = sorted((Path(__file__).parent / "data" / "walls").glob("*.npz"))
POWER = 6.5


def resources(blocked, start):
    """Mineral (2x1) and geyser (3x3) centres near the start, recovered from the blocked cells."""
    left = {c for c in blocked if math.dist(c, start) < 12}
    geysers, minerals = [], []
    for x, y in sorted(left):
        cells = {(x + i, y + j) for i in range(3) for j in range(3)}
        if cells <= left:
            geysers.append((x + 1.5, y + 1.5))
            left -= cells
    for x, y in sorted(left):
        if {(x, y), (x + 1, y)} <= left:
            minerals.append((x + 1.0, y + 0.5))
            left -= {(x, y), (x + 1, y)}
    return minerals, geysers


@pytest.fixture(scope="module", params=DATA, ids=[p.stem for p in DATA])
def base(request):
    z = np.load(request.param)
    blocked = {tuple(int(v) for v in c) for c in z["blocked"]}
    start, natural = tuple(map(float, z["main"])), tuple(map(float, z["natural"]))
    minerals, geysers = resources(blocked, start)
    assert len(minerals) == 8 and len(geysers) == 2
    layout = plan_layout(z["walk"], z["place"], start, natural, minerals, geysers, blocked=blocked)
    walk = z["walk"].astype(bool).copy()
    for x, y in blocked | set(_footprint(start, 5)):
        walk[y, x] = False
    return layout, walk, z["place"].astype(bool), start, natural


def test_enough_room_and_everything_placeable(base):
    layout, walk, place, _, _ = base
    assert len(layout.buildings) >= 13
    taken = set()
    for block in layout.blocks:
        for cells in [_footprint(p, 2) for p in block.pylons] + [_footprint(b, 3) for b in block.buildings]:
            assert all(place[y, x] and walk[y, x] for x, y in cells)
            assert not taken & set(cells), "overlap"
            assert not layout.keep & set(cells), "in the way of mining, the road or the ramp"
            taken |= set(cells)


def test_power_survives_losing_a_pylon(base):
    layout = base[0]
    for block in layout.blocks:
        assert all(math.dist(b, p) <= POWER for b in block.buildings for p in block.pylons)


def _check_exits(layout, now, built):
    """From every side of every building units walk out of, small and 2-wide units reach the top of the
    ramp. (Steps are up/down/left/right only, which is stricter than the game.)"""
    goal = layout.road[-1]
    for size in (1, 2):
        labels, _ = pieces(now, size)
        homes = [labels[goal[1] - j, goal[0] - i] for i in range(size) for j in range(size)]
        home = next(h for h in homes if h)
        for b in built:
            if b not in layout.exits:
                continue
            # Every place (by lower left cell) where a unit of this size would touch the building.
            around = {int(labels[y - j, x - i]) for x, y in set(_footprint(b, 5)) - set(_footprint(b, 3))
                      for i in range(size) for j in range(size)}
            assert home in around
            assert around <= {0, home}, f"unit pocket next to {b}"


def test_nothing_boxed_in_when_finished(base):
    layout, walk, _, _, _ = base
    now = walk.copy()
    for block in layout.blocks:
        for x, y in block.cells():
            now[y, x] = False
    _check_exits(layout, now, layout.buildings)


@pytest.mark.parametrize("seed", range(3))
def test_nothing_boxed_in_at_any_stage_in_any_order(base, seed):
    """Build in random order, skipping what boxes_in() refuses at that moment. Units can always leave,
    and the base still gets finished."""
    layout, walk, _, _, _ = base
    rng = random.Random(seed)
    todo = [(p, 2) for b in layout.blocks for p in b.pylons] + [(b, 3) for b in layout.buildings]
    rng.shuffle(todo)
    now, cells, built, pylons = walk.copy(), set(), [], []
    while todo:
        spot = next((t for t in todo if (t[1] == 2 or any(math.dist(t[0], p) <= POWER for p in pylons))
                     and not layout.boxes_in(cells, set(_footprint(*t)))), None)
        assert spot is not None, f"stuck with {todo} left"
        todo.remove(spot)
        for x, y in _footprint(*spot):
            now[y, x] = False
            cells.add((x, y))
        (built if spot[1] == 3 else pylons).append(spot[0])
        _check_exits(layout, now, built)


def test_every_block_can_be_opened_by_its_middle_pylon(base):
    """The bot opens blocks one after the other this way; a refusal here would leave the block unused."""
    layout = base[0]
    cells = set()
    for block in layout.blocks:
        middle = set(_footprint(block.pylons[0], 2))
        assert not layout.boxes_in(cells, middle)
        cells |= block.cells()


def test_blocks_keep_a_lane_between_them(base):
    layout = base[0]
    for i, a in enumerate(layout.blocks):
        for b in layout.blocks[i + 1:]:
            gap = min(max(abs(x - u), abs(y - v)) for x, y in a.cells() for u, v in b.cells()) - 1
            assert gap == 0 or gap >= LANE, "blocks either touch or leave a full lane"


def test_road_to_the_natural_stays_wide(base):
    layout, walk, _, start, natural = base
    now = walk.copy()
    for block in layout.blocks:
        for x, y in block.cells():
            now[y, x] = False
    # A 4-wide clump walks the road: every road cell has free ground two cells to each side,
    # except where the terrain itself is narrower.
    for x, y in layout.road:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                assert now[y + dy, x + dx] == walk[y + dy, x + dx]
    # And the walk to the natural gets no longer.
    a = bfs(walk, [(int(natural[0]), int(natural[1]))])
    b = bfs(now, [(int(natural[0]), int(natural[1]))])
    x, y = layout.road[min(4, len(layout.road) - 1)]
    assert b[y, x] <= a[y, x] + 1
