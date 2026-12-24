"""Tempests that shoot from where our Stalkers don't reach them: everybody who can shoot up goes after them, and nobody turns round.

ArgoBot flew six of them in front of our third base in a test match (5231592, 2026-12-24, research/pvp-army.md). They shoot 10 far, and
stayed 20 to 30 cells from our buildings. Only who is closer than 20 counts as an attacker. So 20 Stalkers walked up to them, the
Tempests flew off, and when they were out of those 20 cells our army went home, shot in the back. Again and again from 6:40 to 12:00:
12,350 lost for 1,425.

A Stalker walks 4.13 a second and a Tempest flies 3.15. Who has one in range keeps it there, also while it stops for its shots. So:

- **When they come near our bases, or shoot at us, all free Stalkers gather out of their reach**, if all of them together win that fight.
  Units, cannons and batteries beside the Tempests count.
- **They go in together**, once most of that strength is there. The way in costs one or two of them, whether five go or fifteen.
- **They go on wherever the Tempests fly**, until those are dead, or cover makes them too strong, or nobody has hit one for a while.
- **Everybody else takes no notice of them** (`prey`): Zealots and Immortals can't hit them.
- **With a ground army beside them** they are a part of that army, and all of ours meets it as usual.
"""

from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING

import numpy as np
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.build_read import WORKERS
from bot.cliffs import middle
from bot.combat import battery_hp, strength_ratio
from bot.shots import loaded

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)

ROLE = "tempests"           # in Army.detached
HUNTERS = {U.STALKER, U.ARCHON, U.VOIDRAY}
# Whose other work can wait for this.
FREE = {None, ROLE, "homeguard", "airwatch", "guard", "drop", "dropguard", "picket", "rover", "tower", "poke", "spy", "homeward"}


def go_in(there: float, going: bool, waited: bool) -> bool:
    """Do those who are there go in, or go on? there: how many times stronger than all of it they are.
    waited: nobody else is on the way, or they took too long."""
    if going:
        return there >= config.TEMPEST_STAY
    return there >= (config.TEMPEST_WIN if waited else config.TEMPEST_GO)


