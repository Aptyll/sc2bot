"""Four gateways on one base: an attack at 3:20 against a Zerg who takes three bases before there is an army.

Why this exists (2026-12-24). Atlas, the best bot on the ladder, beat us 6 times out of 6. It has 3 hatcheries at 1:35, 28 drones at
3:00, 68 at 6:00 and 88 at 7:30, and we never have more than 66 probes. Of 1,130 games that Protoss bots played against it since October
they won 7 in 100. One plan stands out: Xena's four gateways on one base, 8 wins of 16. With 9 Stalkers at 3:20 and 13 at 4:00 it meets
two to four queens and 9 to 25 zerglings, half of them without their speed upgrade (3:38). research/atlas.md has the numbers.

What the recordings of those 16 games say about how to do it:
- Atlas goes in once it has about three zerglings for each of our Stalkers (a queen counts as four). Under two it never does: it circles
  10 to 14 steps away and lets its bases die.
- In every won game the queens fell first, one by one from 3:22 on, the third hatchery fell at 3:48 to 4:05 and the second one by 4:50.
- The lost ones were lost in a single fight around 4:00: 8 to 10 Stalkers, not together, against 25 to 39 zerglings and all the queens.

So: everybody stays in one group, whoever comes close is shot first, then drones, queens and hatcheries, closest base first. When they are
about to be strong enough the group steps back to the next Stalkers. Our second base follows behind the attack.

And two of our probes take both geysers in their main at the same moment (GasSteal). Atlas begins its own at 1:03. Taking one of them is
worthless: since November its drone takes the other one a second later. In the only game since then in which both were gone its
zerglings had their speed at 4:39 instead of 3:38, and as long as they are slow they can't catch a Stalker.

This file is the whole plan: what is bought until our second nexus stands (`spend`), and how the group is led (`lead`). Everything else in
the bot goes on as usual, and takes over once the attack is over.
"""

from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING

from sc2.data import Race
from sc2.ids.ability_id import AbilityId
from sc2.ids.buff_id import BuffId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId as Up
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.build_read import TOWNHALLS, WORKERS

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

ROLE = "fourgate"
# How many zerglings one of them is worth in a fight, for their side...
ZERGLINGS = {U.ZERGLING: 1.0, U.BANELING: 2.5, U.QUEEN: 4.0, U.ROACH: 4.0, U.RAVAGER: 6.0, U.HYDRALISK: 4.5, U.SPINECRAWLER: 6.0, U.MUTALISK: 4.0}
# ...and how many of them a healthy one of ours holds.
HOLDS = {U.STALKER: 3.0, U.ZEALOT: 3.0, U.SENTRY: 1.5, U.ADEPT: 3.0, U.IMMORTAL: 6.0}
FLYING_HALLS = {U.COMMANDCENTERFLYING, U.ORBITALCOMMANDFLYING}


# ---------------------------------------------------------------- decisions --
def plays(mode: int, opponent: str | None, race: Race | None) -> bool:
    """mode (config.FOUR_GATE): 0 never, 1 against the opponents in config.FOUR_GATE_AGAINST, 2 against every Zerg."""
    if mode <= 0 or race is not Race.Zerg:
        return False
    return mode >= 2 or opponent in config.FOUR_GATE_AGAINST


def their_strength(foes: list[tuple[U, float]]) -> float:
    """In zerglings. foes: kind and share of its health that is left."""
    return sum(ZERGLINGS.get(kind, 0.0) * (0.5 + 0.5 * share) for kind, share in foes)


def our_strength(ours: list[tuple[U, float]]) -> float:
    """How many zerglings the group holds. Half of its health gone counts as half of it gone."""
    return sum(HOLDS.get(kind, 0.0) * share for kind, share in ours)


def share_left(u: Unit) -> float:
    return (u.health + u.shield) / max(1.0, u.health_max + u.shield_max)


