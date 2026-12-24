"""Overlords and other spies above our bases, and enemy buildings next to ours: the closest stalkers walk over and shoot them.

A unit without orders shoots what comes into its range, but it never walks there. In a ladder game an overlord hung four cells from our
nexus from 2:10 to 6:57 and watched every building go up, while up to 23 stalkers stood idle eleven cells away. Another one got away
with 78 of its 200 hit points. All six ladder games against Zerg we looked at had one or two of them above our bases by 2:40.

A pylon in a corner of our main was worse. Up to 8:00 bot/rush.py tears down what they build on our side. After that nobody did: in a test
game one stood 20 cells from our nexus until the end, and a player warps zealots or Dark Templar in there every half minute. An
enemy nexus on the spot of our next base stayed too.

This happens only while nobody attacks. The stalkers come from close by (from everywhere for a building) and go back to their post afterwards.
"""

from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING

import numpy as np
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit

from bot import config
from bot.wall import Cell, nearest_walkable

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)

ROLE = "spy"                # in Army.detached
SPIES = {
    U.OVERLORD, U.OVERLORDTRANSPORT, U.OVERSEER, U.OVERSEERSIEGEMODE, U.OBSERVER, U.OBSERVERSIEGEMODE, U.CHANGELING, U.CHANGELINGZEALOT,
    U.CHANGELINGMARINE, U.CHANGELINGMARINESHIELD, U.CHANGELINGZERGLING, U.CHANGELINGZERGLINGWINGS,
}
WORKERS = {U.PROBE, U.SCV, U.DRONE, U.MULE}
REACH = 6.0 + 0.625         # a stalker's range and radius
HALLS = {U.NEXUS, U.HATCHERY, U.LAIR, U.HIVE, U.COMMANDCENTER, U.ORBITALCOMMAND}
SHOOTS = {U.PHOTONCANNON, U.BUNKER, U.SPINECRAWLER, U.PLANETARYFORTRESS}     # at stalkers: these are for the whole army


# ------------------------------------------------------------------ pure --
def team_size(health: float, most: int = config.SPY_TEAM) -> int:
    """Three stalkers for an overlord (5 seconds of shooting), one for a changeling or an observer. Five for a pylon (6 seconds)
    and ten for a nexus (15 seconds)."""
    return max(1, math.ceil(min(most, health / config.SPY_HEALTH_EACH)))


def cells_in_reach(walk: np.ndarray, at: tuple[float, float], reach: float) -> list[Cell]:
    """Where to stand to hit what is at `at`."""
    x0, y0, r = int(at[0]), int(at[1]), math.ceil(reach)
    h, w = walk.shape
    return [(x, y) for y in range(max(0, y0 - r), min(h, y0 + r + 1)) for x in range(max(0, x0 - r), min(w, x0 + r + 1))
            if walk[y, x] and math.dist((x + 0.5, y + 0.5), at) <= reach]


