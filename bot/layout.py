"""Building layout of the main base, computed from the map's terrain. No per-map data.

One repeating block, always the same way round, with walking lanes between blocks:

    GGG PP GGG      G = a 3x3 building (gateway, core, forge, twilight, robo, stargate...)
    GGG PP GGG      P = pylons, three in a column
    GGG PP GGG
    GGG PP GGG      8 x 6 cells, no hole inside. Every building has a full side on a lane, and is in
    GGG PP GGG      reach of all three pylons, so losing one pylon doesn't switch the block off.
    GGG PP GGG

Lanes are LANE cells wide. The biggest ground units (colossus, archon, immortal) are 2 cells wide.

1. The main is the buildable ground connected to our start: ramps are walkable but not buildable, so
   they end it.
2. Kept free: the mining lanes, a ring around the nexus, the top of each way out, and a wide road
   from the nexus to the way towards the natural.
3. Every alignment of the block grid (both orientations) is tried. The one that fits the wanted
   number of buildings closest together, nearest the nexus, wins. At cliffs a block may lose a building.
4. No building may cut off ground from the rest of the main. Pockets that only trap 2-wide units, and
   nooks of up to NOOK cells, are avoided first, then allowed if the main is too small otherwise: the
   buildings next to one are left out of `exits`, so they never get a building that units walk out of.

Pure numpy/scipy + Python (no game connection), so tests/test_layout.py runs it on real map grids.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

import numpy as np
from scipy.ndimage import label  # burnysc2 depends on scipy

from bot.wall import _footprint, bfs, nearest_walkable

Cell = tuple[int, int]  # (x, y)
Pos = tuple[float, float]

LANE = 3               # cells between blocks
NEXUS_RING = 3         # free cells around the nexus
ROAD_HALF_WIDTH = 2.5  # the road from the nexus to the ramp is about twice this wide
BEHIND_MINERALS = 8.0  # free radius around the middle of the mineral line
RAMP_CLEAR = 5.0       # free radius at the top of the ramp to the natural
EXIT_CLEAR = 3.0       # free radius at any other way out of the main
WANTED = 20            # 3x3 slots to plan for: 14 gateways and all tech, minus the ones in the natural wall
NOOK = 3               # cells: a corner this small between a building and a cliff may be cut off
MAX_CORNER = 20        # cells: the most ground a half-built block may close off for a while
TRIES = 60             # alignments that get the pocket check
FINALISTS = 6          # of those, how many get filled up before picking the best
MAX_RADIUS = 34.0      # never plan further than this from the nexus
SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))

# Offsets from the block's lower left corner. The middle pylon comes first: it alone powers all four.
_BUILDINGS = ((1.5, 1.5), (1.5, 4.5), (6.5, 1.5), (6.5, 4.5))
_PYLONS = ((4.0, 3.0), (4.0, 1.0), (4.0, 5.0))
_BLOCK_W, _BLOCK_H = 8, 6


@dataclass
class Block:
    pylons: list[Pos]     # 2x2 centres, the middle one first
    buildings: list[Pos]  # 3x3 centres

    def cells(self) -> set[Cell]:
        out = {c for p in self.pylons for c in _footprint(p, 2)}
        return out.union(*(_footprint(b, 3) for b in self.buildings))


@dataclass
class Layout:
    blocks: list[Block]                             # the order to build them in
    main: set[Cell] = field(default_factory=set)    # buildable ground of the main
    keep: set[Cell] = field(default_factory=set)    # ground no building may take
    road: list[Cell] = field(default_factory=list)  # nexus to ramp
    exits: set[Pos] = field(default_factory=set)    # buildings every unit can walk away from
    pockets: set[Cell] = field(default_factory=set)  # ground some unit can't leave in the finished base
    ground: _Ground | None = None

    def __post_init__(self) -> None:
        self.reserved = self.pockets.union(*(b.cells() for b in self.blocks))
        self._boxed_for: frozenset[Cell] = frozenset()      # what was built when we last looked...
        self._boxed: dict[frozenset[Cell], bool] = {}       # ...and what boxes_in() said then

    @property
    def buildings(self) -> list[Pos]:
        return [b for block in self.blocks for b in block.buildings]

    def boxes_in(self, built: set[Cell], new: set[Cell]) -> bool:
        """Would building on `new` seal off ground, given the cells that are built on right now?

        The finished base has no sealed holes, but a half-built one can: two touching blocks close a
        gap between their pylons before the last pylon stands, and units then appear in it. A small
        closed corner is fine if no building of `exits` is planned next to it: nothing ever appears there.
        """
        if not any((x + dx, y + dy) in self.main for x, y in new for dx in (-2, 0, 2) for dy in (-2, 0, 2)):
            return False    # at another base (the search below takes 3 ms, and up to a hundred spots are tried there)
        # A building that finds no place asks again seven times a second, sometimes for minutes.
        if built != self._boxed_for:
            self._boxed_for, self._boxed = frozenset(built), {}
        spot = frozenset(new)
        if spot not in self._boxed:
            self._boxed[spot] = self._would_box_in(built, new)
        return self._boxed[spot]

    def _would_box_in(self, built: set[Cell], new: set[Cell]) -> bool:
        inside = self.road[0] if self.road else next(iter(self.main))
        before, _ = self.ground.pockets(built, self.main, inside)
        after, _ = self.ground.pockets(built | new, self.main, inside)
        fresh = after - before - self.pockets
        if not fresh:
            return False
        beside_exits = {c for b in self.exits for c in _around(b)}
        while fresh:
            # The whole closed area around one new cell.
            stack = [next(iter(fresh))]
            area = set(stack)
            while stack:
                x, y = stack.pop()
                for c in ((x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                    if c in after and c not in area:
                        area.add(c)
                        stack.append(c)
            if len(area) > MAX_CORNER or area & beside_exits:
                return True
            fresh -= area
        return False

    def pylon_order(self, block: Block) -> list[Pos]:
        """The block's second and third pylon, those between two others first: they close gaps."""
        pylons = [p for b in self.blocks for p in b.pylons]
        return sorted(block.pylons[1:], key=lambda p: -sum(0 < _dist(p, q) < 2.5 for q in pylons))


