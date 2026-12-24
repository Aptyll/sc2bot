"""Where lookouts stand while nobody knows where their army is: the places that together see most of the ways to our bases.

One lookout used to stand on the shortest road from their main to our army, about 50 cells out. On 14 maps with three bases that sees 38% of
the ways an army could take, and an army that comes from its own third base walks past it. Lost ladder game against Minomega (2026-12-24, 5:32):
7 stalkers, an immortal and 3 zealots stood in front of our third base before anybody had seen them, and a quarter of our army was
somewhere else on the map.

Every cell of the map is on some way from their main to one of our bases, and the longer the detour, the less likely it is. The cells at
the same walking distance from our bases are a line across all of these ways. Two lookouts who share it see 87% of them, three 96%.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np
from sc2.position import Point2

from bot import config
from bot.split import Ground, Pos

if TYPE_CHECKING:
    from bot.army import Army


def ways_in(ground: Ground, bases: list[Pos]) -> tuple[np.ndarray, np.ndarray]:
    """For every cell [y, x]: the walk to the closest of our bases, and how likely their army comes through on its way to one."""
    theirs = np.array(ground.from_enemy)
    near, likely = np.full(theirs.shape, np.inf), np.zeros(theirs.shape)
    for base in bases:
        ours = np.array(ground.map.distance(base))
        with np.errstate(invalid="ignore"):         # inf - inf where nobody can walk
            detour = ours + theirs - ground.to_enemy(base)
            likely = np.maximum(likely, np.where(detour <= config.WATCH_DETOUR, 1 / (1 + detour / config.WATCH_DETOUR_HALF), 0.0))
        near = np.minimum(near, ours)
    return near, likely


def watch_places(near: np.ndarray, likely: np.ndarray, count: int, height: np.ndarray | None = None) -> tuple[list[Pos], float]:
    """The places for `count` lookouts, best first, and the share of the ways they see. As far out as that costs (nearly) nothing."""
    best: tuple[list[Pos], float] = [], 0.0
    for distance in config.WATCH_DISTANCES:
        ys, xs = np.nonzero((np.abs(near - distance) <= 0.75) & (likely > 0))
        if not len(xs):
            continue
        weight = likely[ys, xs]
        sees = np.hypot(xs[:, None] - xs[None], ys[:, None] - ys[None]) <= config.WATCH_SIGHT
        if height is not None:      # nobody sees up a cliff
            level = height[ys, xs].astype(int)
            sees &= level[None] <= level[:, None] + config.WATCH_CLIFF
        chosen: list[int] = []
        seen = np.zeros(len(xs), dtype=bool)
        for _ in range(count):
            gain = (sees & ~seen) @ weight
            pick = int(gain.argmax())
            if gain[pick] < config.WATCH_LEAST * weight.sum():
                break
            chosen.append(pick)
            seen |= sees[pick]
        share = float(weight[seen].sum() / weight.sum())
        if share >= best[1] - config.WATCH_FURTHER:
            best = [(xs[i] + 0.5, ys[i] + 0.5) for i in chosen], max(share, best[1])
    return best


class WatchLine:
    """Keeps the places until our bases change: 10 to 20 ms each time."""

    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self._bases: list[Pos] = []
        self._ground: Ground | None = None
        self._near: np.ndarray | None = None
        self._likely: np.ndarray | None = None
        self._places: dict[int, list[Point2]] = {}

    def _look(self) -> bool:
        """Our bases or the ways between them may be new. False while we have none."""
        bot = self.bot
        halls = bot.townhalls
        out = halls.filter(lambda n: n.distance_to(bot.start_location) > 5) or halls       # the way to the main leads past the natural
        bases = sorted(tuple(n.position) for n in out)
        ground = self.army.posts.ground
        if bases and (bases != self._bases or ground is not self._ground):
            self._bases, self._ground, self._places = bases, ground, {}
            self._near, self._likely = ways_in(ground, bases)
        return bool(bases)

    def places(self, count: int) -> list[Point2]:
        if not self._look():
            return []
        if count not in self._places:
            height = self.bot.game_info.terrain_height.data_numpy
            self._places[count] = [Point2(p) for p in watch_places(self._near, self._likely, count, height)[0]]
        return self._places[count]

    def walk(self, p: Pos) -> float:
        """From there to the closest of our bases."""
        if not self._look():
            return math.inf
        return self._ground._at(self._near, p)
