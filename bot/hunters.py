"""Phoenix hunting group: phoenixes on top of the two that guard our mineral lines.

- Hunt Medivacs, Ravens, Liberators, Mutalisks and other flyers phoenixes beat, wherever our scouts saw
  them, as long as the anti-air standing next to the target is something the group can take.
- In a fight next to our army: lift siege tanks, immortals, lurkers and casters with Graviton Beam. A
  lifted unit can't shoot, and our stalkers can shoot it.
- Otherwise wait above the army, inside its cover.

The two guards (bot/recon.py) never join: they stay on defence.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from sc2.ids.ability_id import AbilityId
from sc2.ids.buff_id import BuffId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

# What the group goes after, best first.
PREY = {
    U.RAVEN: 10, U.LIBERATORAG: 9, U.LIBERATOR: 9, U.MEDIVAC: 8, U.VIPER: 8, U.BANSHEE: 8, U.ORACLE: 8,
    U.WARPPRISM: 7, U.WARPPRISMPHASING: 7, U.MUTALISK: 6, U.OBSERVER: 3, U.OVERSEER: 3, U.OVERLORDTRANSPORT: 3,
    U.OVERLORD: 1,
}
# What Graviton Beam is worth the energy on. Massive units (colossus, thor, archon, ultralisk) can't be lifted.
LIFT = {
    U.SIEGETANKSIEGED: 10, U.SIEGETANK: 8, U.LURKERMP: 8, U.IMMORTAL: 9, U.DISRUPTOR: 8, U.HIGHTEMPLAR: 7,
    U.INFESTOR: 7, U.GHOST: 6, U.WIDOWMINE: 5, U.CYCLONE: 5, U.QUEEN: 5, U.RAVAGER: 4, U.SENTRY: 3,
}


def rested(health: float, shields: float) -> bool:
    """May they go out (again)? Only shields grow back: three phoenixes that had lost a third of their hull stayed home for good."""
    return health > 0.8 or health > 0.55 and shields > 0.95


def choose_prey(prey: list[tuple[int, float, float]], ours: float) -> int | None:
    """Which target to hunt. prey: (priority, distance, anti-air value next to it). Pure, unit tested.

    Only targets whose cover is worth clearly less than the group; then priority against distance.
    """
    best, best_score = None, None
    for i, (priority, distance, cover) in enumerate(prey):
        if cover > config.HUNT_MAX_COVER * ours:
            continue
        score = priority * 6 - distance * 0.5
        if best_score is None or score > best_score:
            best, best_score = i, score
    return best


class Hunters:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.guard_tags: set[int] = set()
        self.lifts = 0
        self.kills: dict[str, int] = {}
        self._beaming: dict[int, float] = {}
        self._lifted: dict[int, float] = {}
        self._focus: int | None = None
        self._out = False

    # ------------------------------------------------------------ who is who --
    def all_phoenixes(self) -> Units:
        return self.bot.units(U.PHOENIX).filter(lambda u: not u.is_hallucination)

    def guards(self) -> Units:
        """The first config.PHOENIX_GUARDS phoenixes guard, and stay guards while they live."""
        real = self.all_phoenixes()
        self.guard_tags &= real.tags
        for u in real:
            if len(self.guard_tags) >= config.PHOENIX_GUARDS:
                break
            self.guard_tags.add(u.tag)
        return real.tags_in(self.guard_tags)

    def group(self) -> Units:
        self.guards()
        return self.all_phoenixes().tags_not_in(self.guard_tags)

    # ---------------------------------------------------------------- step --
    def step(self) -> None:
        bot = self.bot
        group = self.group()
        now = bot.time
        self._beaming = {t: until for t, until in self._beaming.items() if until > now}
        self._lifted = {t: until for t, until in self._lifted.items() if until > now}
        if not group:
            self._out = False
            return
        # A channelling phoenix must not get any order, or it drops its target.
        free = group.filter(lambda p: p.tag not in self._beaming and not p.has_buff(BuffId.GRAVITONBEAM)
                            and not (p.orders and p.orders[0].ability.exact_id == AbilityId.GRAVITONBEAM_GRAVITONBEAM))
        self._lift(free)
        free = free.tags_not_in(set(self._beaming))
        if not free:
            return
        # Go out with a real group; go home when it is worn down.
        health = sum(p.health + p.shield for p in group) / sum(p.health_max + p.shield_max for p in group)
        shields = sum(p.shield for p in group) / sum(p.shield_max for p in group)
        if group.amount >= config.MIN_PHOENIX_HUNTERS and rested(health, shields):
            self._out = True
        elif group.amount < 2 or health < 0.45:
            self._out = False
        target = self._target(group) if self._out else None
        for p in free:
            self._fly(p, target)

    # ---------------------------------------------------------------- hunt --
    def _anti_air(self, where: Point2, radius: float = 10.0) -> Units:
        return self.bot.enemy_units.filter(
            lambda e: e.can_attack_air and e.distance_to(where) < radius)

    def _cover(self, where: Point2, help_radius: float = 10.0) -> float:
        """Value of what can shoot phoenixes there, less when our own army is fighting next to it."""
        bot = self.bot
        cover = bot.army.value(self._anti_air(where))
        reach = bot.enemy_structures.filter(
            lambda s: s.type_id in {U.MISSILETURRET, U.SPORECRAWLER, U.PHOTONCANNON, U.BUNKER} and s.distance_to(where) < 9)
        ours = bot.army.value(bot.army.units().closer_than(help_radius, where))
        return max(0.0, cover + 200 * reach.amount - ours)

    def _target(self, group: Units) -> Unit | None:
        bot = self.bot
        center = group.center
        prey = bot.enemy_units.filter(
            lambda e: e.type_id in PREY and not e.is_snapshot and not e.is_hallucination and e.can_be_attacked)
        if not prey:
            return None
        ranked = [(PREY[e.type_id] + (3 if e.tag == self._focus else 0), e.distance_to(center), self._cover(e.position))
                  for e in prey]
        i = choose_prey(ranked, bot.army.value(group))
        if i is None:
            self._focus = None
            return None
        if self._focus != prey[i].tag:
            self._focus = prey[i].tag
            log.info("[%s] phoenix hunters: %d on a %s at (%.0f, %.0f)", bot.time_formatted, group.amount,
                     prey[i].type_id.name, prey[i].position.x, prey[i].position.y)
        return prey[i]

    def _fly(self, p: Unit, target: Unit | None) -> None:
        bot = self.bot
        # Phoenixes shoot while moving, so moving next to the target loses no damage.
        lifted = bot.enemy_units.filter(lambda e: e.tag in self._lifted and e.is_flying)
        in_range = (bot.enemy_units.filter(lambda e: e.is_flying and e.type_id in PREY and e.can_be_attacked) + lifted).filter(
            lambda e: p.target_in_range(e))
        hurt = p.health + p.shield < 0.4 * (p.health_max + p.shield_max)
        if p.weapon_cooldown == 0 and in_range and not hurt:
            best = max(in_range, key=lambda e: (e.tag in self._lifted, e == target, -(e.health + e.shield)))
            p.attack(best)
            return
        if target is not None and not hurt:
            p.move(target.position.towards(p.position, 3))
            return
        spot = self._home()
        threats = [t for t in bot.recon.air_threats() if p.distance_to(t[0]) < t[1] + p.radius + 1.0]
        if threats and not hurt and bot.army.in_combat and lifted:
            return  # stay near the lift and keep shooting
        if threats:
            p.move(bot.recon.scout_step(p.position, spot, threats, p.radius, True, True))
        elif p.distance_to(spot) > 3:
            p.move(spot)

    def _home(self) -> Point2:
        """Over the back half of the main army, where the stalkers cover them."""
        bot = self.bot
        army = bot.army.units().tags_not_in(bot.army.detached)
        rally = bot.army.rally_point()
        if not army:
            return rally
        middle = army.closest_to(army.center).position
        return middle.towards(bot.start_location, 3) if middle.distance_to(bot.start_location) > 3 else middle

    # ---------------------------------------------------------------- lift --
    def _lift(self, free: Units) -> None:
        bot = self.bot
        army = bot.army.units()
        # Leave at least one phoenix, or stalkers nearby, to shoot what is lifted.
        for p in free.filter(lambda p: p.energy >= config.GRAVITON_ENERGY and p.health > 40):
            near = bot.enemy_units.filter(
                lambda e: e.type_id in LIFT and not e.is_flying and not e.is_snapshot and not e.is_hallucination
                and e.can_be_attacked and not e.is_burrowed and e.tag not in self._lifted and p.distance_to(e) < config.LIFT_REACH)
            if not near:
                continue
            best = max(near, key=lambda e: (LIFT[e.type_id] - 0.4 * p.distance_to(e)))
            shooters = army.of_type({U.STALKER, U.ARCHON, U.SENTRY}).closer_than(9, best).amount
            others = self.group().tags_not_in(set(self._beaming) | {p.tag}).closer_than(8, best).amount
            # A tank that isn't shooting is worth it even if nobody can reach it yet: that is when our stalkers walk in.
            engaged = best.type_id in {U.SIEGETANK, U.SIEGETANKSIEGED} and army.closer_than(15, best).amount >= 6
            if shooters < 3 and others < 2 and not engaged:
                continue
            # Flying in to lift means hovering still over their army for seconds.
            if self._cover(best.position, 14.0) > config.HUNT_MAX_COVER * bot.army.value(self.group()):
                continue
            p(AbilityId.GRAVITONBEAM_GRAVITONBEAM, best)
            busy = config.GRAVITON_SECONDS + max(0.0, p.distance_to(best) - 4) / 5.9  # flying there first
            self._beaming[p.tag] = bot.time + busy
            self._lifted[best.tag] = bot.time + busy
            self.lifts += 1
            log.info("[%s] phoenix lifts a %s (#%d)", bot.time_formatted, best.type_id.name, self.lifts)

    def on_enemy_destroyed(self, type_id: U, position: Point2) -> None:
        """Rough credit: a flyer or a lifted unit died next to the group."""
        group = self.group()
        if group and (type_id in PREY or type_id in LIFT) and group.closest_distance_to(position) < 8:
            self.kills[type_id.name] = self.kills.get(type_id.name, 0) + 1