def main_ground(place: np.ndarray, start: Pos) -> set[Cell]:
    """Buildable cells connected to the start location."""
    h, w = place.shape
    first = nearest_walkable(place, (int(start[0]), int(start[1])), radius=8)
    if first is None:
        return set()
    seen = {first}
    q = deque([first])
    while q:
        x, y = q.popleft()
        for dx, dy in SIDES:
            c = (x + dx, y + dy)
            if c not in seen and 0 <= c[0] < w and 0 <= c[1] < h and place[c[1], c[0]] and _dist(c, start) <= MAX_RADIUS:
                seen.add(c)
                q.append(c)
    return seen


def pieces(free: np.ndarray, size: int) -> tuple[np.ndarray, int]:
    """Label the places a size x size unit can stand (by lower left cell), connected by the steps it can take."""
    fits = free.copy()
    for k in range(1, size):
        fits[:-k, :] &= free[k:, :]
        fits[-k:, :] = False
    if size > 1:
        rows = fits.copy()
        for k in range(1, size):
            fits[:, :-k] &= rows[:, k:]
            fits[:, -k:] = False
    return label(fits)


def _road(walk: np.ndarray, start: Pos, natural: Pos) -> list[Cell]:
    """Cells of a shortest ground path from the nexus to the natural."""
    goal = nearest_walkable(walk, (int(natural[0]), int(natural[1])), radius=8)
    if goal is None:
        return []
    dist = bfs(walk, [goal])
    c = nearest_walkable(walk, (int(start[0]), int(start[1])), radius=8)
    if c is None or dist[c[1], c[0]] < 0:
        return []
    h, w = walk.shape
    path = [c]
    while dist[c[1], c[0]] > 0:
        x, y = c
        options = [(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                   if 0 <= x + dx < w and 0 <= y + dy < h and dist[y + dy, x + dx] == dist[y, x] - 1
                   and (not (dx and dy) or (walk[y, x + dx] and walk[y + dy, x]))]
        if not options:
            break
        c = min(options, key=lambda o: _dist(o, natural))  # the straightest of the equally short steps
        path.append(c)
    return path


def _straight(main: set[Cell], a: Cell, b: Cell) -> list[Cell] | None:
    """The cells from a to b in a straight line, or None if the line leaves the main."""
    n = max(abs(b[0] - a[0]), abs(b[1] - a[1]), 1)
    line = [(round(a[0] + (b[0] - a[0]) * i / n), round(a[1] + (b[1] - a[1]) * i / n)) for i in range(n + 1)]
    return line if all(c in main for c in line) else None


def plan_layout(walk: np.ndarray, place: np.ndarray, start: Pos, natural: Pos,
                minerals: list[Pos], geysers: list[Pos], wanted: int = WANTED,
                blocked: set[Cell] | None = None) -> Layout | None:
    """The layout of the main, or None if nothing fits. walk/place are indexed [y, x].

    blocked: cells the grids show as free but aren't (resources). Shaped for the start of the game: our
    nexus is added here.
    """
    walk, place = walk.astype(bool).copy(), place.astype(bool).copy()
    nexus = set(_footprint(start, 5))
    for x, y in nexus:
        walk[y, x] = place[y, x] = True  # opened to flood from, blocked again below
    for x, y in blocked or ():
        if 0 <= y < walk.shape[0] and 0 <= x < walk.shape[1]:
            walk[y, x] = place[y, x] = False
    main = main_ground(place, start)
    if not main:
        return None
    path = _road(walk, start, natural)
    # The path may leave the main and touch it again below the ramp: only its first stretch counts.
    inside = 0
    while inside < len(path) and path[inside] in main:
        inside += 1
    road = path[:inside]
    if road:  # grid paths zigzag: walk straight where the ground allows, it wastes less of it
        road = _straight(main, road[0], road[-1]) or road
    keep = _keep_free(walk, main, start, minerals, geysers, road, inside < len(path))
    for x, y in nexus:
        walk[y, x] = False

    free = main - keep - nexus
    anchor = _towards(start, road[-1], 9.0) if road else start
    options: list[tuple[float, list[Block]]] = []
    for turned in (False, True):
        blocks_at = _block_lookup(free, turned)
        for stacked in (1, 2, 3):
            along = _BLOCK_H * stacked + LANE
            px, py = (along, _BLOCK_W + LANE) if turned else (_BLOCK_W + LANE, along)
            for ox in range(px):
                for oy in range(py):
                    blocks = blocks_at(ox, oy, px, py, stacked)
                    if blocks:
                        blocks.sort(key=lambda b: _block_cost(b, start, anchor))
                        options.append((_layout_cost(blocks, start, anchor, wanted), blocks))
    # The pocket check is the slow part, so only the most promising alignments get it.
    options.sort(key=lambda o: o[0])
    ground = _Ground(walk, start)
    checked: list[tuple[float, list[Block]]] = []
    for cost, blocks in options[:TRIES]:
        kept = ground.without_pockets(blocks, wanted)
        if kept:
            checked.append((_layout_cost(kept, start, anchor, wanted), kept))
    checked.sort(key=lambda o: o[0])
    chosen: list[Block] = []
    for _, blocks in checked[:FINALISTS]:
        blocks = _fill_up(blocks, free, ground, start, anchor, wanted)
        if not chosen or _layout_cost(blocks, start, anchor, wanted) < _layout_cost(chosen, start, anchor, wanted):
            chosen = blocks
    if not chosen:
        return None
    pockets, open_ground = ground.pockets({c for b in chosen for c in b.cells()}, main, road[0] if road else (int(start[0]), int(start[1])))
    exits = {b for block in chosen for b in block.buildings
             if not _around(b) & pockets and _around(b) & open_ground}
    return Layout(chosen, main, keep, road, exits, pockets, ground)


def _around(b: Pos) -> set[Cell]:
    """The cells touching a 3x3 building, corners included."""
    return set(_footprint(b, 5)) - set(_footprint(b, 3))


def _fill_up(blocks: list[Block], free: set[Cell], ground: _Ground, start: Pos, anchor: Pos, wanted: int) -> list[Block]:
    """Small mains don't fit enough on one grid: add blocks anywhere a lane still fits around them."""
    for big_units in (True, False):
        n = sum(len(b.buildings) for b in blocks)
        if n >= wanted:
            break
        taken = {c for b in blocks for c in b.cells()}
        left = free - _grown(taken)
        extra = [b for turned in (False, True) for ox in range(_BLOCK_W) for oy in range(_BLOCK_W)
                 for b in _block_lookup(left, turned)(ox, oy, _BLOCK_W, _BLOCK_W, 1)]
        extra.sort(key=lambda b: _block_cost(b, start, anchor))
        blocks = blocks + ground.without_pockets(extra, wanted - n, after=blocks, big_units=big_units)
    return blocks


def _grown(cells: set[Cell]) -> set[Cell]:
    """The cells plus a lane around them."""
    return {(x + dx, y + dy) for x, y in cells for dx in range(-LANE, LANE + 1) for dy in range(-LANE, LANE + 1)}


def _layout_cost(blocks: list[Block], start: Pos, anchor: Pos, wanted: int) -> float:
    n, cost = 0, 0.0
    for b in blocks:
        if n >= wanted:
            break
        n += len(b.buildings)
        cost += _block_cost(b, start, anchor) * len(b.buildings)
    # Missing buildings weigh more than any distance.
    return cost / max(n, 1) + 100.0 * max(0, wanted - n)


def _keep_free(walk: np.ndarray, main: set[Cell], start: Pos, minerals: list[Pos], geysers: list[Pos],
               road: list[Cell], has_exit: bool) -> set[Cell]:
    keep: set[Cell] = set()
    ring = 2.5 + NEXUS_RING
    for c in main:
        if abs(c[0] + 0.5 - start[0]) < ring and abs(c[1] + 0.5 - start[1]) < ring:
            keep.add(c)
    # Mining: the straight lines probes walk, a border around each resource, and the strip right behind
    # the mineral line (units there would have to go around the minerals).
    for r in minerals + geysers:
        steps = max(1, int(_dist(r, start)))
        for i in range(steps + 1):
            keep |= _disc((start[0] + (r[0] - start[0]) * i / steps, start[1] + (r[1] - start[1]) * i / steps), 2.5)
        keep |= _disc(r, 4.0)
    if minerals:
        mid = (sum(m[0] for m in minerals) / len(minerals), sum(m[1] for m in minerals) / len(minerals))
        keep |= {c for c in main if _dist(c, mid) < BEHIND_MINERALS}
    for c in road:
        keep |= _disc((c[0] + 0.5, c[1] + 0.5), ROAD_HALF_WIDTH)
    h, w = walk.shape
    for x, y in main:
        # A way out: walkable ground that isn't buildable main, wide enough to be a ramp.
        if any(0 <= x + dx < w and 0 <= y + dy < h and walk[y + dy, x + dx] and (x + dx, y + dy) not in main
               for dx, dy in SIDES):
            keep |= _disc((x + 0.5, y + 0.5), EXIT_CLEAR)
    if road and has_exit:
        keep |= _disc((road[-1][0] + 0.5, road[-1][1] + 0.5), RAMP_CLEAR)
    return keep


def _block_lookup(free: set[Cell], turned: bool):
    """A function giving every usable block for a grid offset. Footprint checks are shared between offsets."""
    buildings = [(y, x) if turned else (x, y) for x, y in _BUILDINGS]
    pylons = [(y, x) if turned else (x, y) for x, y in _PYLONS]
    xs, ys = [c[0] for c in free], [c[1] for c in free]
    cache: dict[tuple[float, float, int], bool] = {}

    def fits(p: Pos, size: int) -> bool:
        key = (p[0], p[1], size)
        if key not in cache:
            cache[key] = all(c in free for c in _footprint(p, size))
        return cache[key]

    def blocks_at(ox: int, oy: int, px: int, py: int, stacked: int) -> list[Block]:
        out = []
        if not free:
            return out
        corners = [(x, y) for x in range((min(xs) // px - 1) * px + ox, max(xs) + 1, px)
                   for y in range((min(ys) // py - 1) * py + oy, max(ys) + 1, py)]
        for x, y in corners:
            for k in range(stacked):
                x0, y0 = (x + k * _BLOCK_H, y) if turned else (x, y + k * _BLOCK_H)
                if not fits((x0 + pylons[0][0], y0 + pylons[0][1]), 2):
                    continue
                b = [(x0 + dx, y0 + dy) for dx, dy in buildings if fits((x0 + dx, y0 + dy), 3)]
                if len(b) >= 2:
                    out.append(Block([(x0 + dx, y0 + dy) for dx, dy in pylons if fits((x0 + dx, y0 + dy), 2)], b))
        return out

    return blocks_at


def _block_cost(b: Block, start: Pos, anchor: Pos) -> float:
    """Near the nexus and the road; full blocks before ones cut by a cliff."""
    p = b.pylons[0]
    return 0.5 * _dist(p, start) + 0.5 * _dist(p, anchor) + 3.0 * (4 - len(b.buildings))


class _Ground:
    """Free ground around the main, to check that new buildings never cut it into more pieces."""

    def __init__(self, walk: np.ndarray, start: Pos) -> None:
        r = int(MAX_RADIUS) + 4
        self.x0, self.y0 = max(0, int(start[0]) - r), max(0, int(start[1]) - r)
        self.free = walk[self.y0:self.y0 + 2 * r + 1, self.x0:self.x0 + 2 * r + 1].copy()

    @staticmethod
    def _pieces(free: np.ndarray, nook: int = 0) -> tuple[int, int]:
        """How many separate pieces of ground there are for small units and for the biggest ones."""
        small, n = pieces(free, 1)
        if nook:
            n = int((np.bincount(small.ravel())[1:] > nook).sum())
        return n, pieces(free, 2)[1]

    def _built(self, cells: set[Cell]) -> np.ndarray:
        free = self.free.copy()
        h, w = free.shape
        for x, y in cells:
            if 0 <= y - self.y0 < h and 0 <= x - self.x0 < w:
                free[y - self.y0, x - self.x0] = False
        return free

    def pockets(self, built: set[Cell], main: set[Cell], inside: Cell) -> tuple[set[Cell], set[Cell]]:
        """Cells of the main that some unit fits in but can't leave, and the cells every unit can leave."""
        free = self._built(built)
        trapped: set[Cell] = set()
        open_ground: set[Cell] = set()
        for size in (1, 2):
            labels, _ = pieces(free, size)
            by_piece: dict[int, set[Cell]] = {}
            for x, y in main:
                piece = int(labels[y - self.y0, x - self.x0])
                if piece:
                    by_piece.setdefault(piece, set()).update((x + i, y + j) for i in range(size) for j in range(size))
            # The open ground is the piece the nexus' exit is on.
            home = min(by_piece, key=lambda p: min(_dist(c, inside) for c in by_piece[p]), default=0)
            open_ground = by_piece.pop(home, set())
            trapped = trapped.union(*by_piece.values()) - open_ground
        return trapped, open_ground

    def without_pockets(self, blocks: list[Block], wanted: int, after: list[Block] | None = None,
                        big_units: bool = True) -> list[Block]:
        """Take blocks in order, dropping any (or one building of it) that would make a pocket.

        after: blocks that already stand. New ones then also keep a lane between each other.
        big_units: also refuse pockets that only 2-wide units can't leave, and nooks of a few cells.
        """
        near: set[Cell] = set()
        nook = 0 if big_units else NOOK
        free = self._built({c for b in after or [] for c in b.cells()})
        count = self._pieces(free, nook)
        chosen: list[Block] = []
        n = 0
        for b in blocks:
            if n >= wanted:
                break
            if near and near & b.cells():
                continue
            for block in _shrunk(b):
                trial = free.copy()
                for x, y in block.cells():
                    trial[y - self.y0, x - self.x0] = False
                now = self._pieces(trial, nook)
                if now[0] <= count[0] and (now[1] <= count[1] or not big_units):
                    free, count = trial, now
                    chosen.append(block)
                    n += len(block.buildings)
                    if after:
                        near |= _grown(block.cells())
                    break
        return chosen


def _shrunk(b: Block):
    """The block, then the block with one building left out (a cliff right behind it can make a pocket)."""
    yield b
    if len(b.buildings) > 2:
        for i in range(len(b.buildings)):
            yield Block(b.pylons, b.buildings[:i] + b.buildings[i + 1:])


def _disc(p: Pos, radius: float) -> set[Cell]:
    r = math.ceil(radius)
    return {(x, y) for x in range(int(p[0]) - r, int(p[0]) + r + 1) for y in range(int(p[1]) - r, int(p[1]) + r + 1)
            if (x + 0.5 - p[0]) ** 2 + (y + 0.5 - p[1]) ** 2 < radius ** 2}


def _towards(a: Pos, b: Pos, d: float) -> Pos:
    n = _dist(a, b)
    return a if n < 1e-6 else (a[0] + (b[0] - a[0]) * d / n, a[1] + (b[1] - a[1]) * d / n)


def _dist(a: Pos, b: Pos) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])
