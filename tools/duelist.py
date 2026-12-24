"""A small army with good unit control, as a practice opponent (tools/restage.py --skilled).

Plays the way the best ladder bots do in early fights (seen unit by unit in the test matches of 2026-12-24 against Deimos and
negativeZero): everybody shoots the same target, steps out of reach while reloading, hurt ones leave until their shields are
back, nobody stands in front alone, and the whole group leaves when it is weaker and comes back later. Our bot of that day beat
attack-moving copies of the same armies, and lost 1,800 and 1,725 of army without a kill to these: that is what bot/skirmish.py is for.
Tempests keep their distance (`fly`), as those of ArgoBot did in test match 5231592: six of them killed 12,350 of our units from 6:40
to 12:00 for 1,425. It does not lock on with Cyclones or cast spells.
"""

from __future__ import annotations

import numpy as np
from sc2.bot_ai import BotAI
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

WORKERS = {U.PROBE, U.SCV, U.DRONE, U.MULE}
NO_FIGHTERS = WORKERS | {U.OBSERVER, U.OVERLORD, U.OVERSEER, U.LARVA, U.EGG, U.INTERCEPTOR, U.ADEPTPHASESHIFT}
SHOOTERS = {U.STALKER, U.IMMORTAL, U.ADEPT, U.SENTRY, U.ARCHON, U.MARINE, U.MARAUDER, U.REAPER, U.HELLION, U.CYCLONE, U.ROACH,
            U.HYDRALISK, U.QUEEN, U.RAVAGER}
FRAMES = 22.4
FLYERS = {U.TEMPEST}


