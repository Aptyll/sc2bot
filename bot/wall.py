"""Natural wall, computed from the map's terrain. No per-map data: it has to work on maps we've never seen.

What herO does at his natural: gateways and a forge stand across the opening of the natural, leaving
a gap, with a shield battery right behind them that also reaches the nexus. Attackers have to funnel
through the gap, the buildings soak the first hits, and units fight next to the battery.

How we find it:

1. Ground distances (BFS over the pathing grid) from our natural, from our main and from the enemy.
2. The choke is the narrowest "isoline" around the natural on the enemy's side: for each ground distance
   k from the natural, the cells at exactly k that are (a) closer to the enemy than the natural is and
   (b) not on our main's side. Every enemy ground path into the natural crosses each isoline, so the
   narrowest one is the opening to wall. A small bonus for being close keeps the wall under the
   battery's reach.
3. Buildings (3x3) are placed greedily on the natural side of that line, each covering as many line
   cells as possible, touching cliffs or each other, never closing the last gap.
4. A pylon behind the buildings powers them all; the battery sits between the wall and the nexus.

Pure numpy + Python (no game connection), so tests/test_wall.py can run it on synthetic maps.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import numpy as np

Cell = tuple[int, int]  # (x, y)

PYLON_POWER = 6.5
BATTERY_RANGE = 6.0
MIN_GAP = 3          # open cells left in the line (a 2-cell gap still lets the army through)
NEXUS_CLEAR = 6.0    # buildings keep this far from the nexus centre (5x5 footprint + a lane)
SOURCE_RADIUS = 8    # the cut must lie beyond the nexus and mineral line area (ground steps from the natural)


@dataclass
class WallPlan:
    line: list[Cell]                      # the choke cells (one isoline)
    k: int                                # ground distance of the line from the natural
    buildings: list[tuple[float, float]]  # 3x3 centres, best first
    pylon: tuple[float, float] | None     # 2x2 centre
    battery: tuple[float, float] | None   # 2x2 centre
    gap: list[Cell] = field(default_factory=list)  # line cells left open

    @property
    def width(self) -> int:
        return len(self.line)


def bfs(walk: np.ndarray, starts: list[Cell]) -> np.ndarray:
    """Ground distance in cells (8-connected, diagonals cost 1) from any start. -1 where unreachable.

    walk is indexed [y, x]. Starts on unwalkable cells snap to the nearest walkable one.
    """
    h, w = walk.shape
    dist = np.full((h, w), -1, dtype=np.int32)
    q: deque[Cell] = deque()
    for s in starts:
        s = nearest_walkable(walk, s)
        if s is None:
            continue
        x, y = s
        if dist[y, x] < 0:
            dist[y, x] = 0
            q.append((x, y))
    steps = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]
    while q:
        x, y = q.popleft()
        d = dist[y, x] + 1
        for dx, dy in steps:
            nx, ny = x + dx, y + dy
            if 0 <= nx < w and 0 <= ny < h and walk[ny, nx] and dist[ny, nx] < 0:
                if dx and dy and not (walk[y, nx] and walk[ny, x]):
                    continue  # no corner cutting through cliffs
                dist[ny, nx] = d
                q.append((nx, ny))
    return dist


def nearest_walkable(walk: np.ndarray, c: Cell, radius: int = 6) -> Cell | None:
    x0, y0 = c
    h, w = walk.shape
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
    cuts the one nearer the nexus (under the battery) wins.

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


def plan_wall(walk: np.ndarray, place: np.ndarray, natural: tuple[float, float], main: tuple[float, float],
              enemy: tuple[float, float], buildings: int = 3, blocked: set[Cell] | None = None) -> WallPlan | None:
    """Best plan: a gap of MIN_GAP cells if the choke allows it, else a 2-cell gap, else just a pylon and
    battery behind the choke (a very narrow choke needs no wall to be a choke)."""
    for gap in (MIN_GAP, 2):
        plan = _plan_wall(walk, place, natural, main, enemy, buildings, blocked, gap)
        if plan is not None and plan.buildings and plan.pylon is not None:
            return plan
    return _plan_wall(walk, place, natural, main, enemy, 0, blocked, MIN_GAP)


def _plan_wall(walk, place, natural, main, enemy, buildings, blocked, min_gap) -> WallPlan | None:
    """Wall plan for the natural, or None if the map has no usable choke near it.

    walk/place: pathing and placement grids indexed [y, x]. blocked: cells to keep free (minerals,
    geysers, the nexus footprint...); the nexus area is kept free anyway.
    """
    nat_cell = (int(natural[0]), int(natural[1]))
    choke = find_choke(walk, nat_cell, (int(main[0]), int(main[1])), (int(enemy[0]), int(enemy[1])))
    if choke is None:
        return None
    k, line, inside = choke
    dn = bfs(walk, [nat_cell])
    line_dn = [int(dn[y, x]) for x, y in line]
    k_lo, k_hi = min(line_dn), max(line_dn)
    line_set = set(line)
    taken: set[Cell] = set(blocked or ())
    nx, ny = natural
    # Keep the nexus, a lane around it and the mineral line side free.
    h, w = place.shape
    for y in range(max(0, int(ny) - 8), min(h, int(ny) + 9)):
        for x in range(max(0, int(nx) - 8), min(w, int(nx) + 9)):
            if (x + 0.5 - nx) ** 2 + (y + 0.5 - ny) ** 2 < NEXUS_CLEAR ** 2:
                taken.add((x, y))

    covered: set[Cell] = set()
    chosen: list[tuple[float, float]] = []
    wall_cells: set[Cell] = set()
    lx = [c[0] for c in line]
    ly = [c[1] for c in line]
    bx0, bx1, by0, by1 = min(lx) - 5, max(lx) + 5, min(ly) - 5, max(ly) + 5
    passage = Passage(walk, natural, line, inside, set(blocked or ()))
    for _ in range(buildings):
        candidates: list[tuple[float, tuple[float, float]]] = []
        for cy in range(max(1, by0), min(h - 1, by1 + 1)):
            for cx in range(max(1, bx0), min(w - 1, bx1 + 1)):
                center = (cx + 0.5, cy + 0.5)
                foot = _footprint(center, 3)
                # On the natural side of (or on) the line, so the wall faces out.
                d = dn[cy, cx]
                if d < 0 or d > k_hi or d < k_lo - 4:
                    continue
                if not all(c in inside or c in line_set for c in foot):
                    continue  # on the natural side of (or on) the line, so the wall faces out
                if not _fits(place, foot, taken):
                    continue
                # Line cells this building closes: under it or right next to it.
                near = {(x, y) for x in range(cx - 2, cx + 3) for y in range(cy - 2, cy + 3)} & line_set
                new = near - covered
                if not new:
                    continue
                # Never close the opening completely.
                open_after = [c for c in line if c not in covered and c not in new]
                comps = _components(open_after) if open_after else []
                if not comps or max(len(c) for c in comps) < min_gap:
                    continue
                # A wall, not scattered blocks: the first building hugs a cliff, each next one touches the
                # previous ones. The gap then ends up at the far end, away from the pylon behind the wall.
                ring = [(x, y) for x in range(cx - 2, cx + 3) for y in range(cy - 2, cy + 3)
                        if abs(x - cx) == 2 or abs(y - cy) == 2]
                cliff = sum(1 for x, y in ring if not (0 <= x < w and 0 <= y < h) or not walk[y, x])
                touch = sum(1 for c in ring if c in wall_cells)
                if chosen and not touch:
                    continue
                score = len(new) + 0.4 * (cliff + touch) - (3.0 if not chosen and cliff < 2 else 0.0)
                candidates.append((score, center))
        candidates.sort(key=lambda sc: -sc[0])
        # Best one that still leaves a 2-wide way out (cliffs, minerals and the nexus count too).
        best = next((c for _, c in candidates[:25] if passage.opens(wall_cells | set(_footprint(c, 3)))), None)
        if best is None:
            break
        chosen.append(best)
        foot = _footprint(best, 3)
        taken.update(foot)
        wall_cells.update(foot)
        cx, cy = int(best[0]), int(best[1])
        covered |= {(x, y) for x in range(cx - 2, cx + 3) for y in range(cy - 2, cy + 3)} & line_set
    gap = [c for c in line if c not in covered]
    if not chosen:
        if buildings:
            return WallPlan(line=line, k=k, buildings=[], pylon=None, battery=None, gap=gap)
        # No wall: pylon and battery just behind the middle of the choke.
        mid_cell = min(line, key=lambda c: _dist(c, (sum(x for x, _ in line) / len(line), sum(y for _, y in line) / len(line))))
        anchor = [(mid_cell[0] + 0.5, mid_cell[1] + 0.5)]
        pylon = _behind_spot(place, inside, taken, anchor, natural, k, lambda p: _dist(p, anchor[0]) <= 5.0,
                             prefer=lambda p: abs(_dist(p, anchor[0]) - 3.5))
        battery = None
        if pylon is not None:
            taken.update(_footprint(pylon, 2))
            battery = _behind_spot(place, inside, taken, anchor, natural, k,
                                   lambda p: _dist(p, pylon) <= PYLON_POWER - 0.5 and _dist(p, anchor[0]) <= BATTERY_RANGE,
                                   prefer=lambda p: _dist(p, natural))
        return WallPlan(line=line, k=k, buildings=[], pylon=pylon, battery=battery, gap=line)


    gap_clearance = 3.0

    def clear_of_gap(p: tuple[float, float]) -> bool:
        # Nothing behind the wall may narrow the gap: the army has to get out through it.
        return all(_dist(p, (gx + 0.5, gy + 0.5)) > gap_clearance for gx, gy in gap)

    pylon = None
    while chosen:
        pylon = _behind_spot(place, inside, taken, chosen, natural, k,
                             lambda p: clear_of_gap(p) and all(_dist(p, b) <= PYLON_POWER - 0.5 for b in chosen),
                             passage=passage, wall=_cells_of(chosen))
        if pylon is not None:
            break
        if len(chosen) == 1:
            if gap_clearance > 2.0:
                gap_clearance = 2.0  # tight spot: a pylon may stand a little closer to the gap
                continue
            break
        # One pylon can't power the whole line: drop the building placed last (it covered the least).
        last = chosen.pop()
        for c in _footprint(last, 3):
            taken.discard(c)
            wall_cells.discard(c)
        gap = None  # recomputed below
        covered = set()
        for b in chosen:
            bx, by = int(b[0]), int(b[1])
            covered |= {(x, y) for x in range(bx - 2, bx + 3) for y in range(by - 2, by + 3)} & line_set
        gap = [c for c in line if c not in covered]
    battery = None
    if pylon is not None:
        taken.update(_footprint(pylon, 2))
        wall_mid = (sum(b[0] for b in chosen) / len(chosen), sum(b[1] for b in chosen) / len(chosen))
        for reach in (BATTERY_RANGE + 0.5, BATTERY_RANGE + 2.5):  # a little further back if nothing fits
            battery = _behind_spot(
                place, inside, taken, chosen, natural, k,
                lambda p: clear_of_gap(p) and _dist(p, pylon) <= PYLON_POWER - 0.5 and _dist(p, wall_mid) <= reach,
                prefer=lambda p: _dist(p, natural),  # closest to the nexus that still covers the wall
                passage=passage, wall=_cells_of(chosen) | set(_footprint(pylon, 2)),
            )
            if battery is not None:
                break
    return WallPlan(line=line, k=k, buildings=chosen, pylon=pylon, battery=battery, gap=gap)


def _cells_of(buildings: list[tuple[float, float]]) -> set[Cell]:
    return {c for b in buildings for c in _footprint(b, 3)}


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
