"""Battlecruisers that jump into our bases: enough units that can shoot up in time, and all of them at once.

BenBotBC beat us with them in a test match (5231591, research/against-terran.md). We saw the first one at 7:39, and two jumped into the
far corner of our main at 8:38. In between we paid for a nexus, a second robotics facility, a forge and the third Colossus, and for no
Stalker. The Stalkers that came afterwards walked or warped in one at a time and died one at a time, 20 of them for not a single ship.
A copy of that match beat the bot in three practice games of three, with 64 to 78 dead probes.

Together they win. In staged fights 8 Stalkers drove two ships away and lost two, 16 drove three away for two, and 20 killed two of
three. So:

- From the first ship or Fusion Core we know of, Stalkers come first until there are enough for one ship more (`wanted`, `short`), and the
  stargates make Tempests. bot/army.py (`desired_type`) and bot/macro.py ask for it.
- A part of the Stalkers waits between the inner mineral lines (the place of bot/airwatch.py): on foot it is 15 seconds from our
  outer bases to the corner of the main.
- When ships come, everybody who can hit them walks up to a ring around them, just out of their reach. Nobody goes in before there are
  enough of us (`strong_enough`), then everybody does, and all shoot at the same ship (`pick`). One that is hurt jumps home, gets
  repaired and is back a minute or two later, so half a kill is worth little.
- Tempests are the answer to a whole fleet (`tempests`, `next_building`). The first two rules came from ships without upgrades. In the
  rematch (5231602) his had Yamato Cannons, armor and weapons, flew with six Vikings and left as soon as they had lost a quarter of
  their hit points: 90 Stalkers died for two of them. For the same money 16 Tempests beat ten such ships and lose one or two of theirs,
  38 Stalkers all die for nothing, and Void Rays are worse still.
- Everybody else takes no notice of them, unless they fly with their ground army.

The functions at the top are plain numbers, so they are unit tested.
"""

from __future__ import annotations

import logging
from collections.abc import Collection, Sequence
from typing import TYPE_CHECKING

import numpy as np
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.per_step import per_step
from bot.shots import loaded

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)

ROLE = "shipwatch"          # in Army.detached
SHIP = U.BATTLECRUISER
# Who fights them, and how many Stalkers one of them is worth against a ship.
WORTH = {U.STALKER: 1.0, U.VOIDRAY: 2.0, U.ARCHON: 1.5, U.TEMPEST: 3.0}
# Whose other work can wait while ships are over our bases.
FREE = {None, ROLE, "homeguard", "airwatch", "guard", "drop", "dropguard", "picket", "rover", "tower", "poke", "spy"}
LOOSE = 3.5                 # waiting: this close to the place is good enough
STALKER_SPEED = 4.13
STALKER_DPS = 12.0          # against a ship's armor


# ------------------------------------------------------------------ pure --
def stalkers_for(ships: int) -> int:
    """So many Stalkers beat this many ships at a small price."""
    return min(config.SHIP_STALKERS_MOST, config.SHIP_STALKERS * ships)


def tempests_for(ships: int) -> int:
    """So many Tempests beat this many ships and the Vikings that fly with them."""
    return min(config.SHIP_TEMPESTS_MOST, round(config.SHIP_TEMPESTS * ships) + config.SHIP_TEMPESTS_MORE) if ships else 0


def strong_enough(ours: float, ships: float, going: bool, waited: float) -> bool:
    """Do we go in, or stay in? ours: whole Stalkers around the ships. ships: whole ones, by their hit points. waited: seconds since
    the first of us stood there."""
    if going:
        return ours >= config.SHIP_STAY * ships
    return ours >= (config.SHIP_GO if waited < config.SHIP_PATIENCE else config.SHIP_GO_LATE) * ships


def pick(ours: Sequence[tuple[float, float]], ships: Sequence[tuple[float, float, float]], last: int | None) -> int:
    """Index of the ship that is down first, the walk to it included. ours: places. ships: place and hit points. last: the one we shoot
    at now, kept unless another one is clearly better."""
    here = np.asarray(ours, dtype=float)

    def seconds(i: int) -> float:
        x, y, hp = ships[i]
        walk = np.maximum(0.0, np.hypot(here[:, 0] - x, here[:, 1] - y) - config.SHIP_REACH).mean() / STALKER_SPEED
        return (hp / (STALKER_DPS * len(here)) + walk) * (config.SHIP_KEEP if i == last else 1.0)

    return min(range(len(ships)), key=seconds)


