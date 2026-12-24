"""Room to fight: our own buildings stay out of the ground in front of a base, where the army waits and fights.

At other bases than the main pylons stood on the side away from the minerals, which is the open side, and every gateway that
did not fit in the main went next to them. In a practice game 44 of our units stood behind three gateways, a forge and three
pylons of ours when the push came, and squeezed out through a gap of two cells: only 1 to 8 of them could shoot in the first six
seconds (2,400 lost for 300). In 6 of 61 ladder games three or more big buildings stood in the way like that, and with
more gateways per game it gets more common.

Now both go beside the way out or behind it. Pure logic (no game connection), so it is unit tested; bot/macro.py uses it.
"""

from __future__ import annotations

import math

Pos = tuple[float, float]

LENGTH = 26.0           # cells of the walk from a nexus towards the enemy that belong to its front
PYLON_NEAR = 5.5        # a pylon stands at least this far from the nexus: probes and units walk between them...
PYLON_FAR = 6.7         # ...and not further, or units warp in there three times slower (6.96 is the game's limit)
MINING_LANE = 2.5       # and this far from the way between the nexus and its minerals and gas


def front_of(path: list[Pos]) -> list[Pos]:
    """The first part of the walk from a nexus to the enemy: here the army waits, fights and walks out."""
    out: list[Pos] = []
    walked = 0.0
    for i, p in enumerate(path):
        walked += math.dist(path[i - 1], p) if i else 0.0
        if walked > LENGTH:
            break
        out.append(p)
    return out


def _to_segment(p: Pos, a: Pos, b: Pos) -> float:
    """Distance from p to the straight line between a and b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = dx * dx + dy * dy
    t = 0.0 if length == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length))
    return math.dist(p, (a[0] + t * dx, a[1] + t * dy))


def pylon_places(nexus: Pos, resources: list[Pos], front: list[Pos], clear: float) -> list[Pos]:
    """Where a pylon can stand at a base: close to the nexus, off the mining lanes and `clear` away from the front.

    The ones furthest from the minerals come first: units that warp in there have the shortest way to the front.
    """
    x0, y0, r = int(nexus[0]), int(nexus[1]), int(PYLON_FAR) + 1
    places = [(x, y) for x in range(x0 - r, x0 + r + 1) for y in range(y0 - r, y0 + r + 1)
              if PYLON_NEAR <= math.dist((x, y), nexus) <= PYLON_FAR
              and all(_to_segment((x, y), nexus, m) >= MINING_LANE for m in resources)
              and all(math.dist((x, y), f) >= clear for f in front)]
    if resources:
        middle = (sum(m[0] for m in resources) / len(resources), sum(m[1] for m in resources) / len(resources))
        places.sort(key=lambda p: -math.dist(p, middle))
    return places
