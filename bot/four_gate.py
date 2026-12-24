"""Three gateways on one base: an attack at 3:20 on a Zerg who takes three bases before he has an army. Off since it lost.

Why this exists (2026-12-24). Atlas, the best bot on the ladder, beat us 6 times out of 6. It has 3 hatcheries at 1:35, 28 drones at
3:00, 68 at 6:00 and 88 at 7:30, and we never have more than 66 probes. Of the 1,476 games that Protoss bots played against it since
October they won 113. One early plan stands out: Xena's gateways on one base, 8 wins of 15, all with 13 Stalkers by 4:00. At that time
Atlas has two to four queens and 9 to 25 zerglings, half of them without their speed upgrade (3:38). research/atlas.md has the numbers.

What the recordings of these games say about how to do it:
- Atlas goes in once it has about three zerglings for each of our Stalkers (a queen counts as four). Under two it never does: it circles
  10 to 14 steps away and lets its bases die.
- In the won games the third hatchery fell at 3:48 to 4:05 and the second one at 4:25 to 5:05, and at most 5 Stalkers died before 4:30.
- The lost ones were lost in a single fight around 4:00 to 4:30, in which 8 to 14 Stalkers died.

So: everybody meets on the way, out of their sight, where a pylon brings the new units. Then the group goes for the third base together.
While the guns reload it steps back from zerglings, and when they are about to be strong enough it goes back to the next Stalkers. Our
second base follows behind the attack.

And two of our probes take both geysers in their main at the same moment (GasSteal). Atlas begins its own at 1:03. Taking one of them is
worthless: since November its drone takes the other one a second later. In the only game since then in which both were gone its
zerglings had their speed at 4:39 instead of 3:38, and as long as they are slow they can't catch a Stalker.

This file is the whole plan: what is bought until our second nexus stands (`spend`), and how the group is led (`lead`). Everything else in
the bot goes on as usual, and takes over once the attack is over.

RESULT: it lost its only real match against Atlas (2026-12-24, 9:39). Only one geyser was ours in time, their zerglings had their speed at
3:40 as always, and 34 of them beat our 12 Stalkers at 4:30. So it is off, and bot/glaives.py, which uses the group from here, is played.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Iterable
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
# Where Atlas takes its third base: the same spot in every one of 420 recorded games but 12. Map, its main, the spot.
THIRD_BASES = {
    ("Incorporeal", 32, 139): (88, 138), ("Incorporeal", 123, 24): (67, 25), ("Ley Lines", 42, 40): (43, 96), ("Ley Lines", 155, 133): (154, 77),
    ("Magannatha", 38, 141): (27, 86), ("Magannatha", 141, 38): (86, 27), ("Persephone", 37, 34): (92, 28), ("Persephone", 37, 145): (92, 151),
    ("Pylon", 72, 171): (128, 178), ("Pylon", 175, 76): (119, 69), ("Torches", 124, 48): (62, 48), ("Torches", 124, 159): (62, 159),
    ("Ultralove", 42, 46): (99, 38), ("Ultralove", 141, 137): (84, 145),
}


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


def third_bases(map_name: str, main: Point2, natural: Point2, us: Point2, spots: list[Point2]) -> list[Point2]:
    """Where their third base will be, the likeliest spot first: close to their natural and far from us."""
    left = sorted((p for p in spots if p.distance_to(main) > 5 and p.distance_to(natural) > 5), key=lambda p: p.distance_to(natural) - p.distance_to(us))
    for (name, x, y), third in THIRD_BASES.items():
        if map_name.startswith(name) and main.distance_to(Point2((x, y))) < 5:
            left.sort(key=lambda p: p.distance_to(Point2(third)) > 5)       # stable: that one first, the others as they were
    return left


class GasSteal:
    """Two probes walk into their main, wait beside a geyser each, and build on both of them in the same moment."""

    SPEED = 3.94        # steps a second

    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.jobs: dict[int, Point2] = {}      # probe -> its geyser
        self.over = False
        self.taken = 0                         # how many of their geysers we asked for...
        self.stood = 0                         # ...and got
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
            self.stood = self._standing()
            if self.stood >= 2 or bot.time - self._at > 3:
                self._end(f"{self.stood} of their geysers taken")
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
        bot = self.bot
        self.over = True
        log.info("[%s] gas steal: %s", bot.time_formatted, why)
        for tag in self.jobs:
            bot.reserved_workers.discard(tag)
            probe = bot.workers.find_by_tag(tag)
            if probe is not None:
                probe.gather(bot.mineral_field.closest_to(bot.start_location))


class FourGate:
    NAME = "fourgate"                  # in the log and in the match tags

    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.probes, self.gateways = config.FOUR_GATE_PROBES, config.FOUR_GATE_GATEWAYS
        self.builder_at, self.builder_until = config.FOUR_GATE_BUILDER_AT, config.FOUR_GATE_BUILDER_UNTIL
        self.keep, self.keep_fast = config.FOUR_GATE_KEEP, config.FOUR_GATE_KEEP_FAST
        self.steal = GasSteal(bot)
        self.over_there = Units([], bot)   # our buildings on their side of the map
        self.on = False                    # this game is played this way
        self.late = False                  # ...but not from the start: a look at them decided it
        self.opening = False               # until our second nexus is paid for, spend() buys everything
        self.attacking = False             # lead() has the army
        self.gone = False                  # the first group has left our base
        self.meeting: Point2 | None = None     # on the way to their third base: where the group steps back to
        self.home_door: Point2 | None = None   # where the first ones wait for each other
        self._road: list[Point2] = []      # from our second base to the one of theirs that we attack first, one point per step
        self._forward_spot: Point2 | None = None   # the pylon there, where new units arrive
        self._builder: int | None = None   # the probe that builds it
        self._built = False                # done, or given up
        self.target: Point2 | None = None
        self.natural: Point2 | None = None     # theirs
        self.thirds: list[Point2] = []     # where their third base can be, the likeliest spot first
        self._last_order = -9.0
        self._said = -99.0
        self._back = False                 # stepping back to meet the next Stalkers
        self.halls_killed = 0
        self._hall_spots: list[Point2] = []
        self._aim: dict[int, tuple[int, float]] = {}
        self.fast_lings = False            # their zerglings have their speed
        self._seen_at: tuple[dict[int, Point2], float] = ({}, -9.0)
        self._quick_looks = 0
        self._ways: dict[int, tuple[Point2, float]] = {}   # pack -> where it gives way to
        self._sent: set[int] = set()       # units that have left our base
        self._leaders: set[int] = set()    # those in front, whom the others follow
        self._third_gone = False           # their third base is dead or was never there
        self._gathered = False             # the first group is together at the meeting place

    # ----------------------------------------------------------------- start --
    def on_start(self) -> None:
        bot = self.bot
        self.on = plays(config.FOUR_GATE, bot.opponent_id, bot.enemy_race)
        self.opening = self.attacking = self.on
        self.steal.over = not (self.on and config.GAS_STEAL)
        if self.on:
            log.info("%s: an early attack (opponent %s)", self.NAME, bot.opponent_id)

    def _say(self, text: str, *args: object) -> None:
        log.info("[%s] %s: " + text, self.bot.time_formatted, self.NAME, *args)

    @property
    def chooses(self) -> bool:
        """The plan says what gateways make."""
        return self.attacking

    def hide(self) -> None:
        """Called first in every step. The rest of the bot takes every building of ours for a part of a base: probes would walk to the gas in
        their main, and their drones beside it would count as an attack on us."""
        bot = self.bot
        if not self.on:
            return
        enemy = bot.enemy_start_locations[0]
        self.over_there = bot.structures.filter(lambda s: s.type_id in {U.ASSIMILATOR, U.PYLON} and (
            s.distance_to(enemy) < 14 or self._forward_spot is not None and s.distance_to(self._forward_spot) < 3))
        if self.over_there:
            bot.structures = bot.structures.tags_not_in(self.over_there.tags)
            bot.gas_buildings = bot.gas_buildings.tags_not_in(self.over_there.tags)

    def _plan(self) -> None:
        """Where to attack first, and the meeting place: on the way there, out of sight of what they have by 3:00."""
        bot = self.bot
        ground = bot.army.posts.ground
        enemy = bot.enemy_start_locations[0]
        spots = list(bot.expansion_locations_list)
        natural = min((p for p in spots if p.distance_to(enemy) > 5), key=ground.walks_from(tuple(enemy)))
        self.natural = natural
        halls = [h.position for h in bot.scouting.structures.values() if h.type_id in TOWNHALLS]
        self.thirds = sorted(third_bases(bot.game_info.map_name, enemy, natural, bot.start_location, spots),
                             key=lambda p: all(p.distance_to(h) > 5 for h in halls))        # one that we have seen comes first
        theirs = [enemy, natural, self.thirds[0]]
        start = bot.natural or bot.start_location
        way = self._road = [Point2(p) for p in ground.walk_between(tuple(start), tuple(self._first_base()))]
        self.home_door = way[min(len(way) - 1, 6)] if way else bot.start_location
        self.meeting = way[len(way) // 2] if way else bot.game_info.map_center
        for i, p in enumerate(way):
            if min(p.distance_to(b) for b in theirs) < config.FOUR_GATE_MEET_AWAY:
                if i > 5:
                    self.meeting = way[i - 1]
                break
        self._forward_spot = self._pylon_spot(self.meeting)
        self.meeting = self._forward_spot or self.meeting
        log.info("four gate: their third base will be at %s, we attack %s first and meet at %s, %.0f steps from their closest base spot",
                 self.thirds[0].rounded, self._first_base().rounded, self.meeting.rounded, min(self.meeting.distance_to(b) for b in theirs))

    def _first_base(self) -> Point2:
        """The one that we attack first."""
        return self.thirds[0]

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
        if bot.time - self._last_order > 0.35 and await macro._asking("four_gate_buildings", self._buildings):
            self._last_order = bot.time

    def _probes(self) -> None:
        bot = self.bot
        have = bot.economy.workers_total() + bot.already_pending(U.PROBE)
        for nexus in bot.townhalls.ready.idle:
            if have < self.probes and bot.can_afford(U.PROBE):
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
            self._say("warpgate research begins")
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
        if self._forward_due():
            if bot.can_afford(U.PYLON):
                return self._forward_pylon()
            macro.saving_for = U.PYLON
            return False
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
        geysers = macro.live_gases() + bot.worker_en_route_to_build(U.ASSIMILATOR)
        if geysers < 1:
            return await self._geyser()
        if gates < 2 and not up:
            # The second gateway, if the money for the core is there again when the first one is done.
            left = (1 - max((g.build_progress for g in bot.structures(U.GATEWAY)), default=0.0)) * config.FOUR_GATE_GATEWAY_SECONDS
            if bot.minerals >= 150 and bot.minerals - 150 + config.FOUR_GATE_INCOME * left >= 150:
                return await macro.build_near_pylon(U.GATEWAY)
        if cores < 1:
            if up and bot.can_afford(U.CYBERNETICSCORE):
                return await macro.build_near_pylon(U.CYBERNETICSCORE)
            macro.saving_for = U.CYBERNETICSCORE
            return False
        if geysers < 2:
            return await self._geyser()
        if bot.structures(U.PYLON).amount + bot.already_pending(U.PYLON) < 2:
            if bot.can_afford(U.PYLON):
                return await macro.build_pylon()
            macro.saving_for = U.PYLON
            return False
        if gates < self.gateways:
            return await self._buy(U.GATEWAY)
        if self._nexus_due():
            spot, free = await macro.next_base_spot()
            if spot is not None and bot.can_afford(U.NEXUS) and free and macro.expand(spot):
                self._say("our second base")
                self.opening = False
                return True
            macro.saving_for = U.NEXUS
        return False

    async def _buy(self, what: U) -> bool:
        if self.bot.can_afford(what):
            return await self.bot.macro.build_near_pylon(what)
        self.bot.macro.saving_for = what
        return False

    async def _geyser(self) -> bool:
        bot = self.bot
        if not bot.can_afford(U.ASSIMILATOR):
            return False
        for g in self._geysers_near():
            if bot.gas_buildings.closer_than(1, g) or bot.enemy_structures.closer_than(1, g):
                continue
            w = bot.economy.pick_worker(g.position)
            if w is not None:
                w.build_gas(g)
                return True
        return False

    def _geysers_near(self) -> list[Unit]:
        return list(self.bot.vespene_geyser.closer_than(10, self.bot.start_location))

    def _pylon_due(self) -> bool:
        """Never without supply for the next round of units, and never two rounds ahead."""
        bot, macro = self.bot, self.bot.macro
        pending = bot.already_pending(U.PYLON)
        if not bot.structures(U.PYLON) and not pending:
            return bot.supply_used >= 14
        if not bot.structures(U.CYBERNETICSCORE).ready:
            return False                    # the second one has its place in _buildings()
        if self._builder is not None and not self._built:
            pending += 1                    # the probe that carries the next one is on its way
        gates = bot.structures({U.GATEWAY, U.WARPGATE}).filter(lambda g: g.build_progress > 0.6).amount
        burn = 2 + 2 * gates * (1 if not macro.warpgate_done else 1.2)
        return bot.supply_left + 8 * pending < burn and pending < 2

    def _nexus_due(self) -> bool:
        t = self.bot.time
        if t < config.FOUR_GATE_NEXUS_FROM:
            return False
        return self.halls_killed >= 1 or t >= config.FOUR_GATE_NEXUS_AT

    # ------------------------------------------------------- the forward pylon --
    def _lead_builder(self) -> None:
        """A probe walks to the meeting place, builds the pylon where new units arrive, and goes home."""
        bot = self.bot
        if self._forward_spot is None or self._built or bot.time < self.builder_at:
            return
        probe = bot.workers.find_by_tag(self._builder) if self._builder is not None else None
        if self.over_there(U.PYLON) or bot.time > self.builder_until or self._builder is not None and probe is None:
            self._built = True
            self._say("forward pylon %s", "stands" if self.over_there(U.PYLON) else "given up")
            if probe is not None:
                bot.reserved_workers.discard(probe.tag)
                probe.gather(bot.mineral_field.closest_to(bot.start_location))
            return
        if probe is None:
            probe = bot.economy.pick_worker(self._forward_spot)
            if probe is None:
                return
            self._builder = probe.tag
            bot.reserved_workers.add(probe.tag)
        if any("PYLON" in o.ability.id.name for o in probe.orders):
            return
        near = [e for e in bot.enemy_units if e.type_id in ZERGLINGS and e.distance_to(probe) < 8]
        if near:
            away = probe.position.towards(min(near, key=probe.distance_to).position, -5)
            probe.move(away if bot.in_pathing_grid(away) else self.home_door)
        elif probe.distance_to(self._forward_spot) > 3:
            probe.move(self._forward_spot)

    def _forward_due(self) -> bool:
        probe = self.bot.workers.find_by_tag(self._builder) if self._builder is not None and not self._built else None
        return probe is not None and probe.distance_to(self._forward_spot) < 6 and not self.over_there(U.PYLON) \
            and not any("PYLON" in o.ability.id.name for o in probe.orders)

    def _forward_pylon(self) -> bool:
        probe = self.bot.workers.find_by_tag(self._builder)
        if probe is None:
            return False
        probe.build(U.PYLON, self._forward_spot)
        return True

    def _pylon_spot(self, near: Point2) -> Point2 | None:
        """The closest place where a pylon fits and units fit around it."""
        bot = self.bot
        for r in range(0, 11):
            for k in range(max(1, 2 * r)):
                a = math.pi * k / max(1, r)
                p = Point2((round(near.x + r * math.cos(a)), round(near.y + r * math.sin(a))))
                if all(bot.in_placement_grid(p.offset(d)) for d in ((-1, -1), (0, -1), (-1, 0), (0, 0))) \
                        and sum(bot.in_pathing_grid(p.offset((4 * math.cos(b * math.pi / 4), 4 * math.sin(b * math.pi / 4)))) for b in range(8)) >= 6:
                    return p
        return None

    def warp_pylon(self) -> Unit | None:
        """Where new units arrive: at the front, as long as they don't stand in the middle of the enemy there."""
        there = self.over_there(U.PYLON).ready
        if not there or self.meeting is None:
            return None
        foes = [e for e in self.bot.army.enemy_fighters() if e.distance_to(self.meeting) < 10]
        guards = [u for u in self.units() if u.distance_to(self.meeting) < 10]
        if self._worth(foes) > 2 + self._holds(guards, self.meeting):
            return None
        return there.first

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
            if u.tag not in army.detached and self._joins(u):
                army.detached[u.tag] = ROLE
        group = self.units()
        if not group:
            return
        self._count_halls()
        if self._over(group):
            self._say("the attack is over, %d units go back to the army", group.amount)
            self.attacking = False
            self._after()
            for u in group:
                army.detached.pop(u.tag, None)
            return
        home = self._at_home(group)
        for pack in self._packs(home):
            self._walk(pack, self._raid() or self.home_door)
        out = [u for u in group if u.tag in self._sent]
        if out:
            self._attack(out, group.amount)

    def _joins(self, u: Unit) -> bool:
        return u.type_id in HOLDS

    def _after(self) -> None:
        """The attack is over."""

    def _over(self, group: Units) -> bool:
        bot = self.bot
        if bot.time < config.FOUR_GATE_OVER_FROM:
            return False
        if self.halls_killed and self._no_base_left():
            return True
        return self._ours(group) < 0.5 * self._known_strength()

    def _no_base_left(self) -> bool:
        return not self._hall_spots

    def _known_strength(self) -> float:
        """All of their fighters that we know of, in zerglings."""
        return sum(ZERGLINGS.get(s.type_id, 0.0) for s in self.bot.scouting.army_book.values())

    def _count_halls(self) -> None:
        now = [s.position for s in self.bot.scouting.structures.values() if s.type_id in TOWNHALLS and s.type_id not in FLYING_HALLS]
        for p in self._hall_spots:
            if all(p.distance_to(q) > 3 for q in now):
                self.halls_killed += 1
                self._say("their base at %s is gone (%d)", p.rounded, self.halls_killed)
        self._hall_spots = now

    def _foes(self, where: Point2, reach: float) -> list[Unit]:
        return [e for e in self.bot.army.enemy_fighters() if e.type_id not in WORKERS and e.distance_to(where) < reach]

    def _packs(self, group: list[Unit]) -> list[list[Unit]]:
        """Units that stand together, the biggest pack first."""
        reach, left, packs = config.FOUR_GATE_BALL, list(group), []
        while left:
            head = max(left, key=lambda u: sum(u.distance_to(v) < reach for v in left))
            packs.append([u for u in left if head.distance_to(u) < reach])
            left = [u for u in left if head.distance_to(u) >= reach]
        return packs

    def _leader_first(self, out: list[Unit]) -> list[list[Unit]]:
        """Its packs, first the one that the others walk to: the biggest. Of two about as big it stays the same one, else they turn round for each
        other again and again."""
        packs = self._packs(out)
        lead = max(packs, key=lambda pack: len(pack) + 0.5 * sum(u.tag in self._leaders for u in pack))
        self._leaders = {u.tag for u in lead}
        return [lead, *(pack for pack in packs if pack is not lead)]

    def _by_road(self, middle: Point2, goal: Point2) -> Point2:
        """The next place on the road to the first base of theirs, if it leads to the goal. Where two ways are about as long, a group that is only
        told the goal splits in two: that cost 30 seconds on Magannatha."""
        road, ahead = self._road, config.FOUR_GATE_ROAD_AHEAD
        if not road:
            return goal
        here, there = (min(range(len(road)), key=lambda i: road[i].distance_to(p)) for p in (middle, goal))
        return road[here + ahead] if there - here > ahead and road[here].distance_to(middle) < 10 else goal

    def _at_home(self, group: Units) -> list[Unit]:
        """Those that haven't left our base yet. They wait for each other behind the door: alone on the way they would be caught."""
        here = [u for u in group if u.tag not in self._sent]
        ready = [u for u in here if u.distance_to(self.home_door) < 9]
        if len(ready) >= self._enough_to_leave()[self.gone]:
            self.gone = True
            self._sent |= {u.tag for u in ready}
            self._say("%d units leave our base", len(ready))
        return [u for u in here if u.tag not in self._sent]

    def _raid(self) -> Point2 | None:
        """Where they are in a base of ours: those who still wait there for the next group to leave are all that we have at home."""
        halls = [n.position for n in self.bot.townhalls]
        raiders = [e for e in self.bot.army.enemy_fighters() if not e.is_flying and any(e.distance_to(p) < config.FOUR_GATE_RAID for p in halls)]
        if len(raiders) < 2:
            return None
        return min(raiders, key=lambda e: min(e.distance_to(p) for p in halls)).position

    def _enough_to_leave(self) -> tuple[int, int]:
        """How many leave our base together: (the first group, later ones)."""
        return config.FOUR_GATE_LEAVE - (self.bot.time >= config.FOUR_GATE_LEAVE_AT), config.FOUR_GATE_PACK

    def _walk(self, pack: list[Unit], goal: Point2) -> None:
        """To the goal together, fighting on the way."""
        middle = Point2.center([u.position for u in pack])
        foes = self._foes(middle, 15)
        if foes:
            self._control(pack, middle, goal, foes, back=self._holds(pack, middle) < self._worth(foes))
            return
        goal = self._by_road(middle, goal)
        for u in pack:
            if u.distance_to(goal) > 2.5:
                u.move(goal)

    def _holds(self, pack: list[Unit], middle: Point2) -> float:
        """How many zerglings the pack holds there: more while they are slow and off their creep, where it can step back and shoot for long."""
        extra = 1.0 if self.bot.has_creep(middle) else config.FOUR_GATE_OPEN_FAST if self.fast_lings else config.FOUR_GATE_OPEN_SLOW
        return extra * self._ours(pack)

    def _ours(self, pack: Iterable[Unit]) -> float:
        """How many zerglings they hold, each of them as healthy as he is."""
        return sum(self._strength_of(u.type_id) * share_left(u) for u in pack)

    def _strength_of(self, kind: U) -> float:
        return HOLDS.get(kind, 0.0)

    @staticmethod
    def _worth(foes: list[Unit]) -> float:
        return their_strength([(e.type_id, share_left(e)) for e in foes])

    def _attack(self, out: list[Unit], all_of_us: int) -> None:
        """The biggest pack leads, the others walk to it."""
        bot = self.bot
        packs = self._leader_first(out)
        ball = packs[0]
        middle = Point2.center([u.position for u in ball])
        ours = self._holds(ball, middle)
        foes = self._foes(middle, 18)
        theirs = self._worth(foes)
        touched = sum(1 for e in foes if e.ground_range < 2 and any(e.distance_to(u) < 2.2 for u in ball))
        hall = self._next_hall(middle)
        # Back to the next Stalkers before they are strong enough. Once fast ones are upon us nobody turns his back on them.
        if not self._may_step_back(middle):
            self._back = False
        elif self._back:
            self._back = theirs > config.FOUR_GATE_COME_BACK * ours and middle.distance_to(self.meeting) > 6
        else:
            self._back = theirs > config.FOUR_GATE_STEP_BACK * ours and touched < 3 and middle.distance_to(self.meeting) > 10
        if bot.time - self._said > 5:
            self._said = bot.time
            self._say("%d of %d together at %s (holds %.0f), %.0f zerglings' worth near, %d on us, base %s%s", len(ball),
                     all_of_us, middle.rounded, ours, theirs, touched, "unknown" if hall is None else f"{hall.rounded} {middle.distance_to(hall):.0f} away",
                     ", stepping back" if self._back else "")
        goal = self.meeting if self._back or not self._together(ball, out, middle) else self._spot_at(hall or bot.enemy_start_locations[0], middle)
        self._control(ball, middle, goal, foes, back=self._back)
        for pack in packs[1:]:
            self._catch_up(pack, middle)

    def _may_step_back(self, middle: Point2) -> bool:
        return True

    def _together(self, ball: list[Unit], out: list[Unit], middle: Point2) -> bool:
        """It goes on from the meeting place once enough of us are there."""
        if not self._gathered and middle.distance_to(self.meeting) < 6:
            now = self.bot.time
            if len(ball) >= config.FOUR_GATE_GO or now >= config.FOUR_GATE_GO_AT and len(ball) >= config.FOUR_GATE_GO - 3:
                self._gathered = True
                self._say("%d of %d are at the meeting place, on to %s", len(ball), len(out), self.thirds[0].rounded)
        return self._gathered

    def _catch_up(self, pack: list[Unit], ball: Point2) -> None:
        """Later ones walk over to the others, but not into a crowd that they can't hold."""
        middle = Point2.center([u.position for u in pack])
        between = [e for e in self._foes(middle, 16) if e.distance_to(ball) > 9]
        if middle.distance_to(ball) > 12 and self._worth(between) > self._holds(pack, middle):
            self._walk(pack, self.home_door)
        else:
            self._walk(pack, ball)

    def _spot_at(self, hall: Point2, middle: Point2) -> Point2:
        """Where the group goes at a base of theirs."""
        return hall

    def _next_hall(self, middle: Point2) -> Point2 | None:
        """Their third base first, also before anybody has seen it, then the closest one on foot. The one we are at until it is dead."""
        halls = list(self._hall_spots)
        third = self.thirds[0]
        if not self._third_gone:
            if any(third.distance_to(p) < 5 for p in halls):
                return third
            if not self.bot.is_visible(third):
                return third
            self._third_gone = True         # looked: nothing there, or not any more
        if not halls:
            return None
        if self.target is not None and any(self.target.distance_to(p) < 3 for p in halls):
            return self.target
        walks = self.bot.army.posts.ground.walks(tuple(middle), [tuple(p) for p in halls])
        self.target = min(zip(walks, halls))[1]
        return self.target

    def _control(self, ball: list[Unit], middle: Point2, goal: Point2, foes: list[Unit], back: bool = False) -> None:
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
        goal = goal if back else self._by_road(middle, goal)
        for u in sorted(ball, key=lambda u: u.weapon_cooldown):
            loaded = u.weapon_cooldown < config.FOUR_GATE_LOADED
            if loaded:
                e = self._target(u, fighters, drones, halls, buildings, taken, now)
                if e is not None:
                    u.attack(e)
                    taken[e.tag] = taken.get(e.tag, 0.0) + self._damage(u, e)
                    continue
            self._place(u, middle, goal, biters, drones, halls, None if loaded and not back else way, spread, back)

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
                self._say("their zerglings are fast now")
        self._seen_at = (here, now)

    def _way_back(self, ball: list[Unit], middle: Point2, biters: list[Unit]) -> Point2 | None:
        """The direction in which the whole group gives way: away from them, and rather towards our next units than into a corner."""
        bot, now = self.bot, self.bot.time
        near = [e for e in biters if e.distance_to(middle) < 13]
        if not near:
            return None
        home = (self.meeting - middle).normalized if self.meeting.distance_to(middle) > 3 else None
        key = min(u.tag for u in ball)
        was, at = self._ways.get(key, (None, -9.0))
        was = was if now - at < 1.5 else None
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
            if was is not None:
                score += 0.4 * (d.x * was.x + d.y * was.y)       # no zigzag
            if score > most:
                best, most = d, score
        if best is not None:
            self._ways[key] = (best, now)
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

        first = [e for e in fighters if self._comes_first(e)]
        for some in (first, drones, [e for e in fighters if e not in first], halls, buildings):
            here = [e for e in some if u.target_in_range(e) and left(e) > 0]
            if here:
                return min(here, key=lambda e: (math.ceil(left(e) / max(1.0, self._damage(u, e))), e.distance_to(u)))
        return None

    def _comes_first(self, e: Unit) -> bool:
        """This fighter is shot before their drones, the others after them."""
        return e.type_id != U.QUEEN

    def _place(self, u: Unit, middle: Point2, goal: Point2, biters: list[Unit], drones: list[Unit], halls: list[Unit], way: Point2 | None,
               spread: float, back: bool) -> None:
        """While the gun reloads."""
        gap = min((e.distance_to(u) - e.radius - u.radius for e in biters), default=99.0)
        if way is not None and gap < (self.keep_fast if self.fast_lings else self.keep):
            to = u.position + way * 3
            if not self.bot.in_pathing_grid(to):
                closest = min(biters, key=u.distance_to)
                to = u.position.towards(closest.position, -2)
            u.move(to)
            return
        ahead = middle.distance_to(goal) - u.distance_to(goal)
        if u.distance_to(middle) > spread and ahead > 0 and not back:
            u.move(middle)
            return
        if not back:
            prey = [w for w in drones if w.distance_to(u) < 8 and w.distance_to(middle) < spread + 6]
            if prey:
                u.move(min(prey, key=u.distance_to).position)
                return
            hall = next((h for h in halls if h.distance_to(goal) < 3), None)
            if hall is not None and u.target_in_range(hall):
                return
        if u.distance_to(goal) > 2:
            u.move(goal)