class TempestHunt:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self.on = config.TEMPEST_HUNT
        self.prey: frozenset[int] = frozenset()     # the Tempests nobody else has to care about
        self.hunting = False                        # the free Stalkers belong to us...
        self.going = False                          # ...and are at the Tempests, not waiting for each other out of their reach
        self.hunts = 0
        self._since = -99.0                         # when they last began to wait, or to go
        self._hit_at = -99.0                        # when the Tempests last lost hit points
        self._hp: dict[int, float] = {}
        self._not_before = -99.0
        self._detour: dict[int, float] = {}         # tag -> how much further it is on foot
        self._measured = -99.0

    def step(self, threats: Units) -> Units:
        """Orders for the hunters. Returns the threats that are left for everybody else."""
        from bot.army import Mode

        army, bot, now = self.army, self.bot, self.bot.time
        self.prey = frozenset()
        if not self.on or now < self._not_before or army.mode is Mode.ATTACK:
            return self._stop(threats)
        ships = [u for u, at in army._seen.values() if u.type_id is U.TEMPEST and now - at <= config.TEMPEST_MEMORY]
        if not ships or not bot.structures:
            return self._stop(threats, "they are gone")
        ships = self._group(ships)
        center = Point2.center([s.position for s in ships])
        # All we know of around there count, not only those in sight: two Stalkers went for one Tempest, and there were five.
        fleet = [u for u, at in army._seen.values() if u.type_id is U.TEMPEST and now - at <= config.TEMPEST_KNOWN
                 and u.position.distance_to(center) < 25]
        around = [e for e in army._enemies_around(center, 15.0) if e.type_id is not U.TEMPEST and e.type_id not in WORKERS]
        if army.value(around) > (config.TEMPEST_ARMY_JOINS if self.hunting else config.TEMPEST_WITH_ARMY) * army.value(fleet):
            return self._stop(threats, "their army is with them")
        tags = {s.tag for s in fleet}
        elsewhere = [e for e in threats if e.tag not in tags and e.position.distance_to(center) > 15]
        team = self._team(center)
        if army.value(elsewhere) > config.TEMPEST_ELSEWHERE * army.value(team):
            return self._stop(threats, "others attack us somewhere else")
        if not self.going and not self._near_us(center, ships):
            return self._stop(threats, "they left")
        if team.amount < (1 if self.hunting else config.TEMPEST_LEAST):
            return self._stop(threats, "nobody left")
        # They fly together: when two are in sight, all others we ever saw are probably right behind them.
        known = sum(s.type_id is U.TEMPEST for s in bot.scouting.army_book.values())
        foes = fleet + around + [fleet[0]] * (0 if self.going else max(0, known - len(fleet)))
        whole = self._ratio(team, foes, center)
        gap = {u.tag: min(u.distance_to(s.position) for s in ships) for u in team}
        there = team.filter(lambda u: gap[u.tag] < config.TEMPEST_RING + (6 if self.going else 3))
        ratio = self._ratio(there, foes, center)
        if self.going and self._out_of_reach(ships):
            self._not_before = now + config.TEMPEST_REST
            return self._stop(threats, "we don't catch them")
        waited = there.amount >= config.TEMPEST_MOST * team.amount or self.hunting and now - self._since > config.TEMPEST_WAIT
        blink = bot.already_pending_upgrade(UpgradeId.BLINKTECH) == 1
        self._measure(ships, there or team)
        near_enough = blink or min(self._detour.values()) <= config.TEMPEST_DETOUR * (1.5 if self.going else 1.0)
        going = near_enough and go_in(ratio, self.going, waited)
        if not going and whole < (config.TEMPEST_STAY if self.hunting else config.TEMPEST_WIN):
            return self._stop(threats, f"they are too strong ({whole:.1f})")
        if not self.hunting:
            self.hunting, self._since, self.hunts = True, now, self.hunts + 1
            log.info("[%s] tempests: %d of them at (%.0f, %.0f), %d of ours together are %.1f times as strong", bot.time_formatted,
                     len(fleet), *center, team.amount, whole)
        if going != self.going:
            self.going, self._since, self._hit_at = going, now, now
            log.info("[%s] tempests: %s, %d of %d against %d, strength %.1f%s", bot.time_formatted, "go in" if going else "back out of their reach",
                     there.amount, team.amount, len(fleet), ratio, "" if near_enough else ", a cliff is in between")
        for tag in [t for t, r in army.detached.items() if r == ROLE and t not in team.tags]:
            del army.detached[tag]
        bot.early.guards -= team.tags
        army.detached |= {t: ROLE for t in team.tags}
        self.prey = frozenset(tags)
        if self.going:
            army._each(team, lambda u: self._shoot(u, self._closest(u, ships, blink), team, blink), center)
        else:
            army._each(team, lambda u: self._wait(u, ships, gap[u.tag]), bot.structures.closest_to(center).position)
        return threats.tags_not_in(self.prey)

    def _stop(self, threats: Units, why: str = "") -> Units:
        if self.hunting:
            log.info("[%s] tempests: over, %s", self.bot.time_formatted, why or "enough")
            for tag in [t for t, r in self.army.detached.items() if r == ROLE]:
                del self.army.detached[tag]
        self.hunting = self.going = False
        self._hp.clear()
        return threats

    def _group(self, ships: list[Unit]) -> list[Unit]:
        """Those that fly together, around the one closest to our units or bases."""
        first = min(ships, key=lambda s: self.bot.structures.closest_distance_to(s.position))
        return [s for s in ships if s.position.distance_to(first.position) < 14]

    def _team(self, center: Point2) -> Units:
        army = self.army
        return army.units().of_type(HUNTERS).filter(
            lambda u: army.detached.get(u.tag) in FREE and u.distance_to(center) < config.TEMPEST_CALL and not self.bot.templar.busy(u))

    def _near_us(self, center: Point2, ships: list[Unit]) -> bool:
        army = self.army
        more = 6 if self.hunting else 0         # it used to end and begin again every second
        return (self.bot.structures.closest_distance_to(center) < config.TEMPEST_FROM + more
                or any(s.position.distance_to(u.position) < config.TEMPEST_REACH + more for u in army.units() for s in ships
                       if army.detached.get(u.tag) in FREE))

    def _ratio(self, ours: Units, foes: list[Unit], center: Point2) -> float:
        """How much stronger than them we are, with what stands there to help them."""
        army, theirs = self.army, self.bot.enemy_structures.ready
        if not ours:
            return 0.0
        guns = [s for s in theirs.of_type({U.PHOTONCANNON, U.MISSILETURRET, U.SPORECRAWLER}) if s.position.distance_to(center) < 13]
        batteries = [s.energy for s in theirs.of_type(U.SHIELDBATTERY) if s.position.distance_to(center) < 10]
        side = army._side(foes + guns, list(ours)).plus(0.0, battery_hp(batteries))
        return strength_ratio(army._side(list(ours), foes + guns), side)

    def _out_of_reach(self, ships: list[Unit]) -> bool:
        """Nobody has hit one of them for a while."""
        now = self.bot.time
        for s in ships:
            hp = s.health + s.shield
            if hp < self._hp.get(s.tag, hp) - 5:
                self._hit_at = now
            self._hp[s.tag] = hp
        return now - max(self._hit_at, self._since) > config.TEMPEST_PATIENCE

    def _measure(self, ships: list[Unit], team: Units) -> None:
        """How much further than in a straight line it is on foot to where a Stalker reaches each of them. In a staged fight twelve of ours
        walked along the edge of a cliff, under fire from the other side, and died one by one. One search over the map (3 ms)."""
        now, tags = self.bot.time, {s.tag for s in ships}
        if now - self._measured < config.TEMPEST_MEASURE and tags <= self._detour.keys():
            return
        self._measured = now
        here, reach = middle(list(team)), config.TEMPEST_SHOT - 0.5
        way = np.array(self.army.posts.ground.map.distance(here))
        ys, xs = np.mgrid[:way.shape[0], :way.shape[1]] + 0.5
        self._detour = {}
        for s in ships:
            there = way[np.hypot(xs - s.position.x, ys - s.position.y) <= reach]
            on_foot = float(there.min()) if there.size else math.inf
            self._detour[s.tag] = on_foot - max(0.0, here.distance_to(s.position) - reach)

    def _closest(self, u: Unit, ships: list[Unit], blink: bool) -> Unit:
        """Everybody goes for the one closest to himself, a little further for one that is nearly dead. When all went for the same one, the
        others turned round and shot."""
        jump = blink and self.army.blink_ready(u)
        return min(ships, key=lambda s: u.distance_to(s.position) + (s.health + s.shield) / 100 + (0 if jump else min(99.0, self._detour[s.tag])))

    def _wait(self, u: Unit, ships: list[Unit], gap: float) -> None:
        """Around them, out of their reach: closer than that they shoot us one by one."""
        ship = min(ships, key=lambda s: u.distance_to(s.position))
        in_range = self.bot.enemy_units.filter(lambda e: u.target_in_range(e))
        if gap < config.TEMPEST_RING - 1:
            u.move(self.army._way_out(u, ships, 4.0) or u.position.towards(ship.position, -4))
        elif in_range and loaded(u):
            u.attack(in_range.closest_to(u))
        elif gap > config.TEMPEST_RING + 1.5:
            u.move(ship.position)
        else:
            u.stop()

    def _shoot(self, u: Unit, target: Unit, team: Units, blink: bool) -> None:
        army, bot = self.army, self.bot
        ships = bot.enemy_units.tags_in(self.prey)
        if u.type_id is U.VOIDRAY and ships:
            bot.air.fight(u, team, ships.closer_than(12, u), target.position)
            return
        in_range = ships.filter(lambda s: u.target_in_range(s))
        if u.type_id is not U.STALKER:
            u.attack(in_range.closest_to(u) if in_range else target.position)
            return
        ready = blink and army.blink_ready(u)
        if ready and u.shield <= 0 and u.health <= config.TEMPEST_HURT * u.health_max and ships:
            spot = army._blink_escape(u, ships)
            if spot is not None:
                self._blink(u, spot)
                return
        if in_range and loaded(u):
            u.attack(army._stalker_target(u, in_range))
            return
        far = u.distance_to(target.position) - config.TEMPEST_SHOT
        if ready and far > 1.5 and u.shield > 0.3 * u.shield_max:
            spot = target.position.towards(u.position, max(config.TEMPEST_SHOT - 3, u.distance_to(target.position) - config.BLINK_RANGE + 0.2))
            if bot.in_pathing_grid(spot) and bot.is_visible(spot):
                self._blink(u, spot)
                u.attack(target, queue=True)
                return
        if far > -3:
            u.move(target.position)         # on their heels, also while the weapon cools down

    def _blink(self, u: Unit, spot: Point2) -> None:
        u(AbilityId.EFFECT_BLINK_STALKER, spot)
        self.army._blink_ready[u.tag] = self.bot.time + config.BLINK_COOLDOWN
