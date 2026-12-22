"""Glue between the game and bot/wall.py and bot/layout.py: grids, our natural, the enemy, resource footprints."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import numpy as np

from sc2.position import Point2

from bot.layout import Layout, plan_layout
from bot.wall import WallPlan, _footprint, bfs, nearest_walkable, plan_wall

if TYPE_CHECKING:
    from sc2.bot_ai import BotAI


def our_natural(bot: BotAI) -> Point2 | None:
    """The expansion with the shortest *ground* path from our main.

    Straight-line distance picks the wrong base on maps where a pocket base sits below the main
    cliff (Persephone): close in the air, far on foot.
    """
    cached = getattr(bot, "_ground_natural", None)
    if cached is not None:
        return cached
    main = bot.start_location
    options = [p for p in bot.expansion_locations_list if p.distance_to(main) > 5]
    if not options:
        return None
    walk = _walk_grid(bot)
    dist = bfs(walk, [(int(main.x), int(main.y))])

    def ground(p: Point2) -> float:
        c = nearest_walkable(walk, (int(p.x), int(p.y)), radius=8)
        if c is None or dist[c[1], c[0]] < 0:
            return 1e9
        return float(dist[c[1], c[0]])

    nat = min(options, key=lambda p: (ground(p), p.distance_to(main)))
    bot._ground_natural = nat
    return nat


def _walk_grid(bot: BotAI):
    walk = bot.game_info.pathing_grid.data_numpy.astype(bool).copy()
    # Our own start nexus is unwalkable in the grid: open it so distances can start there.
    sx, sy = int(bot.start_location.x), int(bot.start_location.y)
    walk[sy - 3:sy + 3, sx - 3:sx + 3] = True
    return walk


def _grids(bot: BotAI):
    """Pathing and placement grids for planning at the start of the game, and the cells under resources."""
    walk = _walk_grid(bot)
    place = bot.game_info.placement_grid.data_numpy.astype(bool).copy()
    # The start-of-game pathing grid can show resources as walkable: mark them blocked for both.
    blocked: set[tuple[int, int]] = set()
    for m in bot.mineral_field:
        x, y = int(m.position.x), int(m.position.y)
        for c in ((x - 1, y), (x, y)):
            blocked.add(c)
    for g in bot.vespene_geyser:
        blocked.update(_footprint((g.position.x, g.position.y), 3))
    for x, y in blocked:
        if 0 <= y < walk.shape[0] and 0 <= x < walk.shape[1]:
            walk[y, x] = False
            place[y, x] = False
    return walk, place, blocked


def main_layout_plan(bot: BotAI) -> Layout | None:
    """Where the buildings of the main go (bot/layout.py)."""
    start = bot.start_location
    natural = our_natural(bot)
    if natural is None:
        return None
    walk, place, blocked = _grids(bot)
    return plan_layout(
        walk, place, (start.x, start.y), (natural.x, natural.y),
        [(m.position.x, m.position.y) for m in bot.mineral_field.closer_than(12, start)],
        [(g.position.x, g.position.y) for g in bot.vespene_geyser.closer_than(12, start)],
        blocked=blocked,
    )


def natural_wall_plan(bot: BotAI, buildings: int = 3) -> tuple[WallPlan | None, Point2 | None]:
    natural = our_natural(bot)
    if natural is None:
        return None, None
    walk, place, blocked = _grids(bot)
    # The main nexus footprint is unwalkable in the grid; the natural is empty at game start.
    enemy = bot.enemy_start_locations[0]
    dump = os.environ.get("BULWARK_WALL_DUMP")
    if dump:
        np.savez_compressed(dump, walk=walk, place=place, natural=(natural.x, natural.y),
                            main=(bot.start_location.x, bot.start_location.y), enemy=(enemy.x, enemy.y),
                            blocked=np.array(sorted(blocked) or [(0, 0)]))
    plan = plan_wall(
        walk, place,
        (natural.x, natural.y), (bot.start_location.x, bot.start_location.y), (enemy.x, enemy.y),
        buildings=buildings, blocked=blocked,
    )
    return plan, natural


def to_point(p: tuple[float, float] | None) -> Point2 | None:
    return None if p is None else Point2(p)


__all__ = ["main_layout_plan", "natural_wall_plan", "our_natural", "to_point"]