class GasSteal:
    """Two probes walk into their main, wait beside a geyser each, and build on both of them in the same moment."""

    SPEED = 3.94        # steps a second

    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.jobs: dict[int, Point2] = {}      # probe -> its geyser
        self.over = False
        self.taken = 0
        self._places: dict[Point2, Point2] = {}    # geyser -> where the probe waits
        self._at = -9.0

    def wants(self) -> int:
        """Minerals to keep for it."""
        return 0 if self.over or not self.jobs else 2 * 75

    def _wait_at(self, geyser: Point2) -> Point2:
        """Beside the geyser, on the side away from their hatchery, where drones don't come past."""
        known = self._places.get(geyser)
        if known is None:
            bot, hall = self.bot, self.bot.enemy_start_locations[0]
            ring = [Point2((geyser.x + 2.7 * math.cos(k * math.pi / 8), geyser.y + 2.7 * math.sin(k * math.pi / 8))) for k in range(16)]
            free = [p for p in ring if bot.in_pathing_grid(p)]
            known = self._places[geyser] = max(free, key=lambda p: p.distance_to(hall)) if free else geyser
        return known

    def step(self) -> None:
        bot = self.bot
        if self.over:
            return
        if not self.jobs:
            self._send()
            return
        probes = {t: bot.workers.find_by_tag(t) for t in self.jobs}
        if any(p is None for p in probes.values()) or bot.time > config.GAS_STEAL_UNTIL:
            self._end("a probe died" if any(p is None for p in probes.values()) else "too late")
            return
        if self.taken:
            if self._standing() >= 2 or bot.time - self._at > 3:
                self._end(f"{self._standing()} of their geysers taken")
            return
        ready = all(probes[t].distance_to(self._wait_at(g)) < 1.2 for t, g in self.jobs.items())
        if ready and bot.minerals >= 150:
            for t, spot in self.jobs.items():
                geyser = bot.vespene_geyser.closest_to(spot)
                probes[t].build_gas(geyser)
            self.taken, self._at = 2, bot.time
            log.info("[%s] gas steal: both probes build", bot.time_formatted)
            return
        for t, g in self.jobs.items():
            place = self._wait_at(g)
            if probes[t].distance_to(place) > 0.8:
                probes[t].move(place)

    def _standing(self) -> int:
        return sum(1 for g in self.jobs.values() if self.bot.four_gate.over_there.closer_than(1.5, g))

    def _send(self) -> None:
        bot = self.bot
        ground = bot.army.posts.ground
        enemy = bot.enemy_start_locations[0]
        geysers = [g.position for g in bot.vespene_geyser.closer_than(12, enemy)]
        if ground is None or len(geysers) < 2:
            self.over = ground is not None
            return
        way = min(ground.walks(tuple(bot.start_location), [tuple(self._wait_at(g)) for g in geysers]))
        if bot.time < config.GAS_STEAL_AT - way / self.SPEED:
            return
        for g in geysers[:2]:
            probe = bot.economy.pick_worker(enemy)
            if probe is None:
                return
            self.jobs[probe.tag] = g
            bot.reserved_workers.add(probe.tag)
            probe.move(self._wait_at(g))
        log.info("[%s] gas steal: two probes leave, %.0f steps", bot.time_formatted, way)

    def _end(self, why: str) -> None:
        self.over = True
        log.info("[%s] gas steal: %s", self.bot.time_formatted, why)

    def free(self) -> list[Unit]:
        """The probes when they are done, for other work over there."""
        return [p for p in (self.bot.workers.find_by_tag(t) for t in self.jobs) if p is not None] if self.over else []


