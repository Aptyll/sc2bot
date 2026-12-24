"""How probes fight: all of them reach the enemy, and none stays for the shot that would kill it.

Nine probes attacked one Adept in our mineral line. Four reached it, five stood behind them until it was over. A probe
with an attack order walks around other units, and between nexus and patches there is no room for that. A probe on its
way to mine walks through all units, ours and theirs. So:

- A probe that can't reach its enemy yet is sent to mine at a patch, or home with its minerals, if that walk leads right
  past the enemy. Once there it attacks.
- A probe that the next shots would kill steps out. It keeps away until the raiders are gone, and a fresh one can take
  its place.
- Against a swarm of zerglings that loses: spread over the mineral line, 16 probes killed 2 of 10 fast zerglings and died.
  So they bunch up at one patch, where mining probes stand in each other and minerals cover their back. They hit the weakest
  one in reach, step back into the bunch while the weapon cools down, and hit again. Nobody leaves. That kills 9 of 10.

bot/army.py and bot/rush.py decide which probes fight, and whom.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.unit import Unit

from bot import config

if TYPE_CHECKING:
    from sc2.units import Units

    from bot.main import BulwarkBot

Spot = tuple[float, float]
PATCH: Spot = (1.0, 0.5)          # half the width and height of a mineral field
NEXUS: Spot = (2.4, 2.4)          # and of a nexus
PROBE_LIFE = 40.0
# Their damage hits everyone around them at once: a crowd of probes is what they want.
SPLASH = {
    U.HELLION, U.HELLIONTANK, U.BANELING, U.WIDOWMINE, U.WIDOWMINEBURROWED, U.COLOSSUS, U.ARCHON, U.HIGHTEMPLAR,
    U.DISRUPTOR, U.DISRUPTORPHASED, U.LURKERMP, U.LURKERMPBURROWED, U.ULTRALISK, U.THOR, U.INFESTOR,
}


# ----------------------------------------------------------------- rules --
def walk_until_touching(start: Spot, goal: Spot, half: Spot, radius: float) -> float:
    """How far a unit walks straight towards the middle of a building before it touches it."""
    dx, dy = abs(goal[0] - start[0]), abs(goal[1] - start[1])
    far = math.hypot(dx, dy)
    if far == 0:
        return 0.0
    return max(0.0, (dx - half[0] - radius) * far / dx if dx else 0.0, (dy - half[1] - radius) * far / dy if dy else 0.0)


def walk_into_reach(start: Spot, enemy: Spot, reach: float, goal: Spot, half: Spot, radius: float) -> float:
    """How far a unit walks towards that building until the enemy is in reach. Infinite if it stops or passes before."""
    dx, dy = goal[0] - start[0], goal[1] - start[1]
    far = math.hypot(dx, dy)
    if far == 0:
        return math.inf
    ex, ey = enemy[0] - start[0], enemy[1] - start[1]
    along, aside = (ex * dx + ey * dy) / far, (ex * dy - ey * dx) / far
    if along <= 0 or abs(aside) >= reach:
        return math.inf
    come = max(0.0, along - math.sqrt(reach * reach - aside * aside))
    return come if come <= walk_until_touching(start, goal, half, radius) else math.inf


def away_after(start: Spot, enemy: Spot, goal: Spot, half: Spot, radius: float, walk: float) -> float:
    """How far from that enemy a unit is after walking this far towards a building."""
    dx, dy = goal[0] - start[0], goal[1] - start[1]
    far = math.hypot(dx, dy) or 1.0
    k = min(walk, walk_until_touching(start, goal, half, radius)) / far
    return math.hypot(start[0] + dx * k - enemy[0], start[1] + dy * k - enemy[1])


# ------------------------------------------------------------------- bot --
def is_swarm(foes: Iterable[Unit]) -> bool:
    """So many zerglings or zealots that the probes have to stay together."""
    return sum(u.ground_range < 2 for u in foes) >= config.SWARM_FROM


def middle(fields: Units) -> Unit:
    """The mineral field in the middle of a line: its neighbours cover the back of whoever stands there."""
    x, y = (sum(f.position[i] for f in fields) / len(fields) for i in (0, 1))
    return min(fields, key=lambda f: math.dist(f.position, (x, y)))


def gap(w: Unit, foe: Unit) -> float:
    """Room between the edges of two units.

    From their positions: the distance python-sc2 keeps for two units is only right while both are in sight. With an enemy we
    remember it is that of another unit, or an error, which happened in a practice rush and stopped the army for a step."""
    return w.distance_to(foe.position) - w.radius - foe.radius


@dataclass
class Bunch:
    """Probes that fight a swarm together."""
    patch: int                    # the mineral field where they meet
    last: float                   # the last time they got orders
    near: float | None = None     # since when one of the swarm is close
    met: bool = False             # the swarm is here


class ProbeFight:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.bunch: Bunch | None = None
        self.resting: dict[int, float] = {}       # hurt probes that stepped out, and when
        self.stepped_out = 0                      # for the log
        self._raiders: set[int] = set()
        self._hits: dict[U, float] = {}           # what one shot of theirs takes from a probe

    def attack(self, probes: Iterable[Unit], foes: Iterable[Unit], swarm: bool = False) -> None:
        """Everyone goes for the closest enemy, through the others if they are in the way. (Those in reach picking the
        weakest one instead changed nothing: 36 practice fights.) swarm: they stay in one bunch instead."""
        probes, foes = list(probes), list(foes)
        if not foes or not probes or swarm and self._bunch_up(probes, foes):
            return
        # On top of each other they would all be hit at once by a Baneling.
        crowd = config.PROBE_FIGHT and not any(e.type_id in SPLASH for e in foes)
        patches = self.bot.mineral_field.closer_than(config.PROBE_FIGHT_LOOK, foes[0]) if crowd else []
        for w in probes:
            foe = min(foes, key=lambda e: gap(w, e))
            if not patches or gap(w, foe) <= config.PROBE_FIGHT_REACH or not self._through(w, foe, patches):
                w.attack(foe)

    def _bunch_up(self, probes: list[Unit], foes: list[Unit]) -> bool:
        """Meet at a patch, hit, step back into the others, hit again. False: this is no place or no enemy for that."""
        bot, now = self.bot, self.bot.time
        halls = bot.townhalls
        fields = bot.mineral_field.closer_than(10, halls.closest_to(probes[0])) if halls else []
        if not config.PROBE_BUNCH or not fields or any(e.type_id in SPLASH for e in foes):
            return False
        if self.bunch is None or now - self.bunch.last > config.BUNCH_OVER:
            self.bunch = Bunch(middle(fields).tag, now)
        bunch, patch = self.bunch, fields.find_by_tag(self.bunch.patch)
        if patch is None or bunch.met and min(e.distance_to(patch) for e in foes) > config.BUNCH_LEASH:
            patch = fields.closest_to(min(foes, key=lambda e: gap(probes[0], e)).position)      # the fight is somewhere else
            bunch.patch = patch.tag
        bunch.last = now
        if not bunch.met:
            gaps = [min(gap(w, e) for e in foes) for w in probes]
            if bunch.near is None and min(gaps) < config.BUNCH_NEAR:
                bunch.near = now
            bunch.met = (sum(g < config.BUNCH_TOUCH for g in gaps) >= min(config.BUNCH_FIRST, len(probes))
                         or bunch.near is not None and now - bunch.near > config.BUNCH_WAIT)
        around = bot.mineral_field.closer_than(config.PROBE_FIGHT_LOOK, foes[0].position)
        for w in probes:
            if not bunch.met or w.weapon_cooldown > config.BUNCH_BACK:
                if w.order_target != patch.tag:
                    w.gather(patch)
                continue
            reach = [e for e in foes if gap(w, e) <= config.PROBE_FIGHT_REACH]
            foe = min(reach, key=lambda e: (e.health + e.shield, e.tag)) if reach else min(foes, key=lambda e: gap(w, e))
            if reach or not around or not self._through(w, foe, around):
                w.attack(foe)
        return True

    def _through(self, w: Unit, foe: Unit, patches: Iterable[Unit]) -> bool:
        """Orders the probe to walk past that enemy on its way to work. False if no such way leads there."""
        reach = w.radius + foe.radius + config.PROBE_FIGHT_REACH
        walk, patch = min(((walk_into_reach(w.position, foe.position, reach, m.position, PATCH, w.radius), m) for m in patches),
                          key=lambda k: k[0])
        home = self._home_with_cargo(w)
        if home is not None and walk_into_reach(w.position, foe.position, reach, home.position, NEXUS, w.radius) < walk:
            w(AbilityId.HARVEST_RETURN)
            return True
        if walk == math.inf:
            return False
        w.gather(patch)
        return True

    def _home_with_cargo(self, w: Unit) -> Unit | None:
        """The nexus this probe would bring its minerals to."""
        halls = self.bot.townhalls.ready if w.is_carrying_resource else None
        return halls.closest_to(w) if halls else None

    # ------------------------------------------------------------- the hurt --
    def in_danger(self, w: Unit, foes: Iterable[Unit]) -> bool:
        """Would the next shots kill it? Never true for a probe that is hardly hurt: against two Adepts nobody would fight."""
        left = w.health + w.shield
        if left <= config.PROBE_FIGHT_HURT:
            return True
        if not config.PROBE_FIGHT or left > config.PROBE_FIGHT_FRESH * PROBE_LIFE:
            return False
        return left <= sum(self._hit(e, w) for e in foes if gap(w, e) < e.ground_range + 1.5)

    def _hit(self, foe: Unit, w: Unit) -> float:
        if foe.type_id not in self._hits:
            damage = foe.calculate_damage_vs_target(w)[0]
            if not damage:
                return 0.0      # python-sc2 says so for a zealot that is still warping in: not to be remembered for the others
            self._hits[foe.type_id] = damage
        return self._hits[foe.type_id]

    def step_out(self, w: Unit, foes: Iterable[Unit]) -> None:
        """This probe leaves the fight. It stays reserved, or the economy would send it back to the patch next to them."""
        self.stepped_out += 1
        self.resting[w.tag] = self.bot.time
        self.bot.reserved_workers.add(w.tag)
        self._raiders = {e.tag for e in foes}
        self._keep_away(w, list(foes))

    def look_after_the_hurt(self) -> None:
        """Every step: those that stepped out keep away, until the raiders are gone."""
        if not self.resting:
            return
        bot = self.bot
        foes = list(bot.enemy_units.tags_in(self._raiders))
        for tag, since in list(self.resting.items()):
            w = bot.workers.find_by_tag(tag)
            if w is not None and foes and bot.time - since < config.PROBE_FIGHT_REST:
                self._keep_away(w, foes)
                continue
            del self.resting[tag]
            bot.reserved_workers.discard(tag)
            if w is not None:
                w.stop()

    def _keep_away(self, w: Unit, foes: list[Unit]) -> None:
        foe = min(foes, key=lambda e: gap(w, e) - e.ground_range)
        patches = self.bot.mineral_field.closer_than(config.PROBE_FIGHT_LOOK, w)
        if not patches:
            w.move(w.position.towards(foe, -4))
            return

        def leads(goal: Spot, half: Spot) -> float:
            return away_after(w.position, foe.position, goal, half, w.radius, 4.0)

        if gap(w, foe) < foe.ground_range + 2.0:
            patch = max(patches, key=lambda m: leads(m.position, PATCH))
            home = self._home_with_cargo(w)
            if home is not None and leads(home.position, NEXUS) > leads(patch.position, PATCH):
                w(AbilityId.HARVEST_RETURN)
                return
        else:
            patch = max(patches, key=lambda m: m.distance_to(foe))
        if w.order_target != patch.tag:
            w.gather(patch)