class Duelist:
    WEAKER = 1.9        # they are worth this many times ours around the fight: everyone leaves (the real ones stay at 1.3)...
    AGAIN = 1.5         # ...until it is no more than this
    NEAR = 14.0         # this close to an enemy a unit is in the fight
    HURT = 0.45         # with less health and shields than this share a unit leaves...
    HEALED = 0.6        # ...until this much of its shields is back (units without shields stay in the second row)
    TOGETHER = 5.0      # nobody goes first with less than half of the group this close
    FLY_OFF = 2.5       # flyers leave when somebody who can shoot them is this close to having them in range...
    TOO_CLOSE = -1.0    # ...and don't take the time for a shot when he has had them there for a while

    def __init__(self, bot: BotAI):
        self.bot = bot
        self.leaving = False
        self.resting: set[int] = set()

    # ------------------------------------------------------------------ the group --
    def _worth(self, units) -> float:
        total = 0.0
        for u in units:
            cost = self.bot.calculate_unit_value(u.type_id)
            total += (cost.minerals + cost.vespene) * (0.5 + 0.5 * u.shield_health_percentage)
        return total

    def order(self, units: Units, goal: Point2, home: Point2) -> None:
        """One look: orders for everybody. goal: where they want to go. home: where they go when they are too weak."""
        foes = self.bot.enemy_units.filter(lambda e: e.type_id not in NO_FIGHTERS and not e.is_hallucination and not e.is_flying)
        prey = self.bot.enemy_units.filter(lambda e: e.type_id in WORKERS)
        if not units:
            return
        ours = np.array([u.position for u in units])
        if not foes:
            self.leaving = False
            for u in units:
                close = prey.closer_than(u.ground_range + 3, u)
                if close and u.weapon_cooldown <= 1:
                    u.attack(close.closest_to(u))
                elif u.is_idle or u.is_moving or u.order_target != goal:
                    u.attack(goal)
            return
        theirs = np.array([e.position for e in foes])
        gaps = np.hypot(ours[:, None, 0] - theirs[None, :, 0], ours[:, None, 1] - theirs[None, :, 1])
        fighting = [u for u, row in zip(units, gaps) if row.min() < self.NEAR]
        against = [e for e, column in zip(foes, gaps.T) if column.min() < self.NEAR]
        ratio = self._worth(against) / max(1.0, self._worth(fighting)) if fighting else 0.0
        if ratio > self.WEAKER:
            self.leaving = True
        elif ratio < self.AGAIN:
            self.leaving = False
        middle = Point2((float(np.median(ours[:, 0])), float(np.median(ours[:, 1]))))
        for u, row in zip(units, gaps):
            if row.min() > self.NEAR:
                u.attack(goal if not self.leaving else home)
            elif u.type_id in SHOOTERS and u.ground_range > 2:
                self._shooter(u, units, foes, prey, middle, home)
            elif self.leaving:
                u.move(home)
            else:
                u.attack(foes.closest_to(u))

    def fly(self, units: Units, goal: Point2, home: Point2) -> None:
        """One look for flyers with a long range: shoot whoever is in it, stay out of the reach of all who can shoot up, come back at once."""
        seen = self.bot.enemy_units.filter(lambda e: e.type_id not in NO_FIGHTERS and not e.is_hallucination)
        foes = seen.filter(lambda e: not e.is_flying)
        for u in units:
            near = [e for e in foes if e.position.distance_to(u.position) < 18]
            danger = [e for e in seen if (e.can_attack_air or e.type_id is U.SENTRY) and e.position.distance_to(u.position) < 18]
            in_range = [e for e in near if self._gap(u, e) <= u.ground_range]
            room = min((self._gap(u, e) - max(e.air_range, 5.0) for e in danger), default=99.0)
            if in_range and u.weapon_cooldown <= 2 and room > self.TOO_CLOSE:
                u.attack(self._focus(in_range, units))
            elif room < self.FLY_OFF:
                closest = min(danger, key=lambda e: self._gap(u, e) - e.air_range)
                off = u.position.towards(closest.position, -4) if u.position != closest.position else home
                u.move(off.towards(home, 1.5))
            elif in_range:
                u.stop()
            elif near:
                u.move(min(near, key=lambda e: self._gap(u, e)).position)
            else:
                u.attack(goal)

    # ------------------------------------------------------------------ one unit --
    def _gap(self, u: Unit, e: Unit) -> float:
        return u.position.distance_to(e.position) - u.radius - e.radius

    def _away(self, u: Unit, danger: list[Unit], distance: float, home: Point2) -> Point2:
        """The spot this far from here that is furthest from those who can shoot it, a little rather towards home."""
        best, score = u.position, -99.0
        for i in range(12):
            angle = 2 * np.pi * i / 12
            p = u.position.offset((distance * float(np.cos(angle)), distance * float(np.sin(angle))))
            if not self.bot.in_map_bounds(p) or not self.bot.in_pathing_grid(p):
                continue
            s = min(p.distance_to(e.position) for e in danger) + 0.15 * (u.position.distance_to(home) - p.distance_to(home))
            if s > score:
                best, score = p, s
        return best

    def _shooter(self, u: Unit, units: Units, foes: Units, prey: Units, middle: Point2, home: Point2) -> None:
        near = [e for e in foes if e.position.distance_to(u.position) < self.NEAR]
        threats = [e for e in near if self._gap(e, u) < e.ground_range + 0.4 or e.ground_range < 2 and self._gap(e, u) < 2.5]
        in_range = [e for e in near if self._gap(u, e) <= u.ground_range]
        share = (u.health + u.shield) / max(1.0, u.health_max + u.shield_max)
        if share < self.HURT:
            self.resting.add(u.tag)
        elif u.tag in self.resting and (u.shield >= self.HEALED * u.shield_max if u.shield_max else share > self.HURT):
            self.resting.discard(u.tag)
        loaded = u.weapon_cooldown <= 2
        if loaded and in_range:
            u.attack(self._focus(in_range, units))      # a shot that is ready costs almost no time, also on the way out
            return
        if u.tag in self.resting or self.leaving:
            if threats or min(self._gap(u, e) for e in near) < 9:
                u.move(self._away(u, near, 4.0, home))
            else:
                u.stop()
            return
        closest = min(near, key=lambda e: self._gap(u, e))
        gap = self._gap(u, closest)
        speed = max(0.5, u.movement_speed * 1.4)
        if not loaded:
            back = min(closest.ground_range + 0.5 - gap, speed * u.weapon_cooldown / FRAMES / 2) if threats else 0.0
            if back > 0.2:
                u.move(self._away(u, threats, max(1.0, back), home))
            elif gap > u.ground_range + 0.3 and self._joined(u, units, closest):
                u.move(closest.position)
            else:
                u.stop()
            return
        if self._joined(u, units, closest):
            u.attack(closest)
        elif threats:
            u.move(self._away(u, threats, 2.0, home))
        else:
            u.move(middle)

    def _joined(self, u: Unit, units: Units, closest: Unit) -> bool:
        """Do the others stand with it, or in front of it? Then it may walk up."""
        mine = self._gap(u, closest)
        group = [o for o in units if o.tag not in self.resting and self._gap(o, closest) < self.NEAR + 4]
        there = sum(o.position.distance_to(u.position) < self.TOGETHER or self._gap(o, closest) <= mine + 0.5 for o in group)
        return there >= max(1, len(group) / 2)

    def _focus(self, in_range: list[Unit], units: Units) -> Unit:
        """The weakest one that many of ours reach."""
        def score(e: Unit) -> float:
            reach = sum(self._gap(o, e) <= o.ground_range for o in units)
            return e.health + e.shield - 25.0 * min(reach, 6)

        return min(in_range, key=score)
