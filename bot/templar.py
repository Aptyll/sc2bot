"""High Templar and Archons.

Templar walk behind the army. Each looks for the spot where a Psionic Storm destroys the most enemy
value, minus what it would do to our own units, and casts when that is worth the energy. Storms don't
stack, so units already standing in one don't count. A templar without the energy for another storm
backs off to recharge; two of them in danger, or with gas to spare, merge into an Archon.

Storm's numbers change with patches (80 damage over 3 s in the old test client, 110 over 6 s live,
radius 1.5 against 2), so range and radius are read from the running game.
"""

from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING

from s2clientprotocol import raw_pb2 as raw_pb
from s2clientprotocol import sc2api_pb2 as sc_pb

from sc2.ids.ability_id import AbilityId
from sc2.ids.effect_id import EffectId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId as Up
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

# Casters worth draining, when they hold enough energy.
FEEDBACK_TARGETS = {
    U.RAVEN, U.MEDIVAC, U.GHOST, U.BANSHEE, U.HIGHTEMPLAR, U.SENTRY, U.ORACLE, U.VIPER, U.INFESTOR, U.QUEEN,
}


def storm_gain(center: tuple[float, float], enemies: list[tuple], friends: list[tuple], radius: float,
               damage: float) -> float:
    """Resources destroyed by a storm at `center`, minus our own (weighted up). Pure, unit tested.

    enemies/friends: (x, y, unit radius, hp + shields now, max hp + shields, cost).
    """
    def hit(units: list[tuple]) -> float:
        total = 0.0
        for x, y, r, hp, hp_max, cost in units:
            if math.hypot(x - center[0], y - center[1]) <= radius + r * 0.5 and hp_max > 0:
                total += cost * min(damage, hp) / hp_max
        return total

    return hit(enemies) - config.STORM_FRIENDLY_WEIGHT * hit(friends)


