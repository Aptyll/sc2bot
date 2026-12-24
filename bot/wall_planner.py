"""Glue between the game and bot/wall.py and bot/layout.py: grids, our natural, the enemy, resource footprints."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from sc2.position import Point2

from bot.gate import GatePlan, plan_gate
from bot.layout import Layout, plan_layout
from bot.openings import GroundMap, Opening, rank_third_bases
from bot.wall import WallPlan, _footprint, bfs, nearest_walkable, plan_gateway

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
        blocked.update(_mineral_cells(m.position))
    for g in bot.vespene_geyser:
        blocked.update(_footprint((g.position.x, g.position.y), 3))
    for x, y in blocked:
        if 0 <= y < walk.shape[0] and 0 <= x < walk.shape[1]:
            walk[y, x] = False
            place[y, x] = False
    return walk, place, blocked


def _mineral_cells(p: Point2) -> list[tuple[int, int]]:
    x, y = int(p.x), int(p.y)
    return [(x - 1, y), (x, y)]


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


def natural_wall_plan(bot: BotAI) -> tuple[WallPlan | None, Point2 | None]:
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
    plan = plan_gateway(
        walk, place,
        (natural.x, natural.y), (bot.start_location.x, bot.start_location.y), (enemy.x, enemy.y),
        blocked=blocked,
    )
    return plan, natural


def gate_plan(bot: BotAI, wall: WallPlan | None) -> GatePlan | None:
    """The pylons that shut our natural's entrance against a flood of zerglings (bot/gate.py)."""
    natural = our_natural(bot)
    if natural is None or wall is None:
        return None
    walk, place, blocked = _grids(bot)
    main, enemy = bot.start_location, bot.enemy_start_locations[0]
    return plan_gate(walk, place, (natural.x, natural.y), (main.x, main.y), (enemy.x, enemy.y), wall, blocked)


@dataclass
class ThirdBase:
    """A third base worth taking, the ways in we would hold with it, and the mineral wall in front of it."""

    position: Point2
    openings: list[Opening]
    mineral_wall: list[Point2]   # patches to mine away before there is a path (usually none)


MINERAL_WALL_COST = 6.0  # opening a mineral wall takes ~8 probes about 20-25 s


def _mineral_walls(bot: BotAI) -> list[list[Point2]]:
    """Groups of mineral patches that belong to no base: they stand there to block a path."""
    loose = [m.position for m in bot.mineral_field
             if min(m.position.distance_to(e) for e in bot.expansion_locations_list) > 9]
    groups: list[list[Point2]] = []
    for p in loose:
        touching = [g for g in groups if any(p.distance_to(q) < 4 for q in g)]
        groups = [g for g in groups if g not in touching] + [[p] + [q for g in touching for q in g]]
    return groups


def _rock_cells(bot: BotAI) -> set[tuple[int, int]]:
    """Cells under destructible rocks, which some maps show as walkable at game start."""
    cells: set[tuple[int, int]] = set()
    for rock in bot.destructables:
        name = rock.name.upper()
        if "DESTRUCT" not in name or "UNBUILD" in name:
            continue
        rx, ry = rock.position
        if "DIAG" in name:
            up = "BLUR" in name
            cells |= {(int(rx) + i, int(ry) + j) for i in range(-5, 5) for j in range(-5, 5)
                      if abs((i - j) if up else (i + j + 1)) <= 3}
        else:
            cells |= {(x, y) for x, y in _footprint((rx, ry), 6) if abs(x + 0.5 - rx) + abs(y + 0.5 - ry) < 5}
    return cells


def third_base_plan(bot: BotAI) -> list[ThirdBase]:
    """Third bases, the one that is easiest to hold together with the natural first.

    A base behind a mineral wall counts too, with only the wall on our side opened: ground armies then
    reach it only through the natural until the enemy opens a path of their own.
    """
    natural = our_natural(bot)
    if natural is None:
        return []
    walk, _, _ = _grids(bot)
    for x, y in _rock_cells(bot):
        if 0 <= y < walk.shape[0] and 0 <= x < walk.shape[1]:
            walk[y, x] = False
    main, nat, enemy = (tuple(p) for p in (bot.start_location, natural, bot.enemy_start_locations[0]))
    options = [tuple(p) for p in bot.expansion_locations_list
               if p.distance_to(natural) > 5 and p.distance_to(bot.start_location) > 5
               and p.distance_to(bot.enemy_start_locations[0]) > 5]
    best: dict[tuple[float, float], tuple[float, ThirdBase]] = {}
    for group in [[], *(g for g in _mineral_walls(bot) if min(p.distance_to(natural) for p in g) < 40)]:
        grid = walk.copy()
        for p in group:
            for x, y in _mineral_cells(p):
                grid[y, x] = True
        for cost, position, openings in rank_third_bases(GroundMap(grid), main, nat, enemy, options):
            cost += MINERAL_WALL_COST if group else 0.0
            if position not in best or cost < best[position][0]:
                best[position] = (cost, ThirdBase(Point2(position), openings, group))
    return [base for _, base in sorted(best.values(), key=lambda b: b[0])]


def to_point(p: tuple[float, float] | None) -> Point2 | None:
    return None if p is None else Point2(p)


__all__ = ["ThirdBase", "gate_plan", "main_layout_plan", "natural_wall_plan", "our_natural", "third_base_plan", "to_point"]
