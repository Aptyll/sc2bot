"""Finished cannons beside us: nobody works in their reach, nobody goes there one at a time.

Why this exists (2026-12-24, practice games on three maps against three cannons in the far corner of our main with a Gateway and a
Robotics Facility behind them, research/early-rushes.md): all three were lost, the first at 4:14, and 143 probes died. The first ones
mined where the cannons reach them, one after the other. Most of the others ran after a single Zealot or Stalker that stood beside the
cannons. Our units went in one by one, as they were finished: three cannons kill a Stalker in two and a half seconds.

- **Mineral fields and geysers in their reach** are left alone, the others of the same base are not (`fields`, Economy.under_guns).
- **Whoever stands in their reach** is no attack (`sheltered`, asked by Army.threats). Probes never fight there.
- **Until we beat all of it at the same time**, their units there and the cannons, everybody waits together between them and our nexus,
  just out of reach, shoots who is in range from there and fights who comes out.
- **Then everyone goes at once** (`storming`), one building after the other, in the order that bot/cannon_watch.py finds best.
- **Orders that lead in there** are taken back (`step`): the army has many rules that send somebody to an enemy.
"""

from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.build_read import WORKERS
from bot.buried import OutOfReach
from bot.cannon_watch import GUN_REACH, CannonWatch
from bot.combat import battery_hp, strength_ratio
from bot.per_step import per_step

if TYPE_CHECKING:
    from bot.rush import RushDefense

log = logging.getLogger(__name__)

MAKERS = {U.GATEWAY, U.WARPGATE, U.ROBOTICSFACILITY, U.STARGATE}
CANNON_SIZE = 1.125
RING = [(math.cos(math.pi * i / 12), math.sin(math.pi * i / 12)) for i in range(24)]


def passes(a: Point2, b: Point2, guns: list[Point2], reach: float) -> bool:
    """Does the straight way from a to b lead through the reach of one of them?"""
    length = a.distance_to(b)
    for g in guns:
        along = 0.0 if length < 0.01 else max(0.0, min(1.0, ((g.x - a.x) * (b.x - a.x) + (g.y - a.y) * (b.y - a.y)) / length ** 2))
        if math.dist(g, (a.x + along * (b.x - a.x), a.y + along * (b.y - a.y))) < reach:
            return True
    return False


