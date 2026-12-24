"""Worker management: patch assignment, gas, and speed mining.

Every probe gets its own mineral patch (2 per patch, closest patches first) or
gas (3 per assimilator). Each step, probes that are mining get their order
checked, and speed mining replaces the end of each trip with a precise move
plus a queued harvest order. That is where the bot's "worker APM" goes: a few
hundred extra commands a minute that a human would never bother with.

Probes in `bot.reserved_workers` (scouts, builders on long trips, prism
transfers, worker defense) are left alone until released.
"""

from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING

from sc2.ids.ability_id import AbilityId
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.geometry import (
    SpeedMineStep,
    mineral_move_target,
    nexus_return_point,
    speed_mine_step,
    townhall_move_target,
)
from bot.parts import part

if TYPE_CHECKING:
    from bot.main import BulwarkBot

GATHER = AbilityId.HARVEST_GATHER
RETURN = AbilityId.HARVEST_RETURN
HARVEST = {GATHER, RETURN}
MOVE = AbilityId.MOVE
# Since patch 5.0.14 a worker that put up a gas building waits beside it until it is finished (21 s for ours), and the game counts
# that as an order. python-sc2 knows it by the number it had then; in the live game of today it has another one, which reads as
# NULL_NULL (bot/compat.py). For us such a probe has nothing to do. The version on the ladder doesn't know this order.
WAITS_FOR_GAS = {AbilityId.NULL_NULL, AbilityId.WORKERSTOPIDLEABILITYVESPENE_GATHER}


def order_id(unit: Unit, index: int = 0) -> AbilityId | None:
    if len(unit.orders) <= index:
        return None
    return unit.orders[index].ability.id


