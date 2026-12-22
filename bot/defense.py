"""Static defense: a pylon, photon cannons and shield batteries at each base.

Each base gets a small cluster on the side facing the enemy. The natural
gets more because that is where early attacks land. The build read adds
more when it sees danger (proxies, all-ins, timing attacks) and puts an
extra cannon by each mineral line against air harass and cloaked units
(cannons are detectors).

Shield batteries autocast on their own. When a base is under attack, the
nearest nexus also uses Battery Overcharge on the battery in the fight.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit

from bot import config
from bot.geometry import away_from_minerals, defense_anchor

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

ORDER_COOLDOWN = 6.0  # seconds before re-ordering the same thing at the same base


@dataclass
class Plan:
    cannons: int
    batteries: int
    mineral_line_cannons: int


class StaticDefense:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self._last_order: dict[tuple[int, str], float] = {}
        self.natural: Point2 | None = None
        self.battery_energy_used = 0.0      # proof that batteries heal: energy they spent (sum of drops)
        self._battery_energy: dict[int, float] = {}

    def on_start(self) -> None:
        # Ground-distance natural (bot/wall_planner.py): the straight-line closest base can be a pocket.
        self.natural = self.bot.natural

    def plan_for(self, nexus: Unit) -> Plan:
        resp = self.bot.scouting.read.response
        is_main = nexus.distance_to(self.bot.start_location) < 5
        is_natural = self.natural is not None and nexus.distance_to(self.natural) < 5
        if is_main:
            cannons, batteries = config.STATIC_DEFENSE_MAIN
        elif is_natural:
            cannons, batteries = config.STATIC_DEFENSE_NATURAL
            cannons += resp.extra_cannons_natural
            batteries += resp.extra_batteries_natural
        else:
            cannons, batteries = config.STATIC_DEFENSE_OTHER
            ready = self.bot.townhalls.ready
            if ready.amount >= 3 and ready.closest_to(self._front_direction(nexus)).tag == nexus.tag:
                cannons, batteries = config.STATIC_DEFENSE_FRONT
        return Plan(cannons, batteries, resp.extra_cannons_per_base)

    def _early_danger(self) -> bool:
        r = self.bot.scouting.read.response
        return r.hold_expansion or r.extra_batteries_natural > 0

    # ------------------------------------------------------------------ step --
    def _track_batteries(self) -> None:
        """Shield batteries autocast Restore; count the energy they spend so we know they really heal."""
        seen = {}
        for b in self.bot.structures(U.SHIELDBATTERY).ready:
            prev = self._battery_energy.get(b.tag)
            if prev is not None and b.energy < prev - 0.5:
                self.battery_energy_used += prev - b.energy
            seen[b.tag] = b.energy
        self._battery_energy = seen

    async def step(self) -> None:
        bot = self.bot
        self._track_batteries()
        self._battery_overcharge()
        if bot.time < config.STATIC_DEFENSE_START_TIME and not self._early_danger():
            return
        if bot.macro.rebuilding():
            return  # units first
        for nexus in bot.townhalls:
            if nexus.build_progress < 0.5:
                continue
            plan = self.plan_for(nexus)
            toward = self._front_direction(nexus)
            anchor = defense_anchor(nexus.position, toward)
            wall = bot.wall
            at_natural = self.natural is not None and nexus.distance_to(self.natural) < 5
            if at_natural and wall is not None and wall.pylon is not None:
                anchor = Point2(wall.pylon)  # the wall's pylon: batteries stand behind the wall
            if plan.cannons or plan.batteries:
                if await self._cluster(nexus, "front", anchor, plan.cannons, plan.batteries):
                    return  # one order per step keeps spending predictable
            if plan.mineral_line_cannons:
                minerals = bot.mineral_field.closer_than(10, nexus)
                if minerals:
                    # Just past the far edge of the mineral line.
                    spot = away_from_minerals(minerals.center, nexus.position, 2.5)
                    if await self._cluster(nexus, "minerals", spot, plan.mineral_line_cannons, 0):
                        return

    def _front_direction(self, nexus: Unit) -> Point2:
        """Point the cluster towards where attacks come from: the enemy's natural is the better guess than
        their main, since armies leave from there."""
        return self.bot.scouting.enemy_natural() or self.bot.scouting.enemy_main_guess

    async def _cluster(self, nexus: Unit, name: str, anchor: Point2, cannons: int, batteries: int) -> bool:
        """Make sure a pylon and the wanted buildings exist around `anchor`. Returns True if it ordered something."""
        bot = self.bot
        key = (nexus.tag, name)
        if bot.time - self._last_order.get(key, -99) < ORDER_COOLDOWN:
            return False
        pylons = bot.structures(U.PYLON).closer_than(6, anchor)
        if not pylons:
            # The probe needs time to walk there before the pylon shows up: don't order a second one.
            if bot.time - self._last_order.get(key, -99) < 25:
                return False
            if bot.can_spend(U.PYLON):
                if bot.wall is not None and bot.wall.pylon is not None and anchor.distance_to(Point2(bot.wall.pylon)) < 0.5:
                    if await bot.can_place_single(U.PYLON, anchor) and await self._place_exact(U.PYLON, anchor):
                        self._last_order[key] = bot.time
                        return True
                if await self._place(U.PYLON, anchor, max_distance=6):
                    self._last_order[key] = bot.time
                    return True
            return False
        pylon = pylons.closest_to(anchor)
        if not pylon.is_ready:
            return False
        have_b = bot.structures(U.SHIELDBATTERY).closer_than(8, pylon).amount
        have_c = bot.structures(U.PHOTONCANNON).closer_than(8, pylon).amount
        # One battery per cluster always; more of them wait while gateways sit idle for money.
        if have_b >= 1 and bot.army.production_starved():
            return False
        # Batteries first: they also heal the cannons and units.
        if have_b < batteries and bot.structures(U.CYBERNETICSCORE).ready and bot.can_spend(U.SHIELDBATTERY):
            wall = bot.wall
            # The first battery at the natural goes to the wall plan's spot: behind the wall, reaching the nexus.
            if (have_b == 0 and wall is not None and wall.battery is not None
                    and Point2(wall.pylon).distance_to(pylon.position) < 1.5):
                spot = Point2(wall.battery)
                if await bot.can_place_single(U.SHIELDBATTERY, spot) and await self._place_exact(U.SHIELDBATTERY, spot):
                    self._last_order[key] = bot.time
                    return True
            if await self._place(U.SHIELDBATTERY, pylon.position, max_distance=5):
                self._last_order[key] = bot.time
                return True
        if have_c < cannons and bot.structures(U.FORGE).ready and bot.can_spend(U.PHOTONCANNON):
            if await self._place(U.PHOTONCANNON, pylon.position, max_distance=5):
                self._last_order[key] = bot.time
                return True
        return False

    async def _place_exact(self, type_id: U, pos: Point2) -> bool:
        bot = self.bot
        worker = bot.economy.pick_worker(pos)
        if worker is None:
            return False
        worker.build(type_id, pos)
        log.info("[%s] defense: %s at %s (wall plan)", bot.time_formatted, type_id.name, pos.rounded)
        return True

    async def _place(self, type_id: U, near: Point2, max_distance: int) -> bool:
        bot = self.bot
        pos = await bot.find_placement(type_id, near, max_distance=max_distance, placement_step=1)
        if pos is None:
            return False
        if type_id != U.PYLON and not bot.state.psionic_matrix.covers(pos):
            return False
        worker = bot.economy.pick_worker(pos)
        if worker is None:
            return False
        worker.build(type_id, pos)
        log.info("[%s] defense: %s at %s", bot.time_formatted, type_id.name, pos.rounded)
        return True

    # ------------------------------------------------------- battery overcharge --
    def _battery_overcharge(self) -> None:
        bot = self.bot
        if not bot.army.in_combat or not bot.has_ability(AbilityId.BATTERYOVERCHARGE_BATTERYOVERCHARGE):
            return  # Battery Overcharge doesn't exist on older clients (e.g. the 4.10 Linux build)
        for battery in bot.structures(U.SHIELDBATTERY).ready:
            if not bot.enemy_units.closer_than(8, battery).exclude_type({U.PROBE, U.SCV, U.DRONE}):
                continue
            nexus = bot.townhalls.ready.closest_to(battery) if bot.townhalls.ready else None
            if nexus is None or nexus.energy < 50 or nexus.distance_to(battery) > 12:
                continue
            nexus(AbilityId.BATTERYOVERCHARGE_BATTERYOVERCHARGE, battery)
            log.info("[%s] battery overcharge", bot.time_formatted)
            return
