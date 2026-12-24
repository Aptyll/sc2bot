"""Colossi: burn the line with the most in it, and stay out of reach between two shots.

The beam runs across the target, at a right angle to the way the Colossus looks, and burns everything on it. The unit with
the least health in range is often a lone one at the edge, so the bot picks the target whose line holds the most value.
With the Extended Thermal Lance a Colossus shoots farther than anything Terran or Zerg have on the ground except tanks and
Lurkers, so while it reloads it keeps that distance.
"""

from __future__ import annotations

import math

from sc2.ids.upgrade_id import UpgradeId as Up
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.shots import loaded


def lance_gain(me: tuple[float, float], target: tuple, enemies: list[tuple], damage: float) -> float:
    """Resources one shot at `target` burns. Pure, unit tested. Units are (x, y, radius, health now, full health, cost)."""
    dx, dy = target[0] - me[0], target[1] - me[1]
    far = math.hypot(dx, dy) or 1.0
    dx, dy = dx / far, dy / far
    total = 0.0
    for x, y, r, hp, full, cost in enemies:
        ex, ey = x - target[0], y - target[1]
        along, across = abs(ex * dx + ey * dy), abs(ey * dx - ex * dy)
        if along <= config.LANCE_DEPTH + r and across <= config.LANCE_SIDE + r and full > 0:
            total += cost * min(damage, hp) / full
            if hp <= damage:
                total += config.LANCE_KILL_BONUS * cost     # a dead one shoots no more
    return total


def _tuple(bot, e: Unit) -> tuple:
    cost = bot.calculate_unit_value(e.type_id)
    return e.position.x, e.position.y, e.radius, e.health + e.shield, e.health_max + e.shield_max, cost.minerals + cost.vespene


def best_line(bot, u: Unit, in_range: Units, near: Units) -> Unit:
    """The enemy in range to shoot at, so that the beam burns the most."""
    burnt = [_tuple(bot, e) for e in near if not e.is_flying]
    me = (u.position.x, u.position.y)
    return max(in_range, key=lambda e: lance_gain(me, _tuple(bot, e), burnt, config.LANCE_DAMAGE))


def reach(bot) -> float:
    """How far our colossi shoot. python-sc2 only knows the range without the upgrade, so they aimed at what was within 7 and could shoot 9."""
    return config.LANCE_REACH if Up.EXTENDEDTHERMALLANCE in bot.state.upgrades else config.COLOSSUS_REACH


def reached(bot, u: Unit, enemies: Units) -> Units:
    far = reach(bot) + u.radius
    return enemies.filter(lambda e: not e.is_flying and e.distance_to(u) <= far + e.radius)


def colossus(bot, u: Unit, near: Units, target: Point2) -> None:
    ground = near.filter(lambda e: not e.is_flying)
    in_range = reached(bot, u, ground)
    if in_range and loaded(u):
        u.attack(best_line(bot, u, in_range, ground))
        return
    # Only from those we outrange by enough: a step back from marines with a range of 7 against 5 puts them out of our own reach.
    # Flyers (Vikings) are faster than we are: running from them only costs shots.
    safe = reach(bot) - config.LANCE_LONGER
    close = ground.filter(lambda e: e.can_attack_ground and e.ground_range <= safe
                          and e.distance_to(u) < e.ground_range + e.radius + u.radius + config.LANCE_KEEP_AWAY)
    if close and not loaded(u):
        away = u.position.towards(Point2.center([e.position for e in close]), -2)
        if bot.in_map_bounds(away):
            u.move(away)
            return
    if ground:
        u.attack(ground.closest_to(u))
    else:
        u.attack(target)
