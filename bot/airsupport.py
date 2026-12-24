"""Void Rays, Tempests and Carriers that fight above the stalkers.

Zerglings and roaches cannot shoot up, and they are most of what a Zerg has at 8:00. So these units shoot from
behind the stalkers' front line and only care about the few enemies that can hit them: hydralisks, queens,
mutalisks, corruptors. They never lead, and they leave when their shields are gone while one of those is close.

The game data lists no weapon for Void Rays and Carriers, so python-sc2 believes they have no range and can't
attack. The numbers it lacks are here.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config

if TYPE_CHECKING:
    from bot.main import BulwarkBot

AIR_REACH = {U.VOIDRAY: 6.0, U.CARRIER: 8.0, U.TEMPEST: 10.0}
AIR_TYPES = set(AIR_REACH)
SCOUTS_UP = {U.OVERLORD, U.OVERSEER, U.OBSERVER, U.INTERCEPTOR, U.OVERLORDTRANSPORT}      # no targets for a Tempest
STATIC_ANTI_AIR = {U.SPORECRAWLER, U.MISSILETURRET, U.PHOTONCANNON}
# Can hit flyers although the game data shows no weapon for it.
HIDDEN_ANTI_AIR = {U.VOIDRAY: 6.0, U.CARRIER: 12.0, U.BATTLECRUISER: 6.0, U.INFESTOR: 9.0, U.VIPER: 8.0, U.HIGHTEMPLAR: 8.0,
                   U.SENTRY: 5.0, U.WIDOWMINEBURROWED: 5.0}


def reach_up(e: Unit) -> float:
    """How far this enemy can shoot at a flyer, 0 if it can't."""
    return HIDDEN_ANTI_AIR.get(e.type_id, 0.0) or (e.air_range if e.can_attack_air else 0.0)


def prefer(can_hit_us: bool, armored: bool, hp: float, armored_bonus: bool) -> tuple:
    """Sort key for a target in range, smallest first: what can shoot back, then what we hurt most, then the weakest."""
    return (not can_hit_us, armored_bonus and not armored, hp)


class Hangar:
    """How many interceptors each Carrier has. The game only shows the ones in the air, and whether one is being built."""

    START, FULL = 4, 8

    def __init__(self) -> None:
        self.count: dict[int, int] = {}
        self._progress: dict[int, float] = {}

    def building(self, carrier: int, progress: float | None) -> None:
        """progress of the interceptor in the making, None when there is none."""
        have = self.count.setdefault(carrier, self.START)
        before = self._progress.get(carrier)
        if before is not None and (progress is None or progress < before) and before > 0.8:
            have += 1
        self.count[carrier] = min(have, self.FULL)
        self._progress[carrier] = progress

    def lost_one(self, carrier: int) -> None:
        self.count[carrier] = max(0, self.count.get(carrier, self.START) - 1)


