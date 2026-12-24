"""Base spots a nexus can really stand on.

python-sc2 works out from the minerals and geysers where a base goes, and on three maps of the 2026 ladder pool it
is wrong for some bases: one cell off on Ley Lines (it does not know one of the mineral types there), on top of a
watchtower on Magannatha, and one cell off in about 1 of 12 games on Torches (the result depends on the order the game
lists the minerals in; there it can be our third base). The game silently refuses a nexus there. On Ley Lines that is
the 6th base, and the bot sent the same order twice a second until the game ended (1,180 times in one test game),
built nothing else, and ran out of minerals. So at the start we ask the game about every spot, and move the refused
ones next door. Spots that are blocked later (an enemy building, a burrowed unit) are handled in Macro.next_base_spot.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

MAX_SHIFT = 3   # cells. Further away it is not the same base any more (rocks on the spot, for example)


def nearby(spot: Point2) -> list[Point2]:
    r = range(-MAX_SHIFT, MAX_SHIFT + 1)
    return [Point2((spot.x + dx, spot.y + dy)) for dx in r for dy in r if dx or dy]


def best_spot(legal: list[Point2], resources: list[Point2]) -> Point2 | None:
    """The legal spot with the shortest trips to the minerals and geysers."""
    if not legal or not resources:
        return None
    return min(legal, key=lambda p: sum(p.distance_to(r) for r in resources))


async def repair_base_spots(bot: BulwarkBot) -> dict[Point2, Point2]:
    """Moves refused base spots to the closest legal place, for every module that uses expansion_locations_list."""
    spots = bot._expansion_positions_list
    starts = [bot.start_location, *bot.enemy_start_locations]
    candidates = [p for p in spots if all(p.distance_to(s) > 5 for s in starts)]
    placeable = await bot.can_place(U.NEXUS, candidates)
    moved: dict[Point2, Point2] = {}
    for spot in [p for p, ok in zip(candidates, placeable) if not ok]:
        around = nearby(spot)
        legal = [p for p, ok in zip(around, await bot.can_place(U.NEXUS, around)) if ok]
        resources = [r.position for r in bot.mineral_field.closer_than(11, spot) + bot.vespene_geyser.closer_than(11, spot)]
        better = best_spot(legal, resources)
        if better is None:
            log.info("base spot %s: the game refuses a nexus there and nothing next to it works", spot)
            continue
        moved[spot] = better
        log.info("base spot %s moved to %s: the game refuses a nexus on the first one", spot, better)
    if moved:
        spots[:] = [moved.get(p, p) for p in spots]  # in place: python-sc2 caches this list for the whole frame
        owners = bot._resource_location_to_expansion_position_dict
        for where, bases in owners.items():
            owners[where] = {moved.get(p, p) for p in bases}
    return moved