class FourGate:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.steal = GasSteal(bot)
        self.over_there = Units([], bot)   # our buildings on their side of the map
        self.on = False                    # this game is played this way
        self.opening = False               # until our second nexus is paid for, spend() buys everything
        self.attacking = False             # lead() has the army
        self.gone = False                  # the group has left the meeting place
        self.meeting: Point2 | None = None     # where the forward pylons stand and new units arrive
        self.home_door: Point2 | None = None   # where the first ones wait for each other
        self.target: Point2 | None = None
        self._builder: int | None = None   # the probe that builds the forward pylons
        self._builder_lost = 0
        self._looker: int | None = None    # the other thief, on its way past the places for their third base
        self._look_at: list[Point2] = []
        self._last_order = -9.0
        self._said = -99.0
        self._back = False                 # stepping back to meet the next Stalkers
        self._halls_killed = 0
        self._hall_spots: list[Point2] = []
        self._aim: dict[int, tuple[int, float]] = {}
        self.fast_lings = False            # their zerglings have their speed
        self._seen_at: tuple[dict[int, Point2], float] = ({}, -9.0)
        self._quick_looks = 0
        self._way: Point2 | None = None    # where the group gives way to
        self._way_at = -9.0
        self._begun = 0.0

    # ----------------------------------------------------------------- start --
    def on_start(self) -> None:
        bot = self.bot
        self.on = plays(config.FOUR_GATE, bot.opponent_id, bot.enemy_race)
        self.opening = self.attacking = self.on
        self.steal.over = not (self.on and config.GAS_STEAL)
        if self.on:
            log.info("four gate: one base, four gateways, attack at 3:20 (opponent %s)", bot.opponent_id)

    def hide(self) -> None:
        """Called first in every step. The rest of the bot takes every building of ours for a part of a base: probes would walk to the gas in
        their main, and their drones beside it would count as an attack on us."""
        bot = self.bot
        if not self.on:
            return
        enemy = bot.enemy_start_locations[0]
        self.over_there = bot.structures.filter(lambda s: s.type_id in {U.ASSIMILATOR, U.PYLON} and (
            s.distance_to(enemy) < 14 or self.meeting is not None and s.distance_to(self.meeting) < config.FOUR_GATE_THERE))
        if self.over_there:
            bot.structures = bot.structures.tags_not_in(self.over_there.tags)
            bot.gas_buildings = bot.gas_buildings.tags_not_in(self.over_there.tags)

    def _plan(self) -> None:
        """The meeting place: on the way to them, out of sight of the bases they have by 3:00."""
        bot = self.bot
        ground = bot.army.posts.ground
        enemy = bot.enemy_start_locations[0]
        spots = sorted(bot.expansion_locations_list, key=ground.walks_from(tuple(enemy)))
        theirs = spots[:config.FOUR_GATE_THEIR_BASES]
        start = bot.natural or bot.start_location
        way = [Point2(p) for p in ground.path_to_enemy(tuple(start))]
        self.home_door = way[min(len(way) - 1, 6)] if way else bot.start_location
        good = [p for p in way if min(p.distance_to(b) for b in theirs) >= config.FOUR_GATE_MEET_AWAY]
        self.meeting = good[-1] if good else way[len(way) // 2] if way else bot.game_info.map_center
        # The first point on the way that is too close ends it: a path may come out of the ring again later.
        for i, p in enumerate(way):
            if min(p.distance_to(b) for b in theirs) < config.FOUR_GATE_MEET_AWAY:
                if i > 5:
                    self.meeting = way[i - 1]
                break
        log.info("four gate: meeting at %s, %.0f steps from their closest base spot", self.meeting.rounded, min(self.meeting.distance_to(b) for b in theirs))

    # ---------------------------------------------------------------- buying --
    async def spend(self) -> None:
        """Instead of Macro.step() while the opening lasts."""
        bot, macro = self.bot, self.bot.macro
        if self.meeting is None and bot.army.posts.ground is not None:
            macro._part("four_gate_plan", self._plan)
        macro.saving_for = None
        macro.gas_for_blink = False
        bot.economy.gas_workers_wanted = config.WORKERS_PER_GAS
        macro._part("four_gate_probes", self._probes)
        macro._part("four_gate_chrono", self._chrono)
        await macro._asking("four_gate_warpgates", self._warpgates)
        macro._part("warpgates", macro.morph_warpgates)
        macro._part("cancel", macro.cancel_dying)
        macro._part("four_gate_steal", self.steal.step)
        macro._part("four_gate_builder", self._lead_builder)
        macro._part("four_gate_looker", self._lead_looker)
        if bot.time - self._last_order > 0.35 and await macro._asking("four_gate_buildings", self._buildings):
            self._last_order = bot.time

    def _probes(self) -> None:
        bot = self.bot
        have = bot.economy.workers_total() + bot.already_pending(U.PROBE)
        for nexus in bot.townhalls.ready.idle:
            if have < config.FOUR_GATE_PROBES and bot.can_afford(U.PROBE):
                nexus.train(U.PROBE)
                have += 1

    def _chrono(self) -> None:
        """All of it for the warpgates until they are there, then for the units that come out of them."""
        bot = self.bot
        nexus = next((n for n in bot.townhalls.ready if n.energy >= 50), None)
        if nexus is None:
            return
        core = bot.structures(U.CYBERNETICSCORE).ready.filter(lambda c: bool(c.orders))
        targets = list(core)
        if bot.macro.warpgate_done:
            targets += sorted(bot.structures(U.WARPGATE).ready, key=lambda g: -bot.army._gate_ready_at.get(g.tag, 0.0))
        for t in targets:
            if not t.has_buff(BuffId.CHRONOBOOSTENERGYCOST):
                nexus(AbilityId.EFFECT_CHRONOBOOSTENERGYCOST, t)
                return

    async def _warpgates(self) -> None:
        bot, macro = self.bot, self.bot.macro
        state = macro.upgrade_state(Up.WARPGATERESEARCH)
        macro.warpgate_done = state >= 1
        core = bot.structures(U.CYBERNETICSCORE).ready.idle
        if state > 0 or not core:
            return
        if bot.can_afford(Up.WARPGATERESEARCH):
            core.first(AbilityId.RESEARCH_WARPGATE)
            log.info("[%s] four gate: warpgate research begins", bot.time_formatted)
        else:
            macro.saving_for = Up.WARPGATERESEARCH

    def _warpgates_in(self) -> float:
        """Seconds until the gateways can change."""
        core = self.bot.structures(U.CYBERNETICSCORE).ready
        order = next((c.orders[0] for c in core if c.orders), None)
        if order is None:
            return 0.0 if self.bot.macro.warpgate_done else 999.0
        left = (1 - order.progress) * config.FOUR_GATE_RESEARCH
        return left * 0.8

    def next_unit(self) -> U | None:
        """What a gateway makes. Nothing in the last seconds before it becomes a warpgate."""
        bot = self.bot
        if not bot.structures(U.CYBERNETICSCORE).ready:
            return None
        if not bot.macro.warpgate_done and self._warpgates_in() < config.FOUR_GATE_LAST_TRAIN:
            return None
        if bot.vespene < 50 and bot.minerals >= config.FOUR_GATE_ZEALOT_BANK:
            return U.ZEALOT
        return U.STALKER

    async def _buildings(self) -> bool:
        bot, macro, t = self.bot, self.bot.macro, self.bot.time
        gates = macro.count(U.GATEWAY)
        up = bot.structures({U.GATEWAY, U.WARPGATE}).ready
        cores = macro.count(U.CYBERNETICSCORE)
        if self._pylon_due():
            if bot.can_afford(U.PYLON):
                return await macro.build_pylon()
            macro.saving_for = U.PYLON
            return False
        if not bot.structures(U.PYLON).ready:
            return False
        if gates < 1:
            return await macro.build_near_pylon(U.GATEWAY)
        if self.steal.wants() and t < config.GAS_STEAL_UNTIL:
            return False                    # the next 150 minerals are for their geysers
        progress = max((g.build_progress for g in bot.structures(U.GATEWAY)), default=0.0)
        if cores < 1 and progress > config.FOUR_GATE_CORE_SOON:
            if up and bot.can_afford(U.CYBERNETICSCORE):
                return await macro.build_near_pylon(U.CYBERNETICSCORE)
            macro.saving_for = U.CYBERNETICSCORE
            return False
        if macro.live_gases() + bot.worker_en_route_to_build(U.ASSIMILATOR) < self._geysers():
            return await self._geyser()
        if gates < 2:
            return await self._buy(U.GATEWAY)
        if cores < 1:
            return False
        if gates < 3:
            return await self._buy(U.GATEWAY)
        if self._forward_due():
            if bot.can_afford(U.PYLON):
                return self._forward_pylon()
            macro.saving_for = U.PYLON
            return False
        if gates < 4 and bot.structures(U.CYBERNETICSCORE).ready and bot.army.units().amount + bot.already_pending(U.STALKER) >= config.FOUR_GATE_FOURTH_AFTER:
            return await self._buy(U.GATEWAY)
        if self._nexus_due():
            spot, free = await macro.next_base_spot()
            if spot is not None and bot.can_afford(U.NEXUS) and free and macro.expand(spot):
                log.info("[%s] four gate: our second base", bot.time_formatted)
                self.opening = False
                return True
            macro.saving_for = U.NEXUS
        return False

    async def _buy(self, what: U) -> bool:
        if self.bot.can_afford(what):
            return await self.bot.macro.build_near_pylon(what)
        self.bot.macro.saving_for = what
        return False

    def _geysers(self) -> int:
        t = self.bot.time
        return 2 if t >= config.FOUR_GATE_GAS[1] else 1 if t >= config.FOUR_GATE_GAS[0] else 0

    async def _geyser(self) -> bool:
        bot = self.bot
        if not bot.can_afford(U.ASSIMILATOR):
            return False
        for g in bot.vespene_geyser.closer_than(10, bot.start_location):
            if bot.gas_buildings.closer_than(1, g) or bot.enemy_structures.closer_than(1, g):
                continue
            w = bot.economy.pick_worker(g.position)
            if w is not None:
                w.build_gas(g)
                return True
        return False

    def _pylon_due(self) -> bool:
        """Never without supply for the next round of units, and never two rounds ahead."""
        bot, macro = self.bot, self.bot.macro
        pending = bot.already_pending(U.PYLON)
        if not bot.structures(U.PYLON) and not pending:
            return bot.supply_used >= 14
        if macro.count(U.CYBERNETICSCORE) < 1 and bot.structures(U.PYLON).amount + pending >= config.FOUR_GATE_PYLONS_BEFORE_CORE:
            return False
        gates = bot.structures({U.GATEWAY, U.WARPGATE}).filter(lambda g: g.build_progress > 0.6).amount
        burn = 2 + 2 * gates * (1 if not macro.warpgate_done else 1.2)
        return bot.supply_left + 8 * pending < burn and pending < 2

    def _nexus_due(self) -> bool:
        t = self.bot.time
        if t < config.FOUR_GATE_NEXUS_FROM:
            return False
        return self._halls_killed >= 1 or t >= config.FOUR_GATE_NEXUS_AT

    # ------------------------------------------------------- the forward pylon --
    def _lead_builder(self) -> None:
        """A probe walks ahead and stays there."""
        bot = self.bot
        there = self.steal.free()
        if self.meeting is None or self._builder_lost > 2 or not there and bot.time < config.FOUR_GATE_BUILDER_AT:
            return
        probe = bot.workers.find_by_tag(self._builder) if self._builder is not None else None
        if probe is None:
            if self._builder is not None:
                self._builder_lost += 1
                bot.reserved_workers.discard(self._builder)
            there = [p for p in there if p.tag not in {self._builder, self._looker}]
            probe = min(there, key=lambda p: p.distance_to(self.meeting)) if there else bot.economy.pick_worker(self.meeting)
            if probe is None:
                return
            self._builder = probe.tag
            bot.reserved_workers.add(probe.tag)
        if probe.is_constructing_scv or any("PYLON" in o.ability.id.name for o in probe.orders):
            return
        near = [e for e in bot.enemy_units if e.type_id in ZERGLINGS and e.distance_to(probe) < 8]
        if near:
            away = probe.position.towards(min(near, key=probe.distance_to).position, -5)
            probe.move(away if bot.in_pathing_grid(away) else self.home_door)
        elif probe.distance_to(self.meeting) > 3:
            probe.move(self.meeting)

    def _lead_looker(self) -> None:
        """The second thief walks past the places where their third base can be until it has seen it, then home."""
        bot = self.bot
        if self._looker is None:
            there = [p for p in self.steal.free() if p.tag != self._builder]
            if not there or self._builder is None:
                return
            self._looker = there[0].tag
            ground = bot.army.posts.ground
            order = sorted(bot.expansion_locations_list, key=ground.walks_from(tuple(bot.enemy_start_locations[0])))
            self._look_at = order[2:5]
        probe = bot.workers.find_by_tag(self._looker)
        if probe is None or self._looker not in bot.reserved_workers:
            return
        halls = [s.position for s in bot.scouting.structures.values() if s.type_id in TOWNHALLS]
        third = [p for p in halls if p.distance_to(bot.enemy_start_locations[0]) > 5 and any(p.distance_to(q) < 5 for q in self._look_at)]
        if third or bot.time > config.FOUR_GATE_LOOK_UNTIL:
            log.info("[%s] four gate: their third base is %s, the probe goes home", bot.time_formatted, third[0].rounded if third else "unknown")
            bot.reserved_workers.discard(self._looker)
            probe.gather(bot.mineral_field.closest_to(bot.start_location))
            return
        if probe.distance_to(self._look_at[0]) < 5:
            self._look_at.append(self._look_at.pop(0))
        near = [e for e in bot.enemy_units if e.type_id in ZERGLINGS and e.distance_to(probe) < 7]
        goal = self._look_at[0]
        if near:
            away = probe.position.towards(min(near, key=probe.distance_to).position, -5)
            goal = away if bot.in_pathing_grid(away) else goal
        probe.move(goal)

    def pylons_there(self) -> Units:
        return self.over_there(U.PYLON)

    def _forward_due(self) -> bool:
        if self.meeting is None or self._builder is None:
            return False
        probe = self.bot.workers.find_by_tag(self._builder)
        return probe is not None and probe.distance_to(self.meeting) < 5 and self.pylons_there().amount < 1 and not self._ordered(probe)

    @staticmethod
    def _ordered(probe: Unit) -> bool:
        return any("PYLON" in o.ability.id.name for o in probe.orders)

    def _forward_pylon(self) -> bool:
        bot = self.bot
        probe = bot.workers.find_by_tag(self._builder)
        if probe is None:
            return False
        for r in (0, 2, 3, 4):
            for k in range(8 if r else 1):
                p = Point2((round(self.meeting.x) + r * math.cos(k * math.pi / 4), round(self.meeting.y) + r * math.sin(k * math.pi / 4))).rounded
                if all(bot.in_placement_grid(p.offset(d)) for d in ((-1, -1), (0, -1), (-1, 0), (0, 0))):
                    probe.build(U.PYLON, p)
                    log.info("[%s] four gate: forward pylon at %s", bot.time_formatted, p)
                    return True
        return False

    def warp_pylon(self) -> Unit | None:
        """Where new units arrive: at the front as long as a pylon stands there and they don't stand in it."""
        if self.meeting is None:
            return None
        there = self.pylons_there().ready
        if not there:
            return None
        foes = [e for e in self.bot.army.enemy_fighters() if e.distance_to(self.meeting) < 9]
        guards = [u for u in self.units() if u.distance_to(self.meeting) < 9]
        if their_strength([(e.type_id, 1.0) for e in foes]) > 2 + our_strength([(u.type_id, share_left(u)) for u in guards]):
            return None
        return there.closest_to(self.meeting)

    # ------------------------------------------------------------ the attack --
    def units(self) -> Units:
        army = self.bot.army
        return army.units().filter(lambda u: army.detached.get(u.tag) == ROLE)

    def lead(self) -> None:
        """Called first in Army.step(): everybody belongs to the attack."""
        bot, army = self.bot, self.bot.army
        if not self.attacking or self.meeting is None:
            return
        for u in army.units():
            if u.tag not in army.detached and u.type_id in HOLDS:
                army.detached[u.tag] = ROLE
        group = self.units()
        if not group:
            return
        self._count_halls()
        if self._over(group):
            log.info("[%s] four gate: the attack is over, %d units go back to the army", bot.time_formatted, group.amount)
            self.attacking = False
            for u in group:
                army.detached.pop(u.tag, None)
            return
        if not self.gone:
            self._assemble(group)
        else:
            self._attack(group)

    def _over(self, group: Units) -> bool:
        bot = self.bot
        if bot.time < config.FOUR_GATE_OVER_FROM:
            return False
        halls = [s for s in bot.scouting.structures.values() if s.type_id in TOWNHALLS]
        if not halls and self._halls_killed:
            return True
        return our_strength([(u.type_id, share_left(u)) for u in group]) < 0.5 * self._known_strength()

    def _known_strength(self) -> float:
        """All of their fighters that we know of, in zerglings."""
        return sum(ZERGLINGS.get(s.type_id, 0.0) for s in self.bot.scouting.army_book.values())

    def _count_halls(self) -> None:
        now = [s.position for s in self.bot.scouting.structures.values() if s.type_id in TOWNHALLS and s.type_id not in FLYING_HALLS]
        for p in self._hall_spots:
            if all(p.distance_to(q) > 3 for q in now):
                self._halls_killed += 1
                log.info("[%s] four gate: their base at %s is gone (%d)", self.bot.time_formatted, p.rounded, self._halls_killed)
        self._hall_spots = now

    def _foes(self, where: Point2, reach: float) -> list[Unit]:
        return [e for e in self.bot.army.enemy_fighters() if e.type_id not in WORKERS and e.distance_to(where) < reach]

    def _assemble(self, group: Units) -> None:
        """First at our door until there are four, then at the forward pylon until everybody is there."""
        bot = self.bot
        there = group.closer_than(config.FOUR_GATE_THERE, self.meeting)
        if there.amount >= config.FOUR_GATE_GO or bot.time >= config.FOUR_GATE_GO_AT and there.amount >= config.FOUR_GATE_GO - 2:
            self.gone, self._begun = True, bot.time
            log.info("[%s] four gate: %d units go", bot.time_formatted, there.amount)
            self._attack(group)
            return
        walking = group.filter(lambda u: u.distance_to(self.home_door) < 12 or u.distance_to(bot.start_location) < 40)
        leave = walking.amount >= config.FOUR_GATE_LEAVE or bot.time >= config.FOUR_GATE_LEAVE_AT or walking.amount < group.amount
        for u in group:
            goal = self.meeting if leave else self.home_door
            self._step(u, goal, self._foes(u.position, 9))

    def _step(self, u: Unit, goal: Point2, foes: list[Unit]) -> None:
        """Walk there, and shoot whatever comes into range."""
        in_range = [e for e in foes if u.target_in_range(e)]
        if in_range and u.weapon_cooldown < 3:
            u.attack(min(in_range, key=lambda e: e.health + e.shield))
        elif foes and u.weapon_cooldown >= 3 and min(e.distance_to(u) for e in foes) < 4:
            u.move(u.position.towards(min(foes, key=u.distance_to).position, -2))
        elif u.distance_to(goal) > 2.5:
            u.move(goal)

    def _ball(self, group: Units) -> list[Unit]:
        """The biggest group of units that stand together."""
        reach = config.FOUR_GATE_BALL
        head = max(group, key=lambda u: sum(u.distance_to(v) < reach for v in group))
        return [u for u in group if head.distance_to(u) < reach]

    def _attack(self, group: Units) -> None:
        bot, army = self.bot, self.bot.army
        ball = self._ball(group)
        tags = {u.tag for u in ball}
        middle = Point2.center([u.position for u in ball])
        ours = our_strength([(u.type_id, share_left(u)) for u in ball])
        foes = self._foes(middle, 18)
        theirs = their_strength([(e.type_id, share_left(e)) for e in foes])
        touched = sum(1 for e in foes if e.ground_range < 2 and any(e.distance_to(u) < 2.2 for u in ball))
        hall = self._next_hall(middle)
        # Back to the next Stalkers before they are strong enough. Once they are upon us nobody turns his back on them.
        if self._back:
            self._back = theirs > config.FOUR_GATE_COME_BACK * ours and middle.distance_to(self.meeting) > 6
        else:
            self._back = theirs > config.FOUR_GATE_STEP_BACK * ours and touched < 3 and middle.distance_to(self.meeting) > 10
        if bot.time - self._said > 5:
            self._said = bot.time
            log.info("[%s] four gate: %d of %d together at %s (holds %.0f), %.0f zerglings' worth near, %d on us, base %s%s", bot.time_formatted, len(ball),
                     group.amount, middle.rounded, ours, theirs, touched, "unknown" if hall is None else f"{hall.rounded} {middle.distance_to(hall):.0f} away",
                     ", stepping back" if self._back else "")
        for u in group:
            if u.tag not in tags:
                self._catch_up(u, middle, group)
        goal = self.meeting if self._back else hall
        if goal is None:
            goal = bot.enemy_start_locations[0]
        self._control(ball, middle, goal, foes, touched)

    def _catch_up(self, u: Unit, middle: Point2, group: Units) -> None:
        """New ones wait for each other at the pylon, then walk over together."""
        foes = self._foes(u.position, 9)
        near = [v for v in group if v.distance_to(u) < 7]
        threat = their_strength([(e.type_id, 1.0) for e in self._foes(u.position, 14)])
        alone = our_strength([(v.type_id, share_left(v)) for v in near]) < 0.8 * threat
        if u.distance_to(self.meeting) < 10 and (len(near) < 3 or alone) and u.distance_to(middle) > 16:
            self._step(u, self.meeting, foes)
        else:
            self._step(u, middle, foes)

    def _next_hall(self, middle: Point2) -> Point2 | None:
        """The closest base on foot, and the one we are at until it is dead."""
        halls = self._hall_spots
        if not halls:
            return None
        if self.target is not None and any(self.target.distance_to(p) < 3 for p in halls):
            return self.target
        walks = self.bot.army.posts.ground.walks(tuple(middle), [tuple(p) for p in halls])
        self.target = min(zip(walks, halls))[1]
        return self.target

    def _control(self, ball: list[Unit], middle: Point2, goal: Point2, foes: list[Unit], touched: int) -> None:
        """Everybody shoots when his gun is ready. While it reloads the whole group walks: away from zerglings that are close, else on."""
        bot, now = self.bot, self.bot.time
        drones = [w for w in bot.enemy_units.of_type(WORKERS) if w.distance_to(middle) < 13]
        buildings = [s for s in bot.enemy_structures if s.distance_to(middle) < 14 and not s.is_snapshot]
        halls = [s for s in buildings if s.type_id in TOWNHALLS]
        fighters = [e for e in foes if not e.is_flying]
        biters = [e for e in fighters if e.ground_range < 2]
        self._watch_speed(biters)
        way = self._way_back(ball, middle, biters) if biters else None
        taken: dict[int, float] = {}       # damage that the shots of this look will do
        spread = config.FOUR_GATE_BALL * 0.5 + 0.12 * len(ball)
        for u in sorted(ball, key=lambda u: u.weapon_cooldown):
            if u.weapon_cooldown < config.FOUR_GATE_LOADED:
                e = self._target(u, fighters, drones, halls, buildings, taken, now)
                if e is not None:
                    u.attack(e)
                    taken[e.tag] = taken.get(e.tag, 0.0) + self._damage(u, e)
                    continue
            self._place(u, middle, goal, biters, drones, halls, way, spread)

    def _watch_speed(self, biters: list[Unit]) -> None:
        """Do their zerglings have their speed? 4.13 steps a second without it, 5.37 on creep, 6.58 with it."""
        now = self.bot.time
        was, at = self._seen_at
        if now - at < 0.25:
            return
        here = {e.tag: e.position for e in biters if e.type_id == U.ZERGLING}
        if not self.fast_lings and 0 < now - at < 0.6:
            quick = [t for t, p in here.items() if t in was and p.distance_to(was[t]) / (now - at) > config.FOUR_GATE_QUICK]
            self._quick_looks = self._quick_looks + 1 if quick else 0
            if self._quick_looks >= 2:
                self.fast_lings = True
                log.info("[%s] four gate: their zerglings are fast now", self.bot.time_formatted)
        self._seen_at = (here, now)

    def _way_back(self, ball: list[Unit], middle: Point2, biters: list[Unit]) -> Point2 | None:
        """The direction in which the whole group gives way: away from them, and rather towards our next units than into a corner."""
        bot, now = self.bot, self.bot.time
        near = [e for e in biters if e.distance_to(middle) < 13]
        if not near:
            return None
        home = (self.meeting - middle).normalized if self.meeting.distance_to(middle) > 3 else None
        best, most = None, -99.0
        for k in range(16):
            d = Point2((math.cos(k * math.pi / 8), math.sin(k * math.pi / 8)))
            open_steps = 0
            for step in (2, 4, 6, 8):
                if not bot.in_pathing_grid(middle + d * step):
                    break
                open_steps = step
            if open_steps < 4:
                continue
            there = middle + d * 4
            # Each of them pushes, the close ones more.
            push = sum((there.distance_to(e) - middle.distance_to(e)) / max(2.0, middle.distance_to(e)) for e in near) / sum(1 / max(2.0, middle.distance_to(e)) for e in near)
            score = push / 4 + 0.05 * open_steps + (0.35 * (d.x * home.x + d.y * home.y) if home is not None else 0.0)
            if self._way is not None and now - self._way_at < 1.5:
                score += 0.4 * (d.x * self._way.x + d.y * self._way.y)       # no zigzag
            if score > most:
                best, most = d, score
        if best is not None:
            self._way, self._way_at = best, now
        return best

    def _target(self, u: Unit, fighters: list[Unit], drones: list[Unit], halls: list[Unit], buildings: list[Unit], taken: dict[int, float],
                now: float) -> Unit | None:
        keep, until = self._aim.get(u.tag, (0, -9.0))
        if now < until:         # another target during the wind-up would cancel the shot
            e = next((e for e in fighters + drones if e.tag == keep), None)
            if e is not None and u.target_in_range(e):
                return e
        e = self._pick(u, fighters, drones, halls, buildings, taken)
        if e is not None and e.type_id not in TOWNHALLS:
            self._aim[u.tag] = (e.tag, now + 0.25)
        return e

    def _damage(self, u: Unit, e: Unit) -> float:
        return self.bot.army._shot(u, e)

    def _pick(self, u: Unit, fighters: list[Unit], drones: list[Unit], halls: list[Unit], buildings: list[Unit], taken: dict[int, float]) -> Unit | None:
        """Whoever bites us first, then drones, queens, the hatchery. Never one that the others kill already."""
        def left(e: Unit) -> float:
            return e.health + e.shield - taken.get(e.tag, 0.0)

        for some in (([e for e in fighters if e.type_id != U.QUEEN]), drones, [e for e in fighters if e.type_id == U.QUEEN], halls, buildings):
            here = [e for e in some if u.target_in_range(e) and left(e) > 0]
            if here:
                return min(here, key=lambda e: (math.ceil(left(e) / max(1.0, self._damage(u, e))), e.distance_to(u)))
        return None

    def _place(self, u: Unit, middle: Point2, goal: Point2, biters: list[Unit], drones: list[Unit], halls: list[Unit], way: Point2 | None,
               spread: float) -> None:
        """While the gun reloads."""
        gap = min((e.distance_to(u) - e.radius - u.radius for e in biters), default=99.0)
        if way is not None and gap < (config.FOUR_GATE_KEEP_FAST if self.fast_lings else config.FOUR_GATE_KEEP):
            to = u.position + way * 3
            if not self.bot.in_pathing_grid(to):
                closest = min(biters, key=u.distance_to)
                to = u.position.towards(closest.position, -2)
            u.move(to)
            return
        ahead = middle.distance_to(goal) - u.distance_to(goal)
        if u.distance_to(middle) > spread and ahead > 0 and not self._back:
            u.move(middle)
            return
        if not self._back:
            prey = [w for w in drones if w.distance_to(u) < 10]
            if prey:
                u.move(min(prey, key=u.distance_to).position)
                return
            hall = next((h for h in halls if h.distance_to(goal) < 3), None)
            if hall is not None and u.target_in_range(hall):
                return
        if u.distance_to(goal) > 2:
            u.move(goal)