# ------------------------------------------------------------------- bot --
class ShipWatch:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self.on = config.SHIPWATCH
        self.prey: frozenset[int] = frozenset()     # the ships nobody else has to care about
        self.fights = 0
        self._going = False
        self._ring_since: float | None = None       # when the first of us stood near the ships that are here now
        self._target: int | None = None             # tag of the ship everybody shoots at
        self._raid: list[Unit] = []
        self._raid_at = -99.0
        self._meeting: Point2 | None = None
        self._busy, self._busy_until = "", -99.0        # why everybody is needed elsewhere
        self._most = 0                              # so many ships we knew of at once
        self._came_to: Point2 | None = None         # where they were near our bases the last time

    # ------------------------------------------------- what we need --
    @per_step
    def known(self) -> int:
        """Ships we have seen and not seen die."""
        return sum(s.type_id is SHIP for s in self.bot.scouting.army_book.values()) if self.on else 0

    def expected(self) -> int:
        """Ships that can be here any moment. Who has sent one sends the next, and that one jumps in the moment it is built."""
        return max(self.known(), int(self.fights > 0))

    @per_step
    def wanted(self) -> int:
        """Stalkers, or as much in Void Rays, that come before everything else. 0: he makes no ships as far as we know."""
        if not self.on or not self.expected() and U.FUSIONCORE not in self.bot.scouting.first_seen:
            return 0
        return stalkers_for(max(self.expected(), 1) + 1)

    @per_step
    def short(self) -> int:
        """How many of these are missing, those on their way counted."""
        army = self.army
        if not self.wanted():
            return 0
        have = sum(WORTH[t] * (army.units().of_type(t).amount + army.pending(t)) for t in (U.STALKER, U.VOIDRAY, U.TEMPEST))
        return max(0, round(self.wanted() - have))

    def void_rays(self) -> int:
        """So many Void Rays the stargates should have made by now."""
        return min(config.SHIP_VOID_RAYS, self.known() + 1) if self.wanted() and not config.FLEET_TEMPESTS else 0

    @per_step
    def fleet(self) -> int:
        """Ships to be ready for. He makes one a minute: with two of three dead the next ones are on their way."""
        self._most = max(self._most, self.known())
        return max(self.known(), min(self._most, config.SHIP_FLEET))

    @per_step
    def tempests(self) -> int:
        """So many Tempests the stargates should have made by now."""
        return tempests_for(self.fleet()) if config.FLEET_TEMPESTS else 0

    def next_building(self, stargates: int, beacons: int) -> U | None:
        """What Tempests still need. stargates, beacons: those we have and those on their way.

        The Fleet Beacon comes with the first ship, more stargates with the second and the third. But first the Stalkers for one ship
        more than he has: a Tempest takes 43 seconds, and the first one flies two minutes after this. With three ships they can't wait."""
        ships = self.fleet()
        if not self.tempests() or ships < 3 and self.short() > 0:
            return None
        if not stargates:
            return U.STARGATE
        if not beacons:
            return U.FLEETBEACON
        return U.STARGATE if stargates < min(ships, config.SHIP_STARGATES) else None

    def ships(self, enemies: Units) -> set[int]:
        """Those of `enemies` that are a matter for this watch."""
        return {e.tag for e in enemies if e.type_id is SHIP} if self.on else set()

    @property
    def raided(self) -> bool:
        """Ships are over our bases, or were a moment ago."""
        return self.bot.time - self._raid_at < 3.0

    def meeting(self) -> Point2 | None:
        """Where new units are of use while ships are here: where the others wait, not next to the ships."""
        return self._meeting if self.raided else None

    # ------------------------------------------------------ the watch --
    def step(self, threats: Units) -> Units:
        """Orders for the watch. Returns the threats that are left for everybody else."""
        from bot.army import Mode

        bot, now = self.bot, self.bot.time
        self.prey, self._raid = frozenset(), []
        halls = bot.townhalls.ready
        if not self.on or not self.expected() or not halls:
            self._dismiss()
            return threats
        far = self._tempests(halls)
        self._raid = [e for e in threats if e.type_id is SHIP]
        ground = [e for e in threats if not e.is_flying]
        busy = "they came with their army" if self._raid and self._with_army(ground) else (
            "the front needs everybody" if self._front_in_need(ground) else "")
        if busy:
            self._busy_until = now + config.SHIP_BUSY
        elif now < self._busy_until:
            busy = self._busy
        if busy != self._busy:
            self._busy = busy
            if self._raid:
                log.info("[%s] ship watch: %d battlecruisers, %s", bot.time_formatted, len(self._raid), busy or "back to them")
        if busy:
            self._dismiss(far.tags)
            return threats
        if self._raid:
            if not self.raided:
                self.fights += 1
                log.info("[%s] ship watch: %d battlecruisers at (%.0f, %.0f)", bot.time_formatted, len(self._raid),
                         *Point2.center([e.position for e in self._raid]))
            self._raid_at = now
        place = self.army.airwatch.waiting_place(halls) or halls.closest_to(bot.start_location).position
        team = self._choose(place, ground, far.tags)
        if not self._raid:
            self._going, self._ring_since, self._target = False, None, None
            for u in team:
                if u.distance_to(place) > LOOSE:
                    u.attack(place)
            return threats
        self._fight(team, place)
        away = self.army.mode is Mode.ATTACK or self.army.strike.attacking
        if away and sum(WORTH[u.type_id] for u in [*team, *far]) < config.SHIP_GO * len(self._raid):
            return threats          # the old rules call those who are out there
        self.prey = frozenset(e.tag for e in self._raid)
        return threats.tags_not_in(self.prey)

    def _with_army(self, ground: list[Unit]) -> bool:
        center = Point2.center([e.position for e in self._raid])
        near = [e for e in ground if e.distance_to(center) < 14]
        return self.army.value(near) > config.SHIP_WITH_ARMY * self.army.value(self._raid)

    def _front_in_need(self, ground: list[Unit]) -> bool:
        """Those who are left without the watch would lose against the ground army at our bases."""
        army = self.army
        front = army.airwatch.front(ground)
        if not front:
            return False
        home = [u for u in army.units() if army.detached.get(u.tag) in (None, "homeguard", ROLE)]
        gone = [u for u in home if u.type_id in WORTH][:stalkers_for(len(self._raid) or self.expected())]
        return army.value(home) - army.value(gone) < front * (config.AIRWATCH_FRONT_RAIDED if self._raid else config.AIRWATCH_FRONT)

    def _dismiss(self, but: Collection[int] = ()) -> None:
        for tag in [t for t, r in self.army.detached.items() if r == ROLE and t not in but]:
            del self.army.detached[tag]
        self._going, self._ring_since, self._target = False, None, None

    def _tempests(self, halls: Units) -> Units:
        """Our Tempests stay at home for his ships, also while everybody else attacks or the front needs them, and go for the closest ones
        together. How they fight is in bot/airsupport.py: from twice as far as a ship shoots, so they need nobody beside them.

        In a replayed match eight of them went over to the army because ground units came along. The army left that fight, and nine ships
        stood over our fourth base for 40 seconds without a shot at them."""
        army, bot = self.army, self.bot
        ours = army.units().filter(lambda u: u.type_id is U.TEMPEST and army.detached.get(u.tag) in (None, ROLE))
        if not ours:
            return ours
        for u in ours:
            army.detached[u.tag] = ROLE
        ships = [e for e in bot.enemy_units if e.type_id is SHIP and halls.closest_distance_to(e) < config.SHIP_TEMPESTS_GO]
        if ships:
            goal = self._came_to = min(ships, key=lambda s: sum(u.distance_to(s) for u in ours)).position
        else:
            goal = self._station(halls)
        fighters = [e for e in bot.enemy_units if e.can_attack or e.type_id is SHIP]

        def control(u: Unit) -> None:
            near = Units([e for e in fighters if u.distance_to(e) < 12], bot)
            if ships or near:
                bot.air.fight(u, ours, near, goal)
            elif u.distance_to(goal) > LOOSE + 2:
                u.attack(goal)

        army._each(ours, control, goal)
        return ours

    def _station(self, halls: Units) -> Point2:
        """Where our Tempests wait: at the base the ships came to last. They are slow: at our natural they waited 70 cells from the base that
        was hit three times in a row, and eight Stalkers were dead when they arrived. Before the first raid where the way to every base is short."""
        if self._came_to is not None:
            return halls.closest_to(self._came_to).position
        return min(halls, key=lambda h: max(h.distance_to(other) for other in halls)).position

    def _choose(self, place: Point2, ground: list[Unit], tempests: Collection[int]) -> Units:
        """Who is in the watch beside the Tempests: while no ship is here enough for those we expect, at most half of our Stalkers. Once they
        are here everybody at home, or enough for them if a ground army is at our bases too."""
        army, raid = self.army, self._raid
        roles = FREE if raid else {None, ROLE}
        around = Point2.center([e.position for e in raid]) if raid else place
        able = sorted((u for u in army.units() if u.type_id in WORTH and u.tag not in tempests and army.detached.get(u.tag) in roles
                       and u.distance_to(around) < config.SHIP_CALL),
                      key=lambda u: u.distance_to(around) - (15.0 if army.detached.get(u.tag) == ROLE else 0.0))
        if not raid:
            needed = stalkers_for(self.expected()) - round(WORTH[U.TEMPEST] * len(tempests))
            most = max(0, min(needed, round(config.SHIP_WATCH_SHARE * len(able))))
        elif army.value(ground) > config.SHIP_GROUND * army.value(raid):
            most = stalkers_for(len(raid))
        else:
            most = len(able)
        chosen = able[:most]
        tags = {u.tag for u in chosen}
        for tag in [t for t, r in army.detached.items() if r == ROLE and t not in tags and t not in tempests]:
            del army.detached[tag]
        self.bot.early.guards -= tags
        for tag in tags:
            army.detached[tag] = ROLE
        return Units(chosen, self.bot)

    # ------------------------------------------------------ the fight --
    def _fight(self, team: Units, place: Point2) -> None:
        now, ships = self.bot.time, self._raid
        gap = {u.tag: min(u.distance_to(s) for s in ships) for u in team}
        there = team.filter(lambda u: gap[u.tag] < config.SHIP_RING + 2)
        self._meeting = there.center if there else place
        if not there:
            self._going, self._ring_since = False, None
        elif self._ring_since is None:
            self._ring_since = now
        whole = sum(s.health / max(s.health_max, 1) for s in ships)
        ours = sum(WORTH[u.type_id] * (u.health + u.shield) / max(u.health_max + u.shield_max, 1) for u in there)
        soon = any(config.SHIP_RING + 2 <= g < config.SHIP_RING + 2 + STALKER_SPEED * config.SHIP_PATIENCE for g in gap.values())
        waited = config.SHIP_PATIENCE if there and not soon else now - (self._ring_since or now)
        was, self._going = self._going, bool(there) and strong_enough(ours, whole, self._going, waited)
        if self._going != was:
            log.info("[%s] ship watch: %s, %.1f of ours against %.1f ships", self.bot.time_formatted,
                     "everybody goes in" if self._going else "back, too few of us", ours, whole)
        if not self._going:
            self.army._each(team, lambda u: self._wait(u, gap[u.tag]), place)
            return
        tags = [s.tag for s in ships]
        chosen = ships[pick([u.position for u in there], [(*s.position, s.health) for s in ships],
                            tags.index(self._target) if self._target in tags else None)]
        self._target = chosen.tag
        blink = self.bot.already_pending_upgrade(UpgradeId.BLINKTECH) == 1
        self.army._each(team, lambda u: self._shoot(u, chosen, team, blink), chosen.position)

    def _wait(self, u: Unit, gap: float) -> None:
        """On a ring around them: closer than that they shoot us one by one."""
        ship = min(self._raid, key=u.distance_to)
        if gap > config.SHIP_RING + 1:
            u.move(ship.position)
        elif gap < config.SHIP_RING - 1.5:
            u.move(self.army._way_out(u, self._raid, 4.0) or u.position.towards(ship.position, -4))
        else:
            u.stop()

    def _shoot(self, u: Unit, ship: Unit, team: Units, blink: bool) -> None:
        army, bot = self.army, self.bot
        if u.type_id is U.VOIDRAY:
            bot.air.fight(u, team, Units(self._raid, bot).closer_than(12, u), ship.position)
            return
        if u.type_id is not U.STALKER:
            u.attack(ship)
            return
        ships = Units(self._raid, bot)
        ready = blink and army.blink_ready(u)
        if (ready and u.shield <= u.shield_max * config.STALKER_BLINK_SHIELD_FRACTION
                and u.health <= u.health_max * config.STALKER_BLINK_HP_FRACTION and ships.closer_than(config.SHIP_REACH + 1.5, u)):
            spot = army._blink_escape(u, ships)
            if spot is not None:
                self._blink(u, spot)
                return
        near = ships.filter(lambda s: u.target_in_range(s))
        if near and loaded(u):
            u.attack(near.find_by_tag(ship.tag) or army._stalker_target(u, near))
            return
        far = u.distance_to(ship) - config.SHIP_REACH
        if far <= 0:
            if u.distance_to(ship) > config.SHIP_REACH - 2:
                u.move(ship.position)       # room for those behind
            return
        if ready and far > 1.5 and u.shield > 0.5 * u.shield_max:
            spot = ship.position.towards(u.position, max(config.SHIP_REACH - 2, u.distance_to(ship) - config.BLINK_RANGE + 0.2))
            if bot.in_pathing_grid(spot) and bot.is_visible(spot):
                self._blink(u, spot)
                u.attack(ship, queue=True)
                return
        u.move(ship.position)

    def _blink(self, u: Unit, spot: Point2) -> None:
        u(AbilityId.EFFECT_BLINK_STALKER, spot)
        self.army._blink_ready[u.tag] = self.bot.time + config.BLINK_COOLDOWN