class AirSupport:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self._align_again: dict[int, float] = {}    # void ray tag -> when Prismatic Alignment is ready again
        self.alignments = 0
        self.hangar = Hangar()
        self._out: dict[int, Point2] = {}           # interceptors in the air a step ago
        self._empty: set[int] = set()               # carriers that wait for new interceptors
        self._updated = -1

    def update(self) -> None:
        """Once per step, also out of combat: keep count of the interceptors."""
        if self._updated == self.bot.state.game_loop:
            return
        self._updated = self.bot.state.game_loop
        carriers = self.bot.units(U.CARRIER).filter(lambda c: not c.is_hallucination)
        for c in carriers:
            building = [o.progress for o in c.orders if o.ability.id == AbilityId.BUILD_INTERCEPTORS]
            self.hangar.building(c.tag, building[0] if building else None)
        for tag in self.bot.state.dead_units & self._out.keys():
            if carriers:
                self.hangar.lost_one(carriers.closest_to(self._out[tag]).tag)
        self._out = {i.tag: i.position for i in self.bot.units(U.INTERCEPTOR)} if carriers else {}

    def fight(self, u: Unit, army: Units, near: Units, target: Point2) -> None:
        """One step for one unit. near: enemies within 12 of it. target: where the army is going."""
        self.update()
        if u.type_id is U.TEMPEST and config.TEMPEST_FAR and self._tempest(u):
            return
        static = self.bot.enemy_structures.of_type(STATIC_ANTI_AIR).ready
        if static:
            near = near + static.closer_than(12, u)
        shooters = [e for e in near if reach_up(e)]
        threat = [e for e in shooters if e.distance_to(u) < reach_up(e) + e.radius + u.radius + config.AIR_MARGIN]
        if threat and u.shield <= config.AIR_LEAVE_SHIELD * u.shield_max and u.health < config.AIR_LEAVE_HEALTH * u.health_max:
            self._leave(u, threat)
            return
        if u.type_id == U.CARRIER and self._carrier(u, shooters):
            return
        reach = AIR_REACH[u.type_id]
        if threat and u.type_id == U.TEMPEST and u.weapon_cooldown > 5:
            self._leave(u, threat)     # outranges all of them: step out of their reach while it reloads
            return
        in_range = [e for e in near if e.can_be_attacked and e.distance_to(u) <= reach + e.radius + u.radius]
        if in_range:
            pick = min(in_range, key=lambda e: prefer(bool(reach_up(e)), e.is_armored, e.health + e.shield,
                                                      u.type_id == U.VOIDRAY))
            if u.type_id == U.VOIDRAY and pick.is_armored and self.bot.time >= self._align_again.get(u.tag, 0):
                u(AbilityId.EFFECT_VOIDRAYPRISMATICALIGNMENT)
                self._align_again[u.tag] = self.bot.time + config.ALIGNMENT_COOLDOWN
                self.alignments += 1
                return
            u.attack(pick)
            return
        ground = army.filter(lambda f: not f.is_flying)
        if near:
            closest = near.closest_to(u)
            if not shooters or not ground or ground.closest_distance_to(closest) < closest.distance_to(u):
                u.attack(closest)      # nothing here can hit it, or the ground army is in front
            else:
                self._behind(u, ground, closest.position)
            return
        if ground and self._expects_shooters(target):
            self._behind(u, ground, target)
        else:
            u.attack(target)

    def _tempest(self, u: Unit) -> bool:
        """Against flyers it reaches 13, much further than against the ground, and hits big ships for 52. A Battlecruiser reaches 6 and is
        slower: shoot from the edge, step back while reloading, also from Marines below the ships. All shoot at the ship that is closest to
        its end. True if it got its order."""
        reach = u.air_range + u.radius
        flyers = [e for e in self.bot.enemy_units if e.is_flying and e.can_be_attacked and e.type_id not in SCOUTS_UP
                  and e.distance_to(u) < reach + e.radius + config.TEMPEST_STEP_UP]
        if not flyers:
            return False
        threat = [e for e in self.bot.enemy_units if reach_up(e) and e.distance_to(u) < reach_up(e) + e.radius + u.radius + config.TEMPEST_ROOM]
        hurt = u.shield <= config.AIR_LEAVE_SHIELD * u.shield_max and u.health < config.AIR_LEAVE_HEALTH * u.health_max
        if threat and (hurt or u.weapon_cooldown > 5):
            self._leave(u, threat)
            return True
        in_range = [e for e in flyers if e.distance_to(u) <= reach + e.radius]
        if in_range:
            u.attack(min(in_range, key=lambda e: (not e.is_massive, e.health + e.shield)))
        elif any(e.is_massive for e in flyers):
            u.attack(min((e for e in flyers if e.is_massive), key=lambda e: e.distance_to(u)))
        else:
            return False
        return True

    def _carrier(self, u: Unit, shooters: list[Unit]) -> bool:
        """Step back when something that can shoot up comes close. The interceptors stay out and hit just as hard
        while the Carrier is up to 13 away (measured), and pick their next targets themselves. An empty Carrier
        leaves until it has new ones. True if it got its order.
        """
        have = self.hangar.count.get(u.tag, Hangar.START)
        if have <= config.CARRIER_EMPTY:
            self._empty.add(u.tag)
        elif have >= config.CARRIER_READY:
            self._empty.discard(u.tag)
        margin = config.CARRIER_MARGIN * (3 if u.tag in self._empty else 1)
        close = [e for e in shooters if e.distance_to(u) < reach_up(e) + e.radius + u.radius + margin]
        if not close:
            return False
        if u.tag not in self._empty and not any(p.distance_to(u) < 14 for p in self._out.values()):
            return False      # nothing sent out yet: launch first
        self._leave(u, close)
        return True

    def _expects_shooters(self, target: Point2) -> bool:
        """Something that can shoot up was seen lately where we are going, or we are leaving our own bases."""
        bot = self.bot
        if not bot.townhalls or bot.townhalls.closest_distance_to(target) > config.THREAT_RADIUS + 10:
            return True
        return any(reach_up(e) for e in bot.army._enemies_around(target, 16.0))

    def _behind(self, u: Unit, ground: Units, ahead: Point2) -> None:
        """Just behind the ground unit that is furthest ahead."""
        front = ground.closest_to(ahead)
        # One stalker far in front (a lookout, a straggler) is no front line.
        body = ground.filter(lambda f: f.distance_to(front) < 8)
        if body.amount * 2 < ground.amount:
            front = ground.closest_to(ground.center)
        spot = front.position.towards(ahead, -config.AIR_BEHIND) if front.distance_to(ahead) > 0.1 else front.position
        if u.distance_to(spot) > 1.0:
            u.move(spot)

    def _leave(self, u: Unit, threat: list[Unit]) -> None:
        """Away from everything that can hit it, but on the side of our bases."""
        x = sum(e.position.x for e in threat) / len(threat)
        y = sum(e.position.y for e in threat) / len(threat)
        dx, dy = u.position.x - x, u.position.y - y
        home = self.bot.army.rally_point()
        hx, hy = home.x - u.position.x, home.y - u.position.y
        n, h = math.hypot(dx, dy) or 1.0, math.hypot(hx, hy) or 1.0
        way = (dx / n + 0.5 * hx / h, dy / n + 0.5 * hy / h)
        area = self.bot.game_info.playable_area
        x = min(max(u.position.x + 5 * way[0], area.x + 1), area.x + area.width - 1)
        y = min(max(u.position.y + 5 * way[1], area.y + 1), area.y + area.height - 1)
        u.move(Point2((x, y)))
