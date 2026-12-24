"""Zealots without Charge: what they hit when their enemies walk away.

A zealot walks 3.15 cells a second, a probe 3.94 and a stalker 4.13. In our first ladder game with an early attack
(Slenderina, 2026-12-24) five zealots ran after probes and stalkers for two and a half minutes together and hit something in a
third of that time, while two stalkers shot them one by one. A building does not walk away, and a zealot does more damage to
one than a stalker does. So a zealot that runs and gets no closer tears down a building for a while, until something comes
within reach. Attackers only: at home a zealot stays on whoever threatens a base.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sc2.ids.upgrade_id import UpgradeId as Up
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.build_read import WORKERS

if TYPE_CHECKING:
    from bot.main import BulwarkBot


def in_vain(path: list[tuple[float, float, float]]) -> bool:
    """path: (time, cells walked since the row before, distance to the closest enemy). Did the last seconds of running
    bring it no closer? Standing in a queue behind its friends is not running."""
    seconds = path[-1][0] - path[0][0]
    walked = sum(step for _, step, _ in path[1:])
    return (seconds >= config.CHASE_SECONDS and walked >= config.CHASE_RUNNING * seconds
            and path[0][2] - path[-1][2] < config.CHASE_CLOSER * walked)


def worth_hitting(cost: float, hp: float, way: float) -> float:
    """How much of theirs is gone per second of work: cannons and batteries first, then pylons, then the rest."""
    return cost / max(1.0, hp + config.CHASE_WAY_COST * way)


class Chase:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self._path: dict[int, list[tuple[float, float, float]]] = {}
        self._at: dict[int, Point2] = {}
        self._tired: dict[int, float] = {}       # no more running after anybody until then

    @property
    def on(self) -> bool:
        return config.CHASE and Up.CHARGE not in self.bot.state.upgrades

    def order(self, u: Unit, ground: Units, goal: Point2) -> None:
        """ground: their units on the ground near this zealot. goal: what we attack."""
        now = self.bot.time
        reach = [e for e in ground if _gap(u, e) <= config.CHASE_REACH]
        if reach:
            self._path.pop(u.tag, None)
            u.attack(min(reach, key=lambda e: (e.type_id in WORKERS, e.health + e.shield)))
            return
        soldiers = ground.exclude_type(WORKERS)
        prey = (soldiers or ground).closest_to(u) if ground else None
        if prey is not None and now >= self._tired.get(u.tag, 0.0):
            if not self._runs_in_vain(u, _gap(u, prey)):
                u.attack(prey)
                return
            self._path.pop(u.tag, None)
            self._tired[u.tag] = now + config.CHASE_REST
        building = self._building(u)
        if building is not None:
            u.attack(building)
        elif u.distance_to(goal) > 3:
            u.move(goal)            # an attack order would send it after the next probe
        else:
            u.attack(goal)

    def _runs_in_vain(self, u: Unit, gap: float) -> bool:
        now = self.bot.time
        path = self._path.setdefault(u.tag, [])
        if path and (now - path[-1][0] > 1.0 or u.weapon_cooldown > 0):
            path.clear()            # a new chase, or it has just hit something
        path.append((now, u.position.distance_to(self._at[u.tag]) if path else 0.0, gap))
        self._at[u.tag] = u.position
        while len(path) > 1 and now - path[1][0] >= config.CHASE_SECONDS:
            path.pop(0)
        return in_vain(path)

    def _building(self, u: Unit) -> Unit | None:
        bot = self.bot
        height = bot.get_terrain_z_height(u)
        near = [s for s in bot.enemy_structures.closer_than(config.CHASE_BUILDING_RADIUS, u)
                if not s.is_snapshot and not s.is_flying and abs(bot.get_terrain_z_height(s) - height) < 1.0]
        if not near:
            return None

        def value(s: Unit) -> float:
            cost = bot.calculate_unit_value(s.type_id)
            return worth_hitting(cost.minerals + cost.vespene, s.health + s.shield, max(0.0, _gap(u, s)))

        return max(near, key=value)


def _gap(a: Unit, b: Unit) -> float:
    return a.distance_to(b) - a.radius - b.radius