class CannonNest(OutOfReach):
    def __init__(self, rush: RushDefense) -> None:
        super().__init__(rush.bot, config.NEST_BELT)
        self.rush, self.cannons = rush, rush.cannons
        self.storming = False
        self.stronger = False               # our army there beats their units there, as long as the cannons don't help them
        self._next = 0.0
        self._logged = -99.0

    # ---------------------------------------------------------- what is there --
    @per_step
    def guns(self) -> list[Point2]:
        """Their finished cannons with power beside our bases."""
        if not config.CANNON_NEST or self.bot.time > config.CLEAR_UNTIL:
            return []
        return [p.place for _, p in self.cannons.pieces() if p.gun and p.left <= 0 and not p.dark]

    def covers(self, where: Point2, more: float = 0.0) -> bool:
        """Do they shoot at a unit or probe that stands here?"""
        return any(g.distance_to(where) < GUN_REACH + more for g in self.guns())

    def sheltered(self, e: Unit) -> bool:
        """An enemy that we leave alone where it is."""
        return not self.storming and self.covers(e.position)

    @per_step
    def fields(self) -> set[int]:
        """Mineral fields and geysers where they shoot at our probes, beside them or on the way to the nexus."""
        bot, out, guns = self.bot, set(), self.guns()
        for nexus in bot.townhalls.ready if guns else ():
            for r in [*bot.mineral_field.closer_than(10, nexus), *bot.gas_buildings.closer_than(10, nexus)]:
                if passes(r.position.towards(nexus, 1.5), nexus.position.towards(r.position, 3.1), guns, GUN_REACH):
                    out.add(r.tag)
        return out

    @per_step
    def there(self) -> list[Unit]:
        """Their units among the cannons, those too that we saw a moment ago."""
        army, now, out = self.rush.army, self.bot.time, []
        for u, at in army._seen.values():
            if now - at <= config.NEST_MEMORY and u.type_id not in WORKERS and self.covers(u.position, config.NEST_AROUND):
                out.append(u)
        return out

    # ------------------------------------------------------------ in or not --
    def look(self, threats: Units) -> None:
        """Once per step, before anybody asks: are we strong enough for all of it at once?"""
        bot, army, guns = self.bot, self.rush.army, self.guns()
        if not guns:
            self.storming = self.stronger = False
            return
        if bot.time < self._next:
            return
        self._next = bot.time + 0.5
        foes = self.there()
        cannons = [s for s, p in self.cannons.pieces() if p.place in guns]
        middle, place = Point2.center(guns), self.place()
        near = (middle, config.NEST_CREW) if self.storming or place is None else (place, config.NEST_CREW / 2)
        crew = [u for u in army.units() if u.ground_dps > 0 and army.detached.get(u.tag) != "strike" and u.distance_to(near[0]) < near[1]]
        if not crew or not foes and not self.storming:
            # Without units there bot/cannon_watch.py does the sums: building by building, only those cannons that reach us. But once we
            # are in there we finish it: at 4:46 everybody walked out again between two Zealots, and in again at 5:00.
            self.storming, self.stronger = False, bool(crew)
            return
        batteries = [s.energy for s in bot.enemy_structures.of_type(U.SHIELDBATTERY).ready if self.covers(s.position)]
        alone = strength_ratio(army._side(crew, foes), army._side(foes, crew)) if foes else 99.0
        all_of_it = foes + cannons
        ratio = strength_ratio(army._side(crew, all_of_it), army._side(all_of_it, crew).plus(0.0, battery_hp(batteries)))
        self.stronger = alone >= (config.NEST_OPEN_ON if self.stronger else config.NEST_OPEN)
        # Not while others attack us somewhere else: then it takes both hands.
        others = army.value([e for e in threats if not self.covers(e.position, config.NEST_AROUND)])
        storm = ratio >= (config.NEST_STORM_ON if self.storming else config.NEST_STORM) and others < config.NEST_ELSEWHERE * army.value(crew)
        if storm != self.storming or bot.time - self._logged > 20:
            self._logged = bot.time
            log.info("[%s] cannon nest: %d cannons and %d units at %s, %d of ours near, strength %.2f with the cannons, %.2f without: %s",
                     bot.time_formatted, len(guns), len(foes), middle.rounded, len(crew), ratio, alone,
                     "everyone goes in" if storm else "we wait outside")
        self.storming = storm

    # ---------------------------------------------------------- the waiting --
    @per_step
    def place(self) -> Point2 | None:
        """Where the army waits while they make units in our main: between them and the place of our nexus, just out of their reach. None:
        they are somewhere else, or there are only cannons, which come after nobody."""
        bot, guns = self.bot, self.guns()
        main = bot.start_location
        if not guns or not bot.structures or bot.structures.closest_distance_to(main) > 12:
            return None
        nest = Point2.center(guns)
        if nest.distance_to(main) > config.CANNON_NEAR_BASE or abs(bot.get_terrain_z_height(nest) - bot.get_terrain_z_height(main)) > 1:
            return None
        if not self.there() and not any(s.distance_to(nest) < 14 for s in bot.enemy_structures.of_type(MAKERS)):
            return None
        room = GUN_REACH + self.belt + self._crowd()
        fields = [*bot.mineral_field.closer_than(10, main), *bot.gas_buildings.closer_than(10, main)]
        spots = [p for r in config.NEST_RING for p in (main.offset((r * x, r * y)) for x, y in RING)
                 if bot.in_map_bounds(p) and bot.in_pathing_grid(p) and all(p.distance_to(f) > 2.5 for f in fields)
                 and all(g.distance_to(p) > room for g in guns)]
        return min(spots, key=lambda p: p.distance_to(nest)) if spots else None

    def _crowd(self) -> float:
        """How far the outermost of ours stand from the place where all of us wait. Ten Stalkers don't fit into a circle of 3: the first
        practice game lost three of them who stood in the front row, in the reach of a cannon."""
        return 1.0 + 0.9 * math.sqrt(self.rush.army.units().amount)

    def hold(self, army: Units, spot: Point2) -> None:
        """Everybody at this place, and nobody follows them in. Who is in range is shot at, as long as we are the stronger ones."""
        seen = self.rush.army.enemy_fighters()
        zones = self._zones()
        for u in army:
            around = [e for e in seen.closer_than(self.belt + 9, u) if e.can_be_attacked]
            if self._room(u, zones) < 0:
                self._out(u, zones)
            elif around and self.stronger:
                self._wait(u, seen, zones)
            elif around and any(e.target_in_range(u, 1.0) for e in around):
                closest = min(around, key=u.distance_to)
                if u.target_in_range(closest) and u.weapon_cooldown <= 0:
                    u.attack(closest)
                else:
                    u.move(u.position.towards(closest.position, -3))
            elif u.distance_to(spot) > self._crowd():
                u.move(spot)
            else:
                u.hold_position()

    def _zones(self) -> list[tuple[float, float, float]]:
        return [(g.x, g.y, 7.0 + CANNON_SIZE) for g in self.guns()]

    def _room(self, u: Unit, zones: list[tuple[float, float, float]]) -> float:
        """How far this unit is out of their reach."""
        return min((math.dist(u.position, (x, y)) - r - u.radius - config.DODGE_MARGIN for x, y, r in zones), default=99.0)

    # ----------------------------------------------------------- not in there --
    def step(self) -> None:
        """After everybody has given orders: those that lead into their reach don't count, unless all of us go in, or somebody has done
        the sums for one of their buildings."""
        guns = self.guns()
        if not guns or self.storming or self.cannons.goal is not None:
            return
        bot, army = self.bot, self.rush.army
        zones, seen = self._zones(), army.enemy_fighters()
        told = {c.unit.tag: c.target for c in bot.actions}
        for u in army.units():
            if u.is_flying or army.detached.get(u.tag) == "strike":
                continue
            room = self._room(u, zones)
            if room < 0:
                self._out(u, zones)
            elif room < config.NEST_VETO and self._leads_in(u, told.get(u.tag, u.order_target), guns):
                self._wait(u, seen, zones)

    def _leads_in(self, u: Unit, goal: Unit | Point2 | int | None, guns: list[Point2]) -> bool:
        if isinstance(goal, int):
            goal = self.bot.enemy_units.find_by_tag(goal) or self.bot.enemy_structures.find_by_tag(goal)
        if goal is None:
            return False
        spot = goal.position
        if spot is not goal:        # a unit or a building: it walks until that is in its range
            if goal.is_mine:
                return False
            spot = spot.towards(u.position, min(max(u.ground_range, 0.1) + u.radius + goal.radius, goal.distance_to(u)))
        return passes(u.position, spot, guns, 7.0 + CANNON_SIZE + u.radius + config.DODGE_MARGIN)
