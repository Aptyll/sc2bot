"""Who is in the grip of a Cyclone walks away from it, behind the others.

Lock On takes hold from 7 cells and deals 400 damage in 14 s, and it holds up to a distance of 15. A stalker that fights on is dead after six
seconds. One that walks away is free after two, and a Cyclone that comes after it has to come past the rest of us.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sc2.ids.ability_id import AbilityId
from sc2.ids.buff_id import BuffId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.shots import loaded

if TYPE_CHECKING:
    from bot.main import BulwarkBot

QUICK = {U.STALKER, U.SENTRY, U.ADEPT, U.HIGHTEMPLAR, U.ARCHON}      # zealots and immortals are too slow to get away: they fight on


def way_out(u: Point2, cyclones: list[Point2], home: Point2) -> Point2:
    """Where to: home, unless that leads towards them. Then straight away from them."""
    x = sum(c.x for c in cyclones) / len(cyclones) - u.x
    y = sum(c.y for c in cyclones) / len(cyclones) - u.y
    hx, hy = home.x - u.x, home.y - u.y
    far, way = (x * x + y * y) ** 0.5 or 1.0, (hx * hx + hy * hy) ** 0.5
    if way > 6 and hx * x + hy * y < 0.3 * far * way:
        return home
    return Point2((u.x - 6 * x / far, u.y - 6 * y / far))


def walks_away(bot: BulwarkBot, u: Unit, enemies: Units, blink: bool = False) -> bool:
    """True when u got its order here."""
    if not config.LOCKON_BACK or u.type_id not in QUICK or not u.has_buff(BuffId.LOCKON):
        return False
    cyclones = enemies.of_type(U.CYCLONE).closer_than(config.LOCKON_REACH + 1, u)
    in_range = cyclones.filter(lambda e: u.target_in_range(e))
    if in_range and u.type_id is U.STALKER and loaded(u):
        u.attack(min(in_range, key=lambda e: e.health))
        return True
    there = [c.position for c in cyclones] or [bot.scouting.enemy_main_guess]
    goal = way_out(u.position, there, bot.start_location)
    if blink and u.type_id is U.STALKER and bot.army.blink_ready(u):
        spot = u.position.towards(goal, config.BLINK_RANGE)
        if bot.in_pathing_grid(spot):
            u(AbilityId.EFFECT_BLINK_STALKER, spot)
            bot.army._blink_ready[u.tag] = bot.time + config.BLINK_COOLDOWN
            return True
    u.move(goal if bot.in_pathing_grid(goal) else bot.start_location)
    return True