# ------------------------------------------------------------------- bot --
class Spies:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self.on = config.SPIES
        self._prey: dict[int, int] = {}         # our unit -> the spy it shoots
        self._spot: dict[int, Point2] = {}      # our unit -> where it stands to do that
        self._planned: dict[int, float] = {}    # spy -> when we last looked who goes and where to
        self._building: int | None = None       # the enemy building to kill next...
        self._searched = -99.0                  # ...and when we chose it
        self.buildings = 0                      # squads sent to an enemy building, for the match tags

    def step(self, calm: bool) -> None:
        army, now = self.army, self.bot.time
        spies = {e.tag: e for e in self._targets()} if self.on and calm else {}
        for tag, prey in list(self._prey.items()):
            if prey not in spies or army.detached.get(tag) != ROLE:
                self._back(tag)
        if not spies:
            return
        stalkers = army.units().of_type(U.STALKER)
        for spy in spies.values():
            if now - self._planned.get(spy.tag, -99.0) >= (config.INTRUDER_LOOK_EVERY if spy.is_structure else config.SPY_LOOK_EVERY):
                self._planned[spy.tag] = now
                self._plan(spy, stalkers)
            for u in stalkers:
                if self._prey.get(u.tag) != spy.tag:
                    continue
                if u.target_in_range(spy):
                    u.attack(spy)
                else:
                    u.move(self._spot[u.tag])

    def _targets(self) -> list[Unit]:
        """Spies we can shoot, with no armed enemy near them, those closest to a nexus first. Before them the buildings."""
        bot, ours, halls = self.bot, self.bot.structures, self.bot.townhalls
        if not halls:
            return []
        near = [e for e in bot.enemy_units.of_type(SPIES) if e.is_visible and e.can_be_attacked
                and ours.closest_distance_to(e) < config.SPY_NEAR and not self._guarded(e.position)]
        near = sorted(near, key=halls.closest_distance_to)[:config.SPY_AT_ONCE]
        building = next((s for s in bot.enemy_structures if s.tag == self._building), None)
        if bot.time - self._searched >= config.INTRUDER_SEARCH_EVERY or building is None and self._building is not None:
            self._searched, building = bot.time, self._intruder()
            self._building = building.tag if building is not None else None
        return near if building is None else [building, *near]

    def _guarded(self, at: Point2, may_be: float = 0.0) -> bool:
        """Armed enemies there, worth more than this. Workers don't count."""
        near = [e for e in self.army._enemies_around(at, config.SPY_CLEAR) if e.type_id not in WORKERS]
        return bool(near) and self.army.value(near) > may_be

    def _intruder(self) -> Unit | None:
        """The enemy building on our side to kill next: anything beside our buildings, and a base closer to ours than to theirs.

        One we only remember counts too: somebody has to go and look."""
        bot, ours, halls = self.bot, self.bot.structures, self.bot.townhalls
        if not config.INTRUDERS or bot.time < config.CLEAR_UNTIL:
            return None
        shots = bot.enemy_structures.of_type(SHOOTS)
        bases = [s for s in bot.enemy_structures if s.type_id in HALLS]
        homes = [*(b.position for b in bases), *bot.enemy_start_locations]

        def hidden_base(s: Unit) -> bool:
            near = halls.closest_distance_to(s)
            others = [math.dist(s.position, p) for p in homes if math.dist(s.position, p) > 3]
            return s.type_id in HALLS and near < config.INTRUDER_BASE_NEAR and all(near < d for d in others)

        found = [s for s in bot.enemy_structures if s.type_id not in SHOOTS and (s.can_be_attacked or not s.is_visible)
                 and not (shots and shots.closest_distance_to(s) < config.SPY_CLEAR)
                 and (ours.closest_distance_to(s) < config.SPY_NEAR and not self._guarded(s.position)
                      or hidden_base(s) and not self._guarded(s.position, config.INTRUDER_BASE_GUARD))]
        on_it = set(self._prey.values())
        return min(found, key=lambda s: (s.tag not in on_it, halls.closest_distance_to(s)), default=None)

    def _plan(self, spy: Unit, stalkers: list[Unit]) -> None:
        """Who goes, and where each of them stands to shoot: the way counts on foot, not across a cliff."""
        army, ground = self.army, self.army.posts.ground
        free_now = self.bot.game_info.pathing_grid.data_numpy.astype(bool)      # without our buildings
        spots = cells_in_reach(ground.walk & free_now, spy.position, REACH + spy.radius - 0.5)
        if not spots:
            return
        way, closest = ground.map.to_any(spots, config.INTRUDER_WALK if spy.is_structure else config.SPY_WALK)
        options = []
        for u in stalkers:
            on_it = self._prey.get(u.tag) == spy.tag
            cell = nearest_walkable(ground.walk, (int(u.position.x), int(u.position.y)), radius=2)
            if cell is None or not on_it and army.detached.get(u.tag) is not None:
                continue
            x, y = cell
            if math.isfinite(way[y, x]):
                options.append((not on_it, float(way[y, x]), u.tag, closest(x, y)))
            elif on_it:
                self._back(u.tag)
        options.sort()
        sent = 0
        health = spy.health + spy.shield if spy.is_visible else math.inf       # what we only remember reads as 0
        most = config.INTRUDER_BASE_TEAM if spy.type_id in HALLS else config.INTRUDER_TEAM if spy.is_structure else config.SPY_TEAM
        for new, _, tag, (x, y) in options[:team_size(health, most)]:
            self._prey[tag], self._spot[tag] = spy.tag, Point2((x + 0.5, y + 0.5))
            army.detached[tag] = ROLE
            sent += new
        if sent:
            self.buildings += spy.is_structure
            log.info("[%s] spy: %d stalkers go for %s at (%.0f, %.0f)", self.bot.time_formatted, sent, spy.name, *spy.position)

    def _back(self, tag: int) -> None:
        prey = self._prey.pop(tag)
        self._spot.pop(tag, None)
        if self.army.detached.get(tag) == ROLE:
            del self.army.detached[tag]
        if prey in self.bot.state.dead_units and prey not in self._prey.values():
            log.info("[%s] spy: dead", self.bot.time_formatted)
