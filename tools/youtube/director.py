"""Decides where the camera looks at every moment of a match, from what scan.py found.

Every look (0.7 s) gives points on the map something is happening at, each with a weight: damage and deaths
count most, then armies close to each other, then marching armies, new buildings and scouts. A path through
those points is chosen for the whole match at once, so a fight that is about to start already counts and the
camera does not jump away for something small. Moving within a fight is cheap, cutting to another place is not.
"""

from __future__ import annotations

import math
from collections import defaultdict

import numpy as np

CELL = 4           # map cells per square of the heat map
CUT_COST = 28.0     # how much better another place must be, summed over time, before the camera cuts to it
GLIDE_COST = 0.5   # for each look, times the distance squared
NEAR = 9          # closer than this between two looks the camera glides instead of cutting
NEAREST, FARTHEST = 26.0, 36.0  # camera distance: a small skirmish, a big battle
EDGE_X, EDGE_LOW, EDGE_HIGH = 15, 10, 8  # the camera can't look closer to the map's edge


def _blur(grid: np.ndarray, times: int = 2) -> np.ndarray:
    for _ in range(times):
        p = np.pad(grid, 1)
        grid = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:] + 2 * p[1:-1, 1:-1]) / 6
    return grid


def _events(scan: dict, us: int) -> list[list[tuple[float, float, float]]]:
    """For every look: (x, y, weight) of everything worth seeing."""
    kinds = scan["kinds"]
    looks = scan["looks"]
    dead = defaultdict(list)
    step = looks[1][0] - looks[0][0]
    for loop, owner, kind, x, y in scan["deaths"]:
        dead[min(len(looks) - 1, loop // step)].append((x, y, 40 + kinds[str(kind)]["cost"]))
    out, before, seen = [], {}, set()
    for i, (loop, units) in enumerate(looks):
        points = list(dead[i])
        army = {1: [], 2: []}
        homes = [(u[3], u[4]) for u in units if u[1] == us and kinds[str(u[2])]["name"] == "Nexus"]
        for tag, owner, kind, x, y, health, built in units:
            k = kinds[str(kind)]
            old = before.get(tag)
            if old and health < old[2] - 1 and built >= 1:
                points.append((x, y, min(150, old[2] - health) * (0.5 if k["building"] else 1.5)))
            if k["building"]:
                if tag not in seen and i:  # placed just now
                    points.append((x, y, (60 if owner == us else 25) + k["cost"] * 0.15))
            elif not k["worker"] and k["food"] > 0:
                moving = old and math.hypot(x - old[0], y - old[1]) > 1
                points.append((x, y, k["cost"] * (0.05 if moving else 0.02) * (1.3 if owner == us else 1)))
                army[owner].append((x, y, k["cost"]))
            elif k["worker"]:
                away = owner == us and homes and min(math.hypot(x - a, y - b) for a, b in homes) > 35
                points.append((x, y, 45 if away else 0.6 if owner == us else 0.25))  # away: a scout
            seen.add(tag)
        before = {u[0]: (u[3], u[4], u[5]) for u in units}
        if army[1] and army[2]:  # armies about to meet
            a, b = np.array(army[1]), np.array(army[2])
            gap = np.hypot(a[:, None, 0] - b[None, :, 0], a[:, None, 1] - b[None, :, 1])
            for own, dist in ((a, gap.min(1)), (b, gap.min(0))):
                for (x, y, cost), d in zip(own, dist):
                    if d < 13:
                        points.append((x, y, cost * 0.25 * (13 - d) / 13))
        out.append(points)
    return out


def direct(scan: dict, us: int) -> np.ndarray:
    """One row per game step: camera x, y, distance."""
    looks, events = scan["looks"], _events(scan, us)
    width, height = scan["size"]
    shape = (height // CELL + 1, width // CELL + 1)
    heat = np.zeros((len(looks), *shape))
    for grid, points in zip(heat, events):
        for x, y, w in points:
            grid[min(shape[0] - 1, int(y // CELL)), min(shape[1] - 1, int(x // CELL))] += w
    # An event already counts 2 s before it happens and still counts 2.8 s after.
    seconds = [1.0, 1.0, 0.8, 0.6, 0.4]
    wide = heat.copy()
    for back in range(1, len(seconds)):
        wide[back:] += heat[:-back] * seconds[back]
    for ahead in (1, 2, 3):
        wide[:-ahead] += heat[ahead:] * (1 - ahead * 0.2)
    wide = np.array([_blur(g) for g in wide])

    # The best few places of every look, then the best path through them.
    many = 14
    places = np.zeros((len(looks), many, 2))
    score = np.full((len(looks), many), -50.0)
    for i, grid in enumerate(wide):
        g = grid.copy()
        for j in range(many):
            r, c = np.unravel_index(g.argmax(), shape)
            if g[r, c] <= 0:
                break
            r0, r1, c0, c1 = max(0, r - 1), r + 2, max(0, c - 1), c + 2
            part = grid[r0:r1, c0:c1]
            rows, cols = np.mgrid[r0:r0 + part.shape[0], c0:c0 + part.shape[1]]
            places[i, j] = ((cols * part).sum() / part.sum() + .5) * CELL, ((rows * part).sum() / part.sum() + .5) * CELL
            score[i, j] = math.sqrt(part.sum())
            g[max(0, r - 2):r + 3, max(0, c - 2):c + 3] = 0
    total, came = score[0].copy(), np.zeros(score.shape, int)
    for i in range(1, len(looks)):
        gap = np.hypot(*(places[i][None, :, :] - places[i - 1][:, None, :]).transpose(2, 0, 1))
        cost = np.where(gap < NEAR, gap * gap * GLIDE_COST, CUT_COST)
        options = total[:, None] - cost
        came[i] = options.argmax(0)
        total = options.max(0) + score[i]
    path, j = np.zeros((len(looks), 2)), int(total.argmax())
    for i in range(len(looks) - 1, -1, -1):
        path[i] = places[i, j]
        j = came[i, j]

    # Shots: between two cuts, look at the middle of the action around the path and glide.
    jump = np.hypot(*(path[1:] - path[:-1]).T)
    cuts = [0, *[i + 1 for i in np.flatnonzero(jump >= NEAR)], len(looks)]
    steps = np.arange(scan["loops"] + 1)
    when = np.array([l[0] for l in looks], float)
    shots = np.zeros((len(steps), 3))
    for start, end in zip(cuts, cuts[1:]):
        aim = np.zeros((end - start, 3))
        for n, i in enumerate(range(start, end)):
            near = [(x, y, w) for k in range(max(start, i - 2), min(end, i + 4)) for x, y, w in events[k]
                    if math.hypot(x - path[i, 0], y - path[i, 1]) < 13]
            if near:
                p = np.array(near)
                mid = (p[:, :2] * p[:, 2:]).sum(0) / p[:, 2].sum()
                spread = math.sqrt((((p[:, :2] - mid) ** 2).sum(1) * p[:, 2]).sum() / p[:, 2].sum())
            else:
                mid, spread = path[i], 4
            aim[n] = *mid, min(FARTHEST, NEAREST + max(0, spread - 3) * 1.8)
        reach = 7  # looks on each side: about 5 s, so the camera drifts and never shakes
        bell = np.exp(-0.5 * (np.arange(-reach, reach + 1) / 2.6) ** 2)
        padded = np.pad(aim, ((reach, reach), (0, 0)), "edge")
        smooth = np.array([(padded[n:n + 2 * reach + 1] * bell[:, None]).sum(0) / bell.sum() for n in range(len(aim))])
        a = 0 if start == 0 else int(when[start])
        b = len(steps) if end == len(looks) else int(when[end])
        for axis in range(3):
            shots[a:b, axis] = np.interp(steps[a:b], when[start:end], smooth[:, axis])
    x0, y0, x1, y1 = scan["area"]
    shots[:, 0] = shots[:, 0].clip(x0 + EDGE_X, x1 - EDGE_X)
    shots[:, 1] += 1  # the bar at the top hides a strip of the picture
    shots[:, 1] = shots[:, 1].clip(y0 + EDGE_LOW, y1 - EDGE_HIGH)
    return shots


def cut_list(shots: np.ndarray) -> list[int]:
    return [0, *[int(i) + 1 for i in np.flatnonzero(np.hypot(*(shots[1:, :2] - shots[:-1, :2]).T) > 3)]]