class Economy:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.patch_of: dict[int, int] = {}     # worker tag -> mineral field tag
        self.gas_of: dict[int, int] = {}       # worker tag -> assimilator tag
        self.speed_mining = True
        self.unsafe_bases: set[int] = set()    # nexus tags the army is not holding: probes work elsewhere
        self.closed: set[int] = set()          # nexus tags whose mineral line is being shot up (bot/probe_safety.py)
        self.raided: set[int] = set()          # nexus tags with a weak raider: the probes stay, nobody new goes there
        self.under_guns: set[int] = set()      # mineral fields and geysers in the reach of their cannons (bot/cannon_nest.py)
        self.refill_gas_until = 0.0            # probes that ran away were taken off gas: fill the geysers up again
        self.gas_workers_wanted = config.WORKERS_PER_GAS
        self.speed_mine_commands = 0           # for measuring "worker APM"

        # per-step caches
        self._base_of_patch: dict[int, Unit] = {}
        self._minerals: dict[int, Unit] = {}
        self._points: dict[int, tuple[Point2, Point2]] = {}
        self._target_cache: dict[tuple[int, int], tuple[Point2, Point2]] = {}

    # -------------------------------------------------------------- queries --
    def on_unit_destroyed(self, tag: int) -> None:
        self.patch_of.pop(tag, None)
        self.gas_of.pop(tag, None)

    def base_patches(self) -> dict[int, list[Unit]]:
        """Nexus tag -> its mineral fields."""
        out: dict[int, list[Unit]] = defaultdict(list)
        for tag, nexus in self._base_of_patch.items():
            out[nexus.tag].append(self._minerals[tag])
        return out

    def workers_at_base(self, nexus_tag: int) -> list[int]:
        return [w for w, p in self.patch_of.items() if p in self._base_of_patch and self._base_of_patch[p].tag == nexus_tag]

    def mineral_slots_free(self) -> int:
        counts = self._patch_counts()
        free = sum(max(0, config.WORKERS_PER_PATCH - counts.get(t, 0)) for t in self._base_of_patch)
        return free + 8 * config.WORKERS_PER_PATCH * len(self.closed)    # they are coming back

    def base_of(self, patch_tag: int) -> int | None:
        nexus = self._base_of_patch.get(patch_tag)
        return None if nexus is None else nexus.tag

    def patches_open(self) -> dict[int, int]:
        """Mineral field tag -> nexus tag, without the lines that are closed because of a raid."""
        return {p: n.tag for p, n in self._base_of_patch.items() if n.tag not in self.closed}

    def patches_at(self, nexus_tag: int) -> int:
        return sum(1 for n in self._base_of_patch.values() if n.tag == nexus_tag)

    def patch_position(self, patch_tag: int) -> Point2:
        return self._minerals[patch_tag].position

    def send(self, w: Unit, patch_tag: int) -> None:
        """This probe mines at another patch from now on."""
        self.gas_of.pop(w.tag, None)
        self.patch_of[w.tag] = patch_tag

    def workers_total(self) -> int:
        """All our probes. The game hides the ones inside an assimilator, about one per geyser."""
        bot = self.bot
        return max(bot.workers.amount, int(bot.supply_workers)) if config.COUNT_ALL_PROBES else bot.workers.amount

    def running_dry(self) -> bool:
        """Our mineral probes will not have enough patches by the time another nexus is up."""
        lasting = sum(config.WORKERS_PER_PATCH for t in self._base_of_patch
                      if self._minerals[t].mineral_contents > config.PATCH_NEARLY_DRY)
        lasting += 8 * config.WORKERS_PER_PATCH * len(self.closed)    # a raid: the probes go back there
        return len(self.patch_of) > lasting

    def pick_worker(self, near: Point2) -> Unit | None:
        """A mineral probe that is not carrying anything, closest to `near` on foot.

        Used for builders and scouts. Probes on gas or holding minerals are skipped. None if raiders stand on the way.
        """
        candidates = self.bot.workers.filter(
            lambda w: w.tag in self.patch_of
            and w.tag not in self.bot.reserved_workers
            and not w.is_carrying_resource
            and order_id(w) in (GATHER, None)
        )
        if not candidates:
            candidates = self.bot.workers.filter(lambda w: w.tag not in self.bot.reserved_workers)
        homes = {w.tag: self.base_of(self.patch_of[w.tag]) if w.tag in self.patch_of else None for w in candidates}
        detour = {None: 0.0}
        for base in set(homes.values()) - {None}:
            detour[base] = self.bot.safety.detour(near, base) if config.BUILDERS_ON_FOOT else 0.0
        tried: set[int | None] = set()
        for w in sorted(candidates, key=lambda w: w.distance_to(near) + detour[homes[w.tag]]):
            base = homes[w.tag]
            if base not in tried and self.bot.safety.can_build(w.position, near):
                return w
            tried.add(base)      # the others there have the same way
        return None

    def ideal_worker_count(self) -> int:
        bot = self.bot
        ideal = sum(th.ideal_harvesters for th in bot.townhalls.ready)
        ideal += sum(self.gas_workers_wanted for g in bot.gas_buildings if g.vespene_contents > 0)
        pending_bases = bot.townhalls.not_ready.amount
        ideal += pending_bases * 16 + config.EXTRA_WORKERS_AHEAD
        return min(config.MAX_WORKERS, ideal)

    # ----------------------------------------------------------------- step --
    def step(self) -> None:
        bot = self.bot
        nexuses = bot.townhalls.ready
        away = self.unsafe_bases | self.closed
        safe = nexuses.tags_not_in(away)
        nexuses = safe or nexuses
        self._minerals = {m.tag: m for m in bot.mineral_field}
        self._base_of_patch = {}
        for m in bot.mineral_field:
            if not nexuses:
                break
            n = nexuses.closest_to(m)
            if n.distance_to(m) < 10 and m.tag not in self.under_guns:
                self._base_of_patch[m.tag] = n
        if self.under_guns and nexuses and not self._base_of_patch and bot.natural is not None:
            # Their cannons reach every field we have. The long way from those of our next base still brings a third.
            self._base_of_patch = {m.tag: nexuses.closest_to(m) for m in bot.mineral_field.closer_than(10, bot.natural)}
        for tag, n in self._base_of_patch.items():
            m = self._minerals[tag]
            key = (tag, n.tag)
            if key not in self._target_cache:
                others = [o.position for o in self.bot.mineral_field.closer_than(5, m) if o.tag != m.tag]
                self._target_cache[key] = (mineral_move_target(m.position, n.position, others),
                                           nexus_return_point(n.position, m.position))
            self._points[tag] = self._target_cache[key]

        # Drop assignments to patches that vanished or lost their nexus.
        for w, p in list(self.patch_of.items()):
            if p not in self._base_of_patch:
                del self.patch_of[w]
        # Only where a nexus takes it: not at a base that was given up, or whose nexus is gone or not done yet.
        gas = {g.tag: g for g in bot.gas_buildings.ready
               if g.vespene_contents > 0 and g.tag not in self.under_guns and nexuses and nexuses.closest_distance_to(g) < 12}
        for w, g in list(self.gas_of.items()):
            if g not in gas:
                del self.gas_of[w]

        part(bot, "economy_gas", self._balance_gas, gas)
        part(bot, "economy_patches", self._rebalance_oversaturation)
        self._tell(bot.workers, gas)

    def _tell(self, workers: Units, gas: dict[int, Unit]) -> None:
        """Every probe that is ours to use gets a job, and the orders that belong to it."""
        bot = self.bot
        for w in workers:
            if w.tag in bot.reserved_workers:
                self.patch_of.pop(w.tag, None)
                self.gas_of.pop(w.tag, None)
                continue
            if w.tag in bot.safety.steered:
                continue  # walks around raiders, or waits until they are gone
            first = order_id(w)
            if first is None or first in WAITS_FOR_GAS and w.tag not in self.gas_of:
                self._assign(w, gas)
            elif first in HARVEST:
                if w.tag not in self.patch_of and w.tag not in self.gas_of:
                    self._assign(w, gas)
            elif first == AbilityId.MOVE and order_id(w, 1) in HARVEST | {AbilityId.SMART}:
                continue  # mid speed-mine move: let it finish
            else:
                continue  # building, attacking, moving for another module
            if w.tag in self.gas_of:
                self._work_gas(w, gas[self.gas_of[w.tag]])
            elif w.tag in self.patch_of:
                self._work_minerals(w, self.patch_of[w.tag])

    # ---------------------------------------------------------- assignment --
    def _patch_counts(self) -> dict[int, int]:
        counts: dict[int, int] = defaultdict(int)
        for p in self.patch_of.values():
            counts[p] += 1
        return counts

    def _assign(self, w: Unit, gas: dict[int, Unit]) -> None:
        # Gas first if any assimilator is short.
        gas_counts: dict[int, int] = defaultdict(int)
        for g in self.gas_of.values():
            gas_counts[g] += 1
        short = [g for t, g in gas.items() if gas_counts[t] < self.gas_workers_wanted]
        if short:
            g = min(short, key=lambda g: g.distance_to(w))
            if g.distance_to(w) < 25 or not self._base_of_patch:
                self.gas_of[w.tag] = g.tag
                self.patch_of.pop(w.tag, None)
                return
        tag = self.bot.safety.shelter(w.position) if self.closed else None
        if tag is None:
            tag = self._best_patch(w.position)
        if tag is not None:
            self.patch_of[w.tag] = tag
            self.gas_of.pop(w.tag, None)

    def _best_patch(self, pos: Point2) -> int | None:
        if not self._base_of_patch:
            return None
        counts = self._patch_counts()
        crowded = (config.WORKERS_PER_PATCH + 3,) if self.unsafe_bases or self.under_guns else ()  # crowded beats dead
        quiet = [t for t, n in self._base_of_patch.items() if n.tag not in self.raided] or list(self._base_of_patch)
        safe = {n.tag for n in {n.tag: n for n in self._base_of_patch.values()}.values() if self._way_is_safe(pos, n)}
        # A full base is better than a walk past raiders to one with room.
        for reachable in ([t for t in quiet if self._base_of_patch[t].tag in safe], quiet):
            for limit in (config.WORKERS_PER_PATCH, config.WORKERS_PER_PATCH + 1, *crowded):
                free = [t for t in reachable if counts.get(t, 0) < limit]
                if not free:
                    continue
                # Closest base with room, then the patch closest to that nexus (shorter trips).
                nexus = min({self._base_of_patch[t] for t in free}, key=lambda n: n.distance_to(pos))
                at_base = [t for t in free if self._base_of_patch[t].tag == nexus.tag]
                # Two probes keep a close patch busy. A third one gets something done only where the trips are long.
                sign = -1 if limit > config.WORKERS_PER_PATCH and config.FAR_THIRD_PROBE else 1
                return min(at_base, key=lambda t: (counts.get(t, 0), sign * self._minerals[t].distance_to(nexus)))
        return None

    def _way_is_safe(self, pos: Point2, nexus: Unit) -> bool:
        return nexus.distance_to(pos) < config.ROAD_FAR or self.bot.safety.way_is_safe(pos, nexus.tag)

    def _balance_gas(self, gas: dict[int, Unit]) -> None:
        # Too many on gas (e.g. we lowered gas_workers_wanted): send extras to minerals.
        per: dict[int, list[int]] = defaultdict(list)
        for w, g in self.gas_of.items():
            per[g].append(w)
        for g, workers in per.items():
            for w in workers[self.gas_workers_wanted:]:
                del self.gas_of[w]
                unit = self.bot.workers.find_by_tag(w)
                if unit is not None and not unit.is_carrying_vespene:
                    unit.stop()
        # Stalkers and immortals cost 2.5 to 2.75 minerals for each gas. With as much gas as minerals we had 27 probes on it.
        rich = config.BANK_GAS and self.bot.minerals > max(config.BANK_GAS_REFILL, 2 * self.bot.vespene)
        tech = self.bot.midgame_tech or self.bot.pvz is not None
        if (tech or rich) and self.bot.time >= config.REFILL_GAS_FROM or self.bot.time < self.refill_gas_until:
            self._refill_gas(gas)

    def _refill_gas(self, gas: dict[int, Unit]) -> None:
        """Bring mineral probes to geysers that are short.

        Idle and new probes were the only ones sent to gas, so once the probe count was full, geysers that had
        been stepped down (Macro.balance_gas) or built late stayed short for the rest of the game.
        """
        counts: dict[int, int] = defaultdict(int)
        for g in self.gas_of.values():
            counts[g] += 1
        short = [g for t, g in gas.items() if counts[t] < self.gas_workers_wanted]
        if not short:
            return
        free = self.bot.workers.filter(lambda w: w.tag in self.patch_of and not w.is_carrying_resource
                                       and w.tag not in self.bot.reserved_workers and order_id(w) == GATHER)
        for g in short:  # one probe per geyser and step is plenty
            near = free.closer_than(12, g)
            if near:
                w = near.closest_to(g)
                free = free.filter(lambda u: u.tag != w.tag)
                del self.patch_of[w.tag]
                self.gas_of[w.tag] = g.tag

    def _rebalance_oversaturation(self) -> None:
        """Move a 3rd-per-patch worker to a base that still has a free 2-per-patch slot."""
        counts = self._patch_counts()
        has_room = any(counts.get(t, 0) < config.WORKERS_PER_PATCH for t, n in self._base_of_patch.items()
                       if n.tag not in self.raided)
        if not has_room:
            return
        for w, p in list(self.patch_of.items()):
            if counts.get(p, 0) > config.WORKERS_PER_PATCH and w not in self.bot.safety.steered:
                unit = self.bot.workers.find_by_tag(w)
                if unit is None or unit.is_carrying_resource:
                    continue
                counts[p] -= 1
                del self.patch_of[w]
                new = self._best_patch(unit.position)
                if new is None or counts.get(new, 0) >= config.WORKERS_PER_PATCH:
                    new = p      # the only free patches are behind raiders
                self.patch_of[w] = new
                counts[new] += 1

    # --------------------------------------------------------------- orders --
    def _work_minerals(self, w: Unit, patch_tag: int) -> None:
        """Plain harvest orders, plus speed mining near the patch and the nexus.

        Speed mining: when the probe is 0.75-2 from where it would stop, replace its harvest order with
        a move to that exact spot and queue the harvest behind it. The move keeps full speed into the
        spot instead of the slow-down of the harvest approach. Only do this when the probe has a single
        harvest order: the first version re-checked every step, saw MOVE as the current order, reissued a
        plain harvest and cancelled its own move, which made mining 8% slower than doing nothing.
        """
        mineral = self._minerals[patch_tag]
        orders = w.orders
        first = order_id(w)
        if self.closed and w.is_carrying_resource and (first not in (RETURN, MOVE) or w.order_target in self.closed):
            # Plain "return cargo" goes to the closest nexus, which may be the one they are running from.
            w(AbilityId.SMART, self._base_of_patch[patch_tag])
            return
        if w.is_carrying_minerals:
            if first == MOVE and len(orders) == 2:
                return  # our own move + queued return is running
            if first != RETURN:
                w.return_resource()
                return
            if self.speed_mining and len(orders) == 1:
                nexus = self._base_of_patch.get(patch_tag)
                if nexus is None:
                    return
                spot = townhall_move_target(nexus.position, w.position)
                if speed_mine_step(w.position, True, spot, spot) is SpeedMineStep.MOVE_THEN_RETURN:
                    w.move(spot)
                    w(AbilityId.SMART, nexus, queue=True)
                    self.speed_mine_commands += 2
            return
        if first == MOVE and len(orders) == 2:
            return  # our own move + queued gather is running
        if first != GATHER or w.order_target != patch_tag:
            w.gather(mineral)
            return
        if self.speed_mining and len(orders) == 1:
            gp, _ = self._points[patch_tag]
            if speed_mine_step(w.position, False, gp, gp) is SpeedMineStep.MOVE_THEN_GATHER:
                w.move(gp)
                w(AbilityId.SMART, mineral, queue=True)
                self.speed_mine_commands += 2

    def _work_gas(self, w: Unit, assimilator: Unit) -> None:
        first = order_id(w)
        if w.is_carrying_vespene:
            if first != RETURN:
                w.return_resource()
            return
        if first != GATHER or w.order_target != assimilator.tag:
            w.gather(assimilator)
