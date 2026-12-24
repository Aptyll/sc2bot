"""How a group of stalkers takes a fight: gather first, blink onto siege tanks, optionally spread wide.

Noah saw it in a ladder game (Voltron, 12:45): 27 stalkers met a Terran army in a clump, one in five had a
target in range and they fired a quarter of the shots they could have. tools/fight_report.py measures that
in a replay, tools/micro_arena.py in staged fights.

`Engage.plan` runs once per step, before the single units act, and works out:

- **Gathering**: on an attack, the first to arrive wait out of reach until most of the army is there.
- **Dives**: when we are clearly stronger, groups of stalkers blink next to siege tanks and other
  long-range units. One stalker alone never goes.
- **Slots and forming** (config.CONCAVE, off): a place for every stalker on an arc around the enemy, so the
  ones at the back walk to the flanks, taken up before contact.

Tried and dropped: stepping forward while reloading to make room, and not stepping back from marines. More
stalkers fired (about 70-90% of possible shots instead of a quarter), but in 16 full games against Terran it
traded 0.46 against 1.58 without it (before seeded tests, so a rough number): stalkers lose close fights
with marauders and tanks.

bot/army.py (`_stalker`) asks for the result and still decides about each shot and each escape.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.combat import strength_ratio

if TYPE_CHECKING:
    from bot.army import Army

# Slow or stationary, long range, weak up close: worth a blink.
DIVE_TARGETS = {U.SIEGETANKSIEGED, U.SIEGETANK, U.COLOSSUS, U.DISRUPTOR, U.LURKERMPBURROWED}
# Outranges us so far that waiting in front of it to form up only costs units.
SIEGE = {U.SIEGETANKSIEGED, U.COLOSSUS, U.LURKERMPBURROWED, U.BROODLORD, U.TEMPEST}


class Engage:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self.slots: dict[int, Point2] = {}
        self.forming = False
        self.dives: dict[int, int] = {}      # stalker tag -> tag of the unit it blinks to
        self.gather: Point2 | None = None    # attacking, but most of us are still on the way: wait here
        self._gather_since = -99.0
        self._forming_since = -99.0
        self._last_contact = -99.0
        self.dive_count = 0

    def plan(self, units: Units, enemies: Units, target: Point2, blink: bool) -> None:
        was_forming = self.forming
        self.slots, self.dives, self.gather, self.forming = {}, {}, None, False
        stalkers = units.of_type(U.STALKER)
        if stalkers.amount < config.ENGAGE_MIN_STALKERS or not enemies:
            return
        foes = enemies.closer_than(config.ENGAGE_DISTANCE, stalkers.closest_to(enemies.center))
        if not foes:
            return
        center = foes.center
        # Only when the army was sent at them. Falling back to a battery or the rally point stays a fall back.
        if self.army.value(foes) < config.ENGAGE_MIN_VALUE or center.distance_to(target) > config.ENGAGE_DISTANCE + 4:
            return
        group = stalkers.closer_than(config.ENGAGE_DISTANCE + 6, center)
        if config.ENGAGE_GATHER:
            self.gather = self._gather_point(stalkers, group, center)
        if self.gather is not None or group.amount < config.ENGAGE_MIN_STALKERS:
            return
        if config.CONCAVE:
            self._spread(group, foes, was_forming)
        if config.DIVES and blink:
            ours = list(units.closer_than(config.ENGAGE_DISTANCE + 6, center))
            ratio = strength_ratio(self.army._side(ours, foes), self.army._side(list(foes), ours))
            if ratio >= config.DIVE_RATIO:
                self._plan_dives(group, foes)

    def _spread(self, group: Units, foes: Units, was_forming: bool) -> None:
        bot = self.bot
        center = foes.center
        contact = (min(foes.closest_distance_to(s) for s in group) < 7.5
                   or any(s.target_in_range(e) for s in group for e in foes))
        if contact:
            self._last_contact = bot.time
        self.forming = self._form(foes, contact, was_forming)
        ground = foes.filter(lambda e: not e.is_flying) or foes
        spread = min(6.0, sum(e.distance_to(center) for e in ground) / ground.amount)
        radius = spread + config.CONCAVE_RADIUS + (4.5 if self.forming else 0.0)
        ordered = sort_by_angle([(s.tag, s.position) for s in group], center, group.center)
        points = arc_points(center, group.center, len(ordered), radius)
        height = bot.get_terrain_height(group.center)
        for (tag, _), p in zip(ordered, points):
            if bot.in_map_bounds(p) and bot.in_pathing_grid(p) and abs(bot.get_terrain_height(p) - height) < 1.0:
                self.slots[tag] = p

    def _gather_point(self, stalkers: Units, group: Units, center: Point2) -> Point2 | None:
        """Attacking in a long column feeds the enemy one handful at a time (lost 6,000 resources that way at
        9:15 in a test game). Hold the head of the column outside siege range until the rest is there."""
        bot = self.bot
        if not self.army.attacking() or group.amount >= config.ENGAGE_GATHER_SHARE * stalkers.amount:
            return None
        if bot.time - self._gather_since > config.ENGAGE_GATHER_SECONDS:
            if bot.time - self._gather_since < 25:
                return None  # waited long enough a moment ago: fight with what is here
            self._gather_since = bot.time
        rest = stalkers.tags_not_in(group.tags)
        return center.towards(rest.center, config.ENGAGE_GATHER_DISTANCE)

    def _form(self, foes: Units, contact: bool, was_forming: bool) -> bool:
        """Take the shape first, but only before contact, not under siege fire, and not for long."""
        now = self.bot.time
        if contact or now - self._last_contact < 6 or foes.of_type(SIEGE):
            return False
        if not was_forming:
            if now - self._forming_since < 15:
                return False  # formed up a moment ago: go
            self._forming_since = now
        return now - self._forming_since < config.FORMING_SECONDS

    def _plan_dives(self, group: Units, foes: Units) -> None:
        ready = [s for s in group
                 if self.army.blink_ready(s) and s.shield >= 0.5 * s.shield_max]
        for prey in foes.of_type(DIVE_TARGETS):
            near = sorted((s for s in ready if 6.5 < s.distance_to(prey) < config.BLINK_RANGE + 6),
                          key=lambda s: s.distance_to(prey))[: config.DIVE_GROUP]
            if len(near) < config.DIVE_MIN_GROUP:
                continue
            for s in near:
                self.dives[s.tag] = prey.tag
                ready.remove(s)

    def dive(self, units: Units, enemies: Units, blink: bool) -> None:
        """Charging (bot/judge.py): blink onto siege units without asking again whether we are strong enough."""
        stalkers = units.of_type(U.STALKER)
        if blink and config.DIVES and enemies and stalkers and not self.dives:
            self._plan_dives(stalkers, enemies)

    def dive_spot(self, u: Unit, prey: Unit) -> Point2 | None:
        """Where to blink: right next to the target, where a sieged tank cannot shoot (minimum range 2).

        Only to ground we see: the game shows a tank that shoots from the dark, but refuses a blink to it.
        """
        for close in (1.8, 3.0, 4.5):
            p = prey.position.towards(u.position, close)
            if self.bot.in_pathing_grid(p) and self.bot.is_visible(p):
                return p
        return None


def sort_by_angle(units: list[tuple[int, Point2]], center: Point2, toward: Point2) -> list[tuple[int, Point2]]:
    """Units ordered around `center`, so that handing out slots in this order makes nobody cross over."""
    base = math.atan2(toward.y - center.y, toward.x - center.x)

    def angle(p: Point2) -> float:
        a = math.atan2(p.y - center.y, p.x - center.x) - base
        return (a + math.pi) % (2 * math.pi) - math.pi

    return sorted(units, key=lambda row: angle(row[1]))


def arc_points(center: Point2, toward: Point2, n: int, radius: float) -> list[Point2]:
    """n points on an arc around `center`, facing `toward`, from one flank to the other.

    Wider for bigger groups, up to config.CONCAVE_MAX_ANGLE each side; past that they stand in a second
    row, in the gaps of the first.
    """
    base = math.atan2(toward.y - center.y, toward.x - center.x)
    limit = math.radians(config.CONCAVE_MAX_ANGLE)
    half = min(limit, (n - 1) / 2 * config.CONCAVE_SPACING / radius) if n > 1 else 0.0
    row = max(1, int(2 * half * radius / config.CONCAVE_SPACING + 1e-6) + 1)
    rows = math.ceil(n / row)
    out = []
    for i in range(n):
        a = base + (-half + 2 * half * i / (n - 1) if n > 1 else 0.0)
        r = radius + (i % rows) * config.CONCAVE_SPACING
        out.append(Point2((center.x + r * math.cos(a), center.y + r * math.sin(a))))
    return out
