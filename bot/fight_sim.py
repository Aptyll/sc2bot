"""Play a fight out in numbers before taking it.

Army cost, which the bot decided on before, says almost nothing about who wins the big fights: see
research/fight-choices.md. What it misses is who can actually shoot. 50 stalkers below a ramp fire with ten,
two siege tanks above it hit five at once. So this moves both armies over the real terrain in half-second steps:
units walk to the closest enemy, block each other and the ramp, shoot what is in range, and splash hits neighbours.
No kiting, no blink, no spells except as a flat damage number.

`simulate` needs no game connection: `Fighter` rows and a walkability grid in, value lost on both sides out.
bot/judge.py builds the rows from what the bot sees.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.spatial.distance import cdist

STEP = 0.5                    # seconds per step
WOUNDED_SHARE = 0.3           # a unit that lost all but its last hit point counts as this much of its cost
GONE = 1e3


@dataclass
class Fighter:
    """One unit."""
    kind: str
    x: float
    y: float
    hp: float                 # shields included
    value: float              # minerals + gas
    speed: float              # cells per second, 0 for sieged and buildings
    radius: float = 0.5
    flying: bool = False
    range_ground: float = -1.0   # -1: can't shoot there
    range_air: float = -1.0
    cooldown: float = 1.0
    min_range: float = 0.0
    splash: float = 0.0       # radius around the target...
    splash_share: float = 0.0    # ...where others take this share
    dies_on_hit: bool = False    # banelings
    hidden: bool = False      # cloaked or burrowed and nobody detects it: it shoots, and can't be shot


@dataclass(frozen=True)
class Forecast:
    lost: float               # value we lose
    killed: float             # value they lose
    ours: float               # value we brought
    theirs: float
    seconds: float            # until one side is gone, or the time simulated
    strength: float = 1.0     # damage per second x hit points against theirs, square root: 2.0 fights like twice their army

    @property
    def score(self) -> float:
        """Above 0: a good trade. log2, so 1 means we kill about twice what we lose.

        The played-out fight and the plain strength both know something the other doesn't. The weights come from 111
        ladder fights restaged with everyone charging: together they explain 78% of the results, the simulation
        alone 55%, strength alone 72% (tools/restage_fights.py).
        """
        if self.strength <= 0:
            return -9.0
        played = math.log2((self.killed + 200.0) / (self.lost + 200.0))
        return 0.55 * played + 0.9 * math.log2(self.strength) + 0.3

    @property
    def share_left(self) -> float:
        return 1.0 - self.lost / self.ours if self.ours else 0.0


class _Side:
    def __init__(self, units: list[Fighter]) -> None:
        self.n = len(units)
        self.kinds = [u.kind for u in units]
        self.pos = np.array([(u.x, u.y) for u in units], float)
        self.hp = np.array([u.hp for u in units], float)
        self.start_hp = np.maximum(self.hp, 1.0)
        self.value = np.array([u.value for u in units], float)
        self.speed = np.array([u.speed for u in units], float)
        self.radius = np.array([u.radius for u in units], float)
        self.flying = np.array([u.flying for u in units], bool)
        self.range_ground = np.array([u.range_ground for u in units], float)
        self.range_air = np.array([u.range_air for u in units], float)
        self.cooldown = np.array([max(u.cooldown, 0.05) for u in units], float)
        self.min_range = np.array([u.min_range for u in units], float)
        self.splash = np.array([u.splash for u in units], float)
        self.splash_share = np.array([u.splash_share for u in units], float)
        self.dies_on_hit = np.array([u.dies_on_hit for u in units], bool)
        self.shown = np.array([not u.hidden for u in units], bool)
        self.elbow = (0.85 * np.add.outer(self.radius, self.radius)) ** 2      # two of them bump into each other
        self.wait = np.zeros(self.n)
        self.damage = np.zeros((self.n, 0))
        self.reach = np.zeros((self.n, 0))
        self.shooting = np.zeros(self.n, bool)
        self.gap = np.zeros((self.n, 0))

    def targets(self) -> np.ndarray:
        """Who can be shot."""
        return (self.hp > 0) & self.shown

    def lost(self) -> float:
        left = np.clip(self.hp, 0.0, None) / self.start_hp
        dead = self.hp <= 0
        return float((self.value * dead).sum() + WOUNDED_SHARE * (self.value * (1.0 - left) * ~dead).sum())


def simulate(ours: list[Fighter], theirs: list[Fighter], damage, walkable: np.ndarray | None = None,
             seconds: float = 25.0) -> Forecast:
    """damage(attacker, target) -> damage per attack; asked once per pair of kinds. walkable: grid[y, x].

    Over once everybody who can be shot is dead on one side: whoever is hidden stays, and we can go."""
    if not ours or not any(not u.hidden for u in theirs):
        return Forecast(0.0, 0.0, sum(u.value for u in ours), sum(u.value for u in theirs), 0.0)
    a, b = _Side(ours), _Side(theirs)
    _prepare(a, b, ours, theirs, damage)
    _prepare(b, a, theirs, ours, damage)
    strength = math.sqrt((_dps(a, b) * a.hp.sum() + 1.0) / (_dps(b, a) * b.hp.sum() + 1.0))
    steps = int(seconds / STEP)
    t = 0
    for t in range(1, steps + 1):
        d = cdist(a.pos, b.pos)
        hits_b, hits_a = _shoot(a, b, d), _shoot(b, a, d.T)
        a.hp -= hits_a
        b.hp -= hits_b
        if not a.targets().any() or not b.targets().any():
            break
        _move(a, b, walkable)
        _move(b, a, walkable)
    return Forecast(a.lost(), b.lost(), float(a.value.sum()), float(b.value.sum()), t * STEP, strength)


def _dps(x: _Side, y: _Side) -> float:
    """Damage per second of all of x, averaged over those of y that can be shot."""
    share = y.hp * y.shown
    return float((x.damage * np.where(x.reach >= 0, 1.0, 0.0) / x.cooldown[:, None] @ (share / share.sum())).sum())


def _prepare(x: _Side, y: _Side, xs: list[Fighter], ys: list[Fighter], damage) -> None:
    known: dict[tuple[str, str], float] = {}
    x.damage = np.zeros((x.n, y.n))
    for i, u in enumerate(xs):
        for j, v in enumerate(ys):
            if v.hidden:
                continue
            key = (u.kind, v.kind)
            if key not in known:
                known[key] = damage(u, v)
            x.damage[i, j] = known[key]
    x.reach = np.where(y.flying[None, :], x.range_air[:, None], x.range_ground[:, None])
    x.reach[x.damage <= 0] = -1.0


def _shoot(x: _Side, y: _Side, distance: np.ndarray) -> np.ndarray:
    """Everyone with a target in range fires at the closest one, wounded first. Returns the damage to each y."""
    alive, standing = x.hp > 0, y.targets()
    x.gap = distance - x.radius[:, None] - y.radius[None, :]
    in_range = ((x.reach >= 0) & standing[None, :] & alive[:, None]
                & (x.gap <= x.reach + 0.05) & (x.gap >= x.min_range[:, None]))
    x.shooting = in_range.any(1)
    x.wait = np.maximum(x.wait - STEP, -STEP)
    hits = np.zeros(y.n)
    fire = np.nonzero(x.shooting & (x.wait <= 0))[0]
    if not len(fire):
        return hits
    target = np.where(in_range[fire], x.gap[fire] - 2.0 * (y.hp < 0.5 * y.start_hp)[None, :], GONE).argmin(1)
    volleys = np.maximum(1.0, STEP / x.cooldown[fire])       # faster than one shot per step
    np.add.at(hits, target, x.damage[fire, target] * volleys)
    for i, k, v in zip(fire, target, volleys):
        if x.splash[i] > 0:
            near = (np.hypot(y.pos[:, 0] - y.pos[k, 0], y.pos[:, 1] - y.pos[k, 1]) < x.splash[i] + y.radius) & standing
            near[k] = False
            hits[near] += x.damage[i, near] * x.splash_share[i] * v
    x.wait[fire] += np.maximum(x.cooldown[fire], STEP)
    x.hp[fire[x.dies_on_hit[fire]]] = 0.0
    return hits


def _move(x: _Side, y: _Side, walkable: np.ndarray | None) -> None:
    """Whoever has nothing in range walks at the closest enemy, and slips sideways when someone is in the way.

    Everyone at once: a loop over the units took half a second for the biggest fights, and the game doesn't wait.
    """
    left = np.nonzero((x.hp > 0) & ~x.shooting & (x.speed > 0))[0]
    if not len(left):
        return
    gap = np.where(y.targets()[None, :], x.gap[left], GONE)
    way = y.pos[gap.argmin(1)] - x.pos[left]
    length = np.hypot(way[:, 0], way[:, 1]) + 1e-6
    way *= (np.minimum(x.speed[left] * STEP, np.maximum(length - 0.8, 0.0)) / length)[:, None]
    # Whoever is closest to the enemy goes first.
    rank = np.full(x.n, -1)
    rank[left[np.argsort(gap.min(1), kind="stable")]] = np.arange(len(left))
    solid = (x.hp > 0) & ~x.flying
    side = np.where(left % 2, 1.0, -1.0)
    for turn in (0.0, 0.9, -0.9):
        step = way
        if turn:
            c, s = math.cos(turn), math.sin(turn) * side
            step = np.empty_like(way)
            step[:, 0], step[:, 1] = way[:, 0] * c - way[:, 1] * s, way[:, 0] * s + way[:, 1] * c
        want = x.pos.copy()
        want[left] = there = x.pos[left] + step
        go = np.ones(len(left), bool)
        if walkable is not None:
            go = _all_open(walkable, there) & _all_open(walkable, there - step / 2)
        go &= ~_touching(x, want, left, want, solid & (rank < rank[left, None]))      # -1: stands or has moved already
        stay = np.zeros(x.n, bool)
        stay[left[~go]] = True
        if stay.any():      # they are still where they were
            go &= ~_touching(x, want, left, x.pos, stay & solid)
        go |= x.flying[left]
        x.pos[left[go]] = want[left[go]]
        rank[left[go]] = -1
        left, way, side = left[~go], way[~go], side[~go]
        if not len(left):
            return


def _touching(x: _Side, at: np.ndarray, who: np.ndarray, where: np.ndarray, others: np.ndarray) -> np.ndarray:
    """Would each of `who`, standing at `at`, bump into one of the `others` of its side, standing at `where`?"""
    near = (cdist(at[who], where, "sqeuclidean") < x.elbow[who]) & others
    near[np.arange(len(who)), who] = False
    return near.any(1)


def _all_open(grid: np.ndarray, p: np.ndarray) -> np.ndarray:
    h, w = grid.shape
    i, j = p[:, 1].astype(int), p[:, 0].astype(int)
    inside = (p[:, 0] >= 0) & (p[:, 1] >= 0) & (i < h) & (j < w)
    return inside & (grid.take(i * w + j, mode="clip") > 0)


def is_open(grid: np.ndarray, x: float, y: float) -> bool:
    h, w = grid.shape
    return 0 <= x < w and 0 <= y < h and bool(grid[int(y), int(x)])