def best_storm(origin: tuple[float, float], reach: float, enemies: list[tuple], friends: list[tuple],
               radius: float, damage: float) -> tuple[tuple[float, float], float] | None:
    """Best (spot, gain) within `reach` of a templar. Tries every enemy and the middle of close pairs."""
    near = [e for e in enemies if math.hypot(e[0] - origin[0], e[1] - origin[1]) <= reach + radius]
    spots = [(e[0], e[1]) for e in near]
    for i, a in enumerate(near[:40]):
        for b in near[i + 1:40]:
            if math.hypot(a[0] - b[0], a[1] - b[1]) < 2 * radius:
                spots.append(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
    friends = [f for f in friends if math.hypot(f[0] - origin[0], f[1] - origin[1]) <= reach + 2 * radius]
    best = None
    for s in spots:
        if math.hypot(s[0] - origin[0], s[1] - origin[1]) > reach:
            continue
        gain = storm_gain(s, near, friends, radius, damage)
        if best is None or gain > best[1]:
            best = (s, gain)
    return best


class TemplarControl:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.storms = 0
        self.feedbacks = 0
        self.merges = 0
        self._recent: list[tuple[float, float, float]] = []   # x, y, until: storms ordered but maybe not visible yet
        self._cast_until: dict[int, float] = {}               # templar busy casting
        self._merging: dict[int, float] = {}
        self._friends: list[tuple] = []
        self._enemies: list[tuple] = []
        self._loop = -1
        self._range = 8.0
        self._radius = 1.5
        self._loaded = False

    # -------------------------------------------------------------- numbers --
    async def load_numbers(self) -> None:
        """Ask the game for storm's range and radius once. python-sc2 does not keep effect data."""
        bot = self.bot
        self._range = 8.0
        ability = bot.game_data.abilities.get(AbilityId.PSISTORM_PSISTORM.value)
        if ability is not None and ability._proto.cast_range:
            self._range = float(ability._proto.cast_range)
        reply = await bot.client._execute(data=sc_pb.RequestData(effect_id=True))
        for e in reply.data.effects:
            if e.effect_id == EffectId.PSISTORMPERSISTENT.value and e.radius:
                self._radius = float(e.radius)
        log.info("storm: range %.1f, radius %.1f", self._range, self._radius)

    def storm_ready(self) -> bool:
        return Up.PSISTORMTECH in self.bot.state.upgrades

    # ------------------------------------------------------------ snapshots --
    def _tuple(self, u: Unit) -> tuple:
        cost = self.bot.calculate_unit_value(u.type_id)
        return (u.position.x, u.position.y, u.radius, u.health + u.shield, u.health_max + u.shield_max,
                cost.minerals + cost.vespene)

    def _refresh(self) -> None:
        """Once per step: who can be hit, leaving out whoever already stands in a storm."""
        bot = self.bot
        if self._loop == bot.state.game_loop:
            return
        self._loop = bot.state.game_loop
        now = bot.time
        self._recent = [s for s in self._recent if s[2] > now]
        active = [(s[0], s[1]) for s in self._recent]
        for e in bot.state.effects:
            if e.id == EffectId.PSISTORMPERSISTENT:
                active += [(p.x, p.y) for p in e.positions]
        def free(t: tuple) -> bool:
            return all(math.hypot(t[0] - x, t[1] - y) > self._radius + 0.3 for x, y in active)
        enemies = bot.enemy_units.filter(
            lambda u: not u.is_snapshot and not u.is_hallucination and u.can_be_attacked and u.type_id not in config.STORM_IGNORE)
        self._enemies = [t for t in map(self._tuple, enemies) if free(t)]
        self._friends = [self._tuple(u) for u in bot.units if not u.is_hallucination]

    # -------------------------------------------------------------- control --
    def templar(self, u: Unit, army: Units, near: Units, target: Point2) -> None:
        bot = self.bot
        now = bot.time
        self._refresh()
        if now < self._cast_until.get(u.tag, 0) or now < self._merging.get(u.tag, 0):
            return
        if near and self.storm_ready() and u.energy >= config.STORM_ENERGY:
            # A templar about to die casts whatever it can: the energy dies with it.
            dying = u.health + u.shield < 0.5 * (u.health_max + u.shield_max)
            floor = config.STORM_MIN_GAIN * (0.5 if dying else 1.0)
            found = best_storm((u.position.x, u.position.y), self._range, self._enemies, self._friends,
                               self._radius, config.STORM_DAMAGE)
            if found is not None and found[1] >= floor:
                spot, gain = found
                u(AbilityId.PSISTORM_PSISTORM, Point2(spot))
                self.storms += 1
                self._recent.append((spot[0], spot[1], now + 1.0))
                self._cast_until[u.tag] = now + 0.5
                self._enemies = [e for e in self._enemies
                                 if math.hypot(e[0] - spot[0], e[1] - spot[1]) > self._radius + 0.3]
                log.info("[%s] storm #%d worth %.0f", bot.time_formatted, self.storms, gain)
                return
        if near and self._feedback(u, near):
            return
        if near and u.energy < config.STORM_ENERGY and near.closest_distance_to(u) < 10:
            # No storm left: get out of reach and recharge.
            u.move(u.position.towards(near.closest_to(u).position, -5))
            return
        self._stay_behind(u, army, near, target)

    def _feedback(self, u: Unit, near: Units) -> bool:
        # Storm first: feedback only with energy to spare, or when storm is not researched yet.
        spare = config.FEEDBACK_ENERGY + (config.STORM_ENERGY if self.storm_ready() else 0)
        if u.energy < spare:
            return False
        targets = near.filter(lambda e: e.type_id in FEEDBACK_TARGETS and e.energy >= 75 and u.distance_to(e) < 10)
        if not targets:
            return False
        u(AbilityId.FEEDBACK_FEEDBACK, max(targets, key=lambda e: e.energy))
        self.feedbacks += 1
        self._cast_until[u.tag] = self.bot.time + 0.5
        return True

    def _stay_behind(self, u: Unit, army: Units, near: Units, target: Point2) -> None:
        fighters = army.exclude_type({U.HIGHTEMPLAR, U.SENTRY})
        if not fighters:
            u.move(self.bot.army.rally_point())
            return
        if near:
            front = fighters.closest_to(near.closest_to(u))
            u.move(front.position.towards(near.center, -config.TEMPLAR_BEHIND))
            return
        # Marching: follow the middle of the group, never lead it.
        middle = fighters.closest_to(fighters.center)
        spot = middle.position.towards(target, -2) if middle.distance_to(target) > 2 else middle.position
        if u.distance_to(spot) > 1.5:
            u.move(spot)

    # -------------------------------------------------------------- archons --
    async def merge(self) -> None:
        """Templar without a storm left become Archons, two by two, when that is worth the gas."""
        bot = self.bot
        now = bot.time
        if not self._loaded:
            self._loaded = True
            await self.load_numbers()
        self._merging = {t: until for t, until in self._merging.items() if until > now}
        ready = bot.units(U.HIGHTEMPLAR).ready.filter(
            lambda u: not u.is_hallucination and u.tag not in self._merging and now >= self._cast_until.get(u.tag, 0))
        if bot.pvp is not None:
            # Against Protoss templar are only bought to become archons. One at home and one with a strike don't walk
            # across the map to each other.
            away = [u for u in ready if bot.army.detached.get(u.tag) == "strike"]
            for pool in (away, [u for u in ready if u not in away]):
                while len(pool) >= 2:
                    a = pool.pop(0)
                    b = min(pool, key=lambda o: o.distance_to(a))
                    pool.remove(b)
                    await self._order_merge(a, b)
            return
        fighting = bot.army.in_combat
        limit = config.MAX_TEMPLAR
        spent = ready.filter(lambda u: u.energy < (config.TEMPLAR_FIGHT_ENERGY if fighting else config.TEMPLAR_KEEP_ENERGY))
        # Before storm is done templar are saving up energy for it.
        if not self.storm_ready():
            spent = spent.filter(lambda u: False) if not fighting else spent
        # An archon costs the 300 gas of two new templar, and gas is what we run out of. A spent templar has its
        # next storm in about 90 s, so it recharges behind the army, unless gas is plentiful or it is about to die.
        if bot.vespene < config.ARCHON_FLOAT_GAS:
            enemies = bot.army.enemy_fighters()
            spent = spent.filter(lambda u: bool(enemies.closer_than(config.ARCHON_DANGER, u)))
        extra = ready.amount - limit
        pool = list(spent)
        if extra > 0:
            pool += sorted((u for u in ready if u not in spent), key=lambda u: u.energy)[:extra]
        while len(pool) >= 2:
            a = pool.pop(0)
            b = min(pool, key=lambda o: o.distance_to(a))
            if a.distance_to(b) > 12:
                continue
            pool.remove(b)
            await self._order_merge(a, b)

    async def _order_merge(self, a: Unit, b: Unit) -> None:
        # One command naming both units: python-sc2's per-unit orders can't express a merge.
        command = raw_pb.ActionRawUnitCommand(ability_id=AbilityId.MORPH_ARCHON.value, unit_tags=[a.tag, b.tag])
        action = sc_pb.Action(action_raw=raw_pb.ActionRaw(unit_command=command))
        await self.bot.client._execute(action=sc_pb.RequestAction(actions=[action]))
        self.merges += 1
        until = self.bot.time + 6
        self._merging[a.tag] = self._merging[b.tag] = until
        log.info("[%s] two templar merge into an archon (#%d)", self.bot.time_formatted, self.merges)

    def busy(self, u: Unit) -> bool:
        return self.bot.time < self._merging.get(u.tag, 0)
