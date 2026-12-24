"""Natural wall, computed from the map's terrain. No per-map data: it has to work on maps we've never seen.

One gateway and its pylon stand where they narrow the way into the natural the most, so attackers funnel
through a gap of about 4-5 cells and fewer of our units have to stay home, while the army still gets out.

How we find it:

1. The choke is a minimum cut on the pathing grid between the natural and the enemy (find_choke): the
   fewest cells whose removal separates the two, over all entrances at once. Our main's side doesn't count.
2. Every gateway spot near that line is tried, and the ways in are measured again with it standing there
   (bot/openings.py). The narrowest total wins, as long as no fewer than TARGET_GAP cells stay open.
3. The pylon that powers it goes where it narrows the gap further, or else as far back as possible.

Pure numpy + scipy + Python (no game connection), so tests/test_wall.py can run it on stored map grids.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import numpy as np

Cell = tuple[int, int]  # (x, y)

PYLON_POWER = 6.5
NEXUS_CLEAR = 6.0    # buildings keep this far from the nexus centre (5x5 footprint + a lane)
SOURCE_RADIUS = 8    # the cut must lie beyond the nexus and mineral line area (ground steps from the natural)


@dataclass
class WallPlan:
    line: list[Cell]                      # the choke cells (one isoline)
    k: int                                # ground distance of the line from the natural
    buildings: list[tuple[float, float]]  # 3x3 centres, best first
    pylon: tuple[float, float] | None     # 2x2 centre
    battery: tuple[float, float] | None   # always None now: no static defence
    gap: list[Cell] = field(default_factory=list)  # line cells left open

    @property
    def width(self) -> int:
        return len(self.line)


def bfs(walk: np.ndarray, starts: list[Cell]) -> np.ndarray:
    """Ground distance in cells (8-connected, diagonals cost 1) from any start. -1 where unreachable.

    walk is indexed [y, x]. Starts on unwalkable cells snap to the nearest walkable one. No corner cutting through
    cliffs. 4 ms per map: all cells of the same distance take their next step together.
    """
    h, w = walk.shape
    row = w + 2     # one blocked cell around the map, so that no step leaves it
    ground = np.zeros((h + 2, row), dtype=bool)
    ground[1:-1, 1:-1] = walk
    ground = ground.ravel()
    dist = np.full(ground.size, -1, dtype=np.int32)
    steps = np.array([1, -1, row, -row, 1 + row, 1 - row, row - 1, -row - 1])
    beside, below = np.array([0, 0, 0, 0, 1, 1, -1, -1]), np.array([0, 0, 0, 0, row, -row, row, -row])
    cells = [c for c in (nearest_walkable(walk, s) for s in starts) if c is not None]
    front = np.unique(np.array([(y + 1) * row + x + 1 for x, y in cells], dtype=np.int64))
    d = 0
    while front.size:
        dist[front] = d
        d += 1
        here = front[:, None]
        there = here + steps
        there = there[ground[there] & (dist[there] < 0) & ground[here + beside] & ground[here + below]]
        front = np.unique(there)
    return dist.reshape(h + 2, row)[1:-1, 1:-1].copy()


def nearest_walkable(walk: np.ndarray, c: Cell, radius: int = 6) -> Cell | None:
    x0, y0 = c
    h, w = walk.shape
    if 0 <= x0 < w and 0 <= y0 < h and walk[y0, x0]:
        return x0, y0
    best, best_d = None, 1e9
    for y in range(max(0, y0 - radius), min(h, y0 + radius + 1)):
        for x in range(max(0, x0 - radius), min(w, x0 + radius + 1)):
            if walk[y, x]:
                d = (x - x0) ** 2 + (y - y0) ** 2
                if d < best_d:
                    best, best_d = (x, y), d
    return best


def _components(cells: list[Cell]) -> list[list[Cell]]:
    """8-connected groups of cells."""
    left = set(cells)
    out = []
    while left:
        start = left.pop()
        comp = [start]
        q = deque([start])
        while q:
            x, y = q.popleft()
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    n = (x + dx, y + dy)
                    if n in left:
                        left.remove(n)
                        comp.append(n)
                        q.append(n)
        out.append(comp)
    return out


def find_choke(walk: np.ndarray, natural: Cell, main: Cell, enemy: Cell,
               radius: int = 26) -> tuple[int, list[Cell], set[Cell]] | None:
    """The narrowest opening of the natural towards the enemy, as a minimum vertex cut.

    Every walkable cell near the natural is a node with a capacity; the source is the area around the
    nexus, the sink is everything `radius` steps out on the enemy's side. The cheapest set of cells
    whose removal disconnects the two is the choke, over all entrances at once, so a narrow side
    passage can't fool it the way a single isoline could. Cells towards our own main (its ramp) are
    left out: that side is ours. Capacity grows slowly with distance, so between equally narrow
    cuts the one nearer the nexus wins.

    Returns (median ground distance of the cut, the cut's largest piece, cells on the natural side).
    """
    dn = bfs(walk, [natural])
    de = bfs(walk, [enemy])
    dm = bfs(walk, [main])
    n = nearest_walkable(walk, natural)
    if n is None or de[n[1], n[0]] < 0:
        return None
    de_nat = int(de[n[1], n[0]])
    nodes: dict[Cell, int] = {}
    ys, xs = np.nonzero((dn >= 0) & (dn <= radius))
    for x, y in zip(xs, ys):
        x, y = int(x), int(y)
        d = int(dn[y, x])
        if d > 3 and 0 <= dm[y, x] < d:
            continue  # towards our main
        nodes[(x, y)] = len(nodes)
    if not nodes:
        return None
    src = {c for c in nodes if dn[c[1], c[0]] <= SOURCE_RADIUS}
    sink = {c for c in nodes if dn[c[1], c[0]] >= radius - 1 and 0 <= de[c[1], c[0]] < de_nat}
    if not sink:
        return None
    cap_of = {c: 20 + int(dn[c[1], c[0]]) for c in nodes}
    INF = 10 ** 9
    # Node-split graph: in = 2i, out = 2i + 1. Edges stored as dicts of residual capacity.
    res: list[dict[int, int]] = [dict() for _ in range(2 * len(nodes) + 2)]
    S, T = 2 * len(nodes), 2 * len(nodes) + 1

    def add(u: int, v: int, c: int) -> None:
        res[u][v] = res[u].get(v, 0) + c
        res[v].setdefault(u, 0)

    steps = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]
    for c, i in nodes.items():
        add(2 * i, 2 * i + 1, INF if c in src or c in sink else cap_of[c])
        x, y = c
        for dx, dy in steps:
            nb = (x + dx, y + dy)
            j = nodes.get(nb)
            if j is None:
                continue
            if dx and dy and not ((x + dx, y) in nodes and (x, y + dy) in nodes):
                continue
            add(2 * i + 1, 2 * j, INF)
        if c in src:
            add(S, 2 * i, INF)
        if c in sink:
            add(2 * i + 1, T, INF)
    # Edmonds-Karp (the cut is a few dozen cells, so only a handful of augmenting paths).
    for _ in range(200):
        parent = {S: -1}
        q = deque([S])
        while q and T not in parent:
            u = q.popleft()
            for v, c in res[u].items():
                if c > 0 and v not in parent:
                    parent[v] = u
                    q.append(v)
        if T not in parent:
            break
        f, v = INF, T
        while v != S:
            u = parent[v]
            f = min(f, res[u][v])
            v = u
        if f >= INF:
            return None  # no finite cut (shouldn't happen)
        v = T
        while v != S:
            u = parent[v]
            res[u][v] -= f
            res[v][u] += f
            v = u
    seen = {S}
    q = deque([S])
    while q:
        u = q.popleft()
        for v, c in res[u].items():
            if c > 0 and v not in seen:
                seen.add(v)
                q.append(v)
    cut = [c for c, i in nodes.items() if 2 * i in seen and 2 * i + 1 not in seen]
    if not cut:
        return None
    inside = {c for c, i in nodes.items() if 2 * i + 1 in seen}
    comp = max(_components(cut), key=len)
    ks = sorted(int(dn[y, x]) for x, y in comp)
    return ks[len(ks) // 2], comp, inside


def _footprint(center: tuple[float, float], size: int) -> list[Cell]:
    """Cells under a building. 3x3 centres sit on .5, 2x2 centres on whole numbers."""
    cx, cy = center
    x0 = int(round(cx - size / 2))
    y0 = int(round(cy - size / 2))
    return [(x, y) for x in range(x0, x0 + size) for y in range(y0, y0 + size)]


def _fits(place: np.ndarray, cells: list[Cell], taken: set[Cell]) -> bool:
    h, w = place.shape
    return all(0 <= x < w and 0 <= y < h and place[y, x] and (x, y) not in taken for x, y in cells)


class Passage:
    """Checks that units two cells wide can still walk from the natural out through the choke."""

    def __init__(self, walk: np.ndarray, natural: tuple[float, float], line: list[Cell], inside: set[Cell],
                 always_blocked: set[Cell]) -> None:
        nx, ny = int(natural[0]), int(natural[1])
        r = 32
        h, w = walk.shape
        self.x0, self.y0 = max(0, nx - r), max(0, ny - r)
        self.x1, self.y1 = min(w, nx + r), min(h, ny + r)
        self.base = walk[self.y0:self.y1, self.x0:self.x1].copy()
        for x, y in always_blocked:
            self._block(self.base, x, y)
        # The natural nexus (5x5) will stand there.
        for x, y in _footprint(natural, 5):
            self._block(self.base, x, y)
        line_set = set(line)
        self.src = [c for c in inside if c not in line_set and _dist(c, natural) < 9]
        self.dst = set()
        for x, y in line:
            for dx in (-2, -1, 0, 1, 2):
                for dy in (-2, -1, 0, 1, 2):
                    c = (x + dx, y + dy)
                    if c not in inside and c not in line_set:
                        self.dst.add(c)

    def _block(self, g: np.ndarray, x: int, y: int) -> None:
        if self.x0 <= x < self.x1 and self.y0 <= y < self.y1:
            g[y - self.y0, x - self.x0] = False

    def opens(self, extra: set[Cell]) -> bool:
        g = self.base.copy()
        for x, y in extra:
            self._block(g, x, y)
        fat = g[:-1, :-1] & g[1:, :-1] & g[:-1, 1:] & g[1:, 1:]
        h, w = fat.shape
        seen = np.zeros_like(fat)
        q = deque()
        for x, y in self.src:
            lx, ly = x - self.x0, y - self.y0
            if 0 <= lx < w and 0 <= ly < h and fat[ly, lx] and not seen[ly, lx]:
                seen[ly, lx] = True
                q.append((lx, ly))
        while q:
            lx, ly = q.popleft()
            if (lx + self.x0, ly + self.y0) in self.dst:
                return True
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                ax, ay = lx + dx, ly + dy
                if 0 <= ax < w and 0 <= ay < h and fat[ay, ax] and not seen[ay, ax]:
                    seen[ay, ax] = True
                    q.append((ax, ay))
        return False


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


def _behind_spot(place, inside, taken, chosen, natural, k, ok, prefer=None, passage=None, wall=frozenset()):
    """A free 2x2 spot on the natural side of the wall that satisfies ok(); closest to the wall by default.

    With a Passage, the spot must also leave a 2-wide way out past the wall."""
    h, w = place.shape
    mid = (sum(b[0] for b in chosen) / len(chosen), sum(b[1] for b in chosen) / len(chosen))
    cands = []
    for y in range(max(1, int(mid[1]) - 9), min(h - 1, int(mid[1]) + 10)):
        for x in range(max(1, int(mid[0]) - 9), min(w - 1, int(mid[0]) + 10)):
            p = (float(x), float(y))
            foot = _footprint(p, 2)
            if not all(c in inside for c in foot):
                continue  # behind the line only
            if not _fits(place, foot, taken) or not ok(p):
                continue
            score = prefer(p) if prefer else _dist(p, mid)
            cands.append((score, p))
    cands.sort()
    for _, p in cands[:30]:
        if passage is None or passage.opens(set(wall) | set(_footprint(p, 2))):
            return p
    return None


# --------------------------------------------------------------- one gateway --
TARGET_GAP = 3.5      # never narrower: archons, immortals and colossi have to get out in a stream
OPEN_ENOUGH = 5.0     # a natural that is already this narrow needs no building in it


def _nexus_lane(natural: tuple[float, float], place: np.ndarray) -> set[Cell]:
    """Cells kept free around the nexus: its footprint, a lane, and the mineral line side."""
    h, w = place.shape
    nx, ny = natural
    return {(x, y) for y in range(max(0, int(ny) - 8), min(h, int(ny) + 9))
            for x in range(max(0, int(nx) - 8), min(w, int(nx) + 9))
            if _dist((x + 0.5, y + 0.5), natural) < NEXUS_CLEAR}


def _pylon_only(place, natural, k, line, inside, taken) -> WallPlan:
    """No building to place: just a pylon behind the middle of the choke, to warp units in there."""
    middle = (sum(x for x, _ in line) / len(line), sum(y for _, y in line) / len(line))
    cell = min(line, key=lambda c: _dist(c, middle))
    anchor = (cell[0] + 0.5, cell[1] + 0.5)
    pylon = _behind_spot(place, inside, taken, [anchor], natural, k, lambda p: _dist(p, anchor) <= 5.0,
                         prefer=lambda p: abs(_dist(p, anchor) - 3.5))
    return WallPlan(line=line, k=k, buildings=[], pylon=pylon, battery=None, gap=line)


def plan_gateway(walk: np.ndarray, place: np.ndarray, natural: tuple[float, float], main: tuple[float, float],
                 enemy: tuple[float, float], blocked: set[Cell] | None = None) -> WallPlan | None:
    """One gateway plus its pylon, placed where they narrow the way into the natural the most.

    Every candidate spot is judged by what it does to the ways in (bot/openings.py measures them again with
    the building standing there), not by how much of the choke line it covers: a gateway in the middle of a
    choke covers just as much but leaves two gaps to watch. The widest gap never drops below TARGET_GAP, so
    the army can still leave. No battery: static defence is not part of the plan.
    """
    from bot.openings import OPENING_COST, GroundMap

    nat_cell = (int(natural[0]), int(natural[1]))
    choke = find_choke(walk, nat_cell, (int(main[0]), int(main[1])), (int(enemy[0]), int(enemy[1])))
    if choke is None:
        return None
    k, line, inside = choke
    always = set(blocked or ())
    taken = always | _nexus_lane(natural, place)
    h, w = place.shape
    line_set = set(line)
    ours = inside | line_set

    def score(cells: set[Cell]) -> float | None:
        """Total width of the ways in plus a price per way in, or None if the army could not get out well."""
        grid = walk.copy()
        for x, y in cells:
            grid[y, x] = False
        ways = GroundMap(grid).openings([main, natural], enemy)
        if not ways or ways[0].width < TARGET_GAP:
            return None
        return sum(o.width for o in ways) + OPENING_COST * len(ways)

    def near_line(p: tuple[float, float], reach: float) -> bool:
        return any(_dist(p, (x + 0.5, y + 0.5)) <= reach for x, y in line)

    fallback = _pylon_only(place, natural, k, line, inside, taken)
    before = score(set())
    if before is None or before - OPENING_COST <= OPEN_ENOUGH:
        return fallback
    passage = Passage(walk, natural, line, inside, always)
    gateways = []
    lx, ly = [c[0] for c in line], [c[1] for c in line]
    for cy in range(max(1, min(ly) - 3), min(h - 1, max(ly) + 4)):
        for cx in range(max(1, min(lx) - 3), min(w - 1, max(lx) + 4)):
            center = (cx + 0.5, cy + 0.5)
            cells = _footprint(center, 3)
            if not near_line(center, 2.6) or not all(c in ours for c in cells) or not _fits(place, cells, taken):
                continue
            value = score(set(cells))
            if value is not None and value < before - 0.5 and passage.opens(set(cells)):
                gateways.append((value, center))
    gateways.sort()
    best = None
    for value, gateway in gateways[:4]:
        wall = set(_footprint(gateway, 3))
        for y in range(int(gateway[1]) - 6, int(gateway[1]) + 7):
            for x in range(int(gateway[0]) - 6, int(gateway[0]) + 7):
                pylon = (float(x), float(y))
                cells = _footprint(pylon, 2)
                if _dist(pylon, gateway) > PYLON_POWER - 0.5 or not all(c in inside for c in cells):
                    continue
                if not _fits(place, cells, taken | wall):
                    continue
                # Far from the line a pylon can't change the ways in: only measure those next to it.
                total = score(wall | set(cells)) if near_line(pylon, 2.6) else value
                if total is None:
                    continue
                # Equally good: the pylon that stands further back, where attackers reach it last.
                cost = total - 0.05 * min(_dist(pylon, (a + 0.5, b + 0.5)) for a, b in line)
                if (best is None or cost < best[0]) and passage.opens(wall | set(cells)):
                    best = (cost, gateway, pylon)
    if best is None:
        return fallback
    _, gateway, pylon = best
    cx, cy = int(gateway[0]), int(gateway[1])
    covered = {(x, y) for x in range(cx - 2, cx + 3) for y in range(cy - 2, cy + 3)}
    return WallPlan(line=line, k=k, buildings=[gateway], pylon=pylon, battery=None,
                    gap=[c for c in line if c not in covered])
