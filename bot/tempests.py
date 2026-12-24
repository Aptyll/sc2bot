"""Tempests that shoot from where our Stalkers don't reach them: everybody who can shoot up goes after them, and nobody turns round.

ArgoBot flew six of them in front of our third base in a test match (5231592, 2026-12-24, research/pvp-army.md). They shoot 10 far, and
stayed 20 to 30 cells from our buildings. Only who is closer than 20 counts as an attacker. So 20 Stalkers walked up to them, the
Tempests flew off, and when they were out of those 20 cells our army went home, shot in the back. Again and again from 6:40 to 12:00:
12,350 lost for 1,425.

A Stalker walks 4.13 a second and a Tempest flies 3.15. Who has one in range keeps it there, also while it stops for its shots. So:

- **When they come near our bases, or shoot at us, all free Stalkers go** if they win that fight, and also the cannons and batteries
  that stand there count (`strong_enough`).
- **They go on wherever the Tempests fly**, until those are dead, or cover makes them too strong, or nobody has hit one for a while.
- **Everybody else takes no notice of them** (`prey`): Zealots and Immortals can't hit them.
- **With a ground army beside them** they are a part of that army, and all of ours meets it as usual.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.build_read import WORKERS
from bot.combat import battery_hp, strength_ratio
from bot.shots import loaded

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)

ROLE = "tempests"           # in Army.detached
HUNTERS = {U.STALKER, U.ARCHON, U.VOIDRAY}
# Whose other work can wait for this.
FREE = {None, ROLE, "homeguard", "airwatch", "guard", "drop", "dropguard", "picket", "rover", "tower", "poke", "spy", "homeward"}


def strong_enough(ratio: float, going: bool) -> bool:
    """Do we go, or go on? ratio: how much stronger than all of it we are."""
    return ratio >= (config.TEMPEST_STAY if going else config.TEMPEST_GO)


class TempestHunt:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self.on = config.TEMPEST_HUNT
        self.prey: frozenset[int] = frozenset()     # the Tempests nobody else has to care about
        self.hunting = False
        self._since = -99.0
        self._hit_at = -99.0                        # when they last lost hit points
        self._hp: dict[int, float] = {}
        self._not_before = -99.0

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
        around = [e for e in army._enemies_around(center, 15.0) if e.type_id is not U.TEMPEST and e.type_id not in WORKERS]
        if army.value(around) > config.TEMPEST_WITH_ARMY * army.value(ships):
            return self._stop(threats, "their army is with them")
        tags = {s.tag for s in ships}
        elsewhere = [e for e in threats if e.tag not in tags and e.position.distance_to(center) > 15]
        team = self._team(center)
        if army.value(elsewhere) > config.TEMPEST_ELSEWHERE * army.value(team):
            return self._stop(threats, "others attack us somewhere else")
        near = team.closer_than(config.TEMPEST_NEAR, team.closest_to(center)) if team else team
        ratio = self._ratio(near, ships + around, center)
        if not self.hunting and not (self._near_us(center, ships) and strong_enough(ratio, False)):
            return self._stop(threats)
        why = self._enough_of_it(ships, ratio)
        if why:
            self._not_before = now + config.TEMPEST_REST
            return self._stop(threats, why)
        if not self.hunting:
            self.hunting, self._since, self._hit_at = True, now, now
            log.info("[%s] tempests: %d of them at (%.0f, %.0f), %d of ours go after them, strength %.1f", bot.time_formatted, len(ships),
                     *center, near.amount, ratio)
        for tag in [t for t, r in army.detached.items() if r == ROLE and t not in team.tags]:
            del army.detached[tag]
        bot.early.guards -= team.tags
        army.detached |= {t: ROLE for t in team.tags}
        self.prey = frozenset(tags)
        target = min(ships, key=lambda s: s.position.distance_to(near.center) + (s.health + s.shield) / 100)
        blink = bot.already_pending_upgrade(UpgradeId.BLINKTECH) == 1
        army._each(team, lambda u: self._shoot(u, target, team, blink), target.position)
        return threats.tags_not_in(self.prey)

    def _stop(self, threats: Units, why: str = "") -> Units:
        if self.hunting:
            log.info("[%s] tempests: the hunt is over after %.0f s, %s", self.bot.time_formatted, self.bot.time - self._since, why or "enough")
            for tag in [t for t, r in self.army.detached.items() if r == ROLE]:
                del self.army.detached[tag]
        self.hunting = False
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
        return (self.bot.structures.closest_distance_to(center) < config.TEMPEST_FROM
                or any(s.position.distance_to(u.position) < config.TEMPEST_REACH for u in army.units() for s in ships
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

    def _enough_of_it(self, ships: list[Unit], ratio: float) -> str:
        """Why the hunt ends now, or nothing."""
        now = self.bot.time
        if not self.hunting:
            return ""
        for s in ships:
            hp = s.health + s.shield
            if hp < self._hp.get(s.tag, hp) - 5:
                self._hit_at = now
            self._hp[s.tag] = hp
        if not strong_enough(ratio, True):
            return f"they are too strong here ({ratio:.1f})"
        if now - max(self._hit_at, self._since) > config.TEMPEST_PATIENCE:
            return "we don't catch them"
        return ""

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
