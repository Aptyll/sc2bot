"""Opening probe harass and natural block (Noah's request, 2026-12-21).

Two probes leave at the start of the game and go to the enemy's mineral line:

* hit a worker, and when shields run low step out of reach until they regenerate, then come back
  (hit-and-run: never trade the probe, only cost the enemy mining time);
* vs Terran, go for the SCV that is building (the first depot), which stops the building;
* go home for good once the enemy has a unit that can fight (queen, reaper, zergling, zealot,
  adept, ...), when the probe is hurt, or after HARASS_END_TIME.

One of them can first drop a pylon on the enemy natural's townhall spot (NAT_BLOCK). While it
stands, they cannot expand there. A cannon next to it is optional (NAT_CANNON: needs a forge early).

Everything here is measured by the early-game scorecard (enemy workers killed, enemy natural time,
our own income). Toggle with BULWARK_HARASS / BULWARK_NAT_BLOCK / BULWARK_NAT_CANNON = 0 or 1.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.build_read import WORKERS

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

# Enemy units that end the harass when they show up near a harass probe.
HARMLESS = WORKERS | {U.OVERLORD, U.OVERSEER, U.LARVA, U.EGG, U.MULE, U.BROODLING, U.OBSERVER}


def _flag(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    return default if v is None else v not in ("0", "false", "False", "")


class Stage(Enum):
    TRAVEL = "travel"
    BLOCK = "block"      # placing the pylon on their natural
    HIT = "hit"
    REGEN = "regen"      # out of reach, waiting for shields
    DONE = "done"


@dataclass
class Raider:
    tag: int
    stage: Stage
    blocker: bool = False
    regen_since: float = 0.0


class Harass:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        # Decided per enemy race when the game starts (config.OPENING_BY_RACE); env vars force a value.
        self.enabled = False
        self.nat_block = False
        self.nat_cannon = False
        self.gas_steal = False
        self._planned_for = None
        self.gas_steal_done = False
        self.raiders: dict[int, Raider] = {}
        self.sent = False
        self.block_pylon_tag: int | None = None
        self.block_placed_at: float | None = None
        self.block_stood = False
        self.cannon_ordered = False
        self.ended_reason: str | None = None

    # ------------------------------------------------------------------ helpers --
    @property
    def active(self) -> bool:
        return any(r.stage is not Stage.DONE for r in self.raiders.values())

    def wants_forge_early(self) -> bool:
        return self.nat_cannon and self.nat_block and self.block_pylon_tag is not None

    def on_unit_destroyed(self, tag: int) -> None:
        if tag in self.raiders:
            log.info("[%s] harass probe died", self.bot.time_formatted)
            self.raiders.pop(tag)
            self.bot.reserved_workers.discard(tag)
        if tag == self.block_pylon_tag:
            log.info("[%s] natural block pylon destroyed (stood %.0fs)", self.bot.time_formatted,
                     self.bot.time - (self.block_placed_at or self.bot.time))
            self.block_pylon_tag = None

    def _target_main(self) -> Point2:
        return self.bot.scouting.enemy_main_guess

    def _mineral_line(self) -> Point2:
        main = self._target_main()
        minerals = self.bot.mineral_field.closer_than(12, main)
        return minerals.center.towards(main, 2) if minerals else main

    def _fighters_near(self, p: Point2, radius: float) -> Units:
        return self.bot.enemy_units.filter(
            lambda e: e.type_id not in HARMLESS and not e.is_structure and e.distance_to(p) < radius
        )

    # --------------------------------------------------------------------- step --
    def _plan(self) -> None:
        """Pick the opening for the enemy race; re-plan once a Random opponent's race shows up."""
        race = self.bot.enemy_race
        name = race.name if race is not None else "Random"
        if name == self._planned_for:
            return
        harass, block, gas = config.OPENING_BY_RACE.get(name, config.OPENING_BY_RACE["Random"])
        self.enabled = _flag("BULWARK_HARASS", harass)
        self.nat_block = _flag("BULWARK_NAT_BLOCK", block)
        self.gas_steal = _flag("BULWARK_GAS_STEAL", gas)
        self.nat_cannon = _flag("BULWARK_NAT_CANNON", config.NAT_CANNON)
        if self._planned_for is not None:
            log.info("[%s] enemy is %s: opening raid harass=%s block=%s gas=%s", self.bot.time_formatted, name,
                     self.enabled, self.nat_block, self.gas_steal)
            if not self.enabled and not (self.nat_block and self.block_placed_at is None):
                for r in self.raiders.values():
                    probe = self.bot.workers.find_by_tag(r.tag)
                    if probe is not None and r.stage is not Stage.DONE:
                        self._finish(r, probe, f"not worth it vs {name}")
        self._planned_for = name

    async def step(self) -> None:
        bot = self.bot
        self._plan()
        if not self.sent and not self.enabled and not self.nat_block:
            return
        if not self.sent:
            self._send()
            return
        for r in list(self.raiders.values()):
            probe = bot.workers.find_by_tag(r.tag)
            if probe is None:
                continue
            if r.stage is Stage.DONE:
                continue
            await self._act(r, probe)
        self._pylon_bookkeeping()
        await self._cannon()

    def _send(self) -> None:
        bot = self.bot
        count = config.HARASS_PROBES if self.enabled else 1
        target = self._target_main()
        for i in range(count):
            w = bot.economy.pick_worker(target)
            if w is None:
                break
            bot.reserved_workers.add(w.tag)
            blocker = self.nat_block and i == 0
            self.raiders[w.tag] = Raider(w.tag, Stage.BLOCK if blocker else Stage.TRAVEL, blocker=blocker)
        self.sent = True
        log.info("[%s] opening raid: %d probe(s), harass=%s nat_block=%s", bot.time_formatted,
                 len(self.raiders), self.enabled, self.nat_block)

    def _finish(self, r: Raider, probe: Unit, why: str) -> None:
        r.stage = Stage.DONE
        self.bot.reserved_workers.discard(r.tag)
        probe.move(self.bot.start_location)  # economy picks it up again on the way home
        if self.ended_reason is None:
            self.ended_reason = why
        log.info("[%s] harass probe going home: %s", self.bot.time_formatted, why)

    async def _act(self, r: Raider, probe: Unit) -> None:
        bot = self.bot
        if r.stage is Stage.BLOCK:
            await self._block(r, probe)
            return
        if not self.enabled:
            self._finish(r, probe, "blocker done")
            return
        if bot.time > config.HARASS_END_TIME:
            self._finish(r, probe, "time")
            return
        if probe.health < config.HARASS_MIN_HP:
            self._finish(r, probe, "hurt")
            return
        fighters = self._fighters_near(probe.position, 14)
        if fighters:
            self._finish(r, probe, f"{fighters.first.type_id.name} arrived")
            return

        line = self._mineral_line()
        if r.stage is Stage.TRAVEL:
            if probe.distance_to(line) < 8:
                r.stage = Stage.HIT
            else:
                probe.move(line)
                return
        if self.gas_steal and not self.gas_steal_done and probe.distance_to(line) < 14 and self._steal_gas(probe):
            return

        enemy_workers = bot.enemy_units.of_type(WORKERS).closer_than(12, probe)
        chasers = enemy_workers.filter(lambda e: e.is_attacking or e.distance_to(probe) < 1.5)
        if r.stage is Stage.HIT:
            if probe.shield <= config.HARASS_REGEN_BELOW or chasers.amount >= 3:
                r.stage = Stage.REGEN
                r.regen_since = bot.time
            else:
                target = self._pick_target(probe, enemy_workers)
                if target is None:
                    probe.move(line)
                elif probe.weapon_cooldown == 0:
                    probe.attack(target)
                else:
                    # Between swings, keep moving with the target instead of standing in the pile.
                    probe.move(target.position)
                return
        if r.stage is Stage.REGEN:
            if probe.shield >= probe.shield_max - 1 and bot.time - r.regen_since > 2:
                r.stage = Stage.HIT
                return
            # Step away from whatever is closest, around the edge of their base.
            threats = enemy_workers or bot.enemy_units.closer_than(8, probe)
            if threats:
                away = probe.position.towards(threats.closest_to(probe).position, -4)
                probe.move(away)
            elif probe.distance_to(line) < 9:
                probe.move(line.towards(self._target_main(), -10))

    def _steal_gas(self, probe: Unit) -> bool:
        """Take one of their geysers: delays their gas, so the units that end the raid come later."""
        bot = self.bot
        if bot.time > config.GAS_STEAL_LATEST:
            self.gas_steal_done = True
            return False
        taken = bot.enemy_structures.of_type({U.EXTRACTOR, U.REFINERY, U.ASSIMILATOR, U.EXTRACTORRICH,
                                              U.REFINERYRICH, U.ASSIMILATORRICH})
        geysers = bot.vespene_geyser.closer_than(12, self._target_main()).filter(
            lambda g: not taken.closer_than(1, g)
        )
        if not geysers:
            self.gas_steal_done = True
            return False
        if not bot.can_afford(U.ASSIMILATOR):
            return False
        probe.build_gas(geysers.closest_to(probe))
        self.gas_steal_done = True
        log.info("[%s] gas steal ordered", bot.time_formatted)
        return True

    def _pick_target(self, probe: Unit, workers: Units) -> Unit | None:
        if not workers:
            return None
        # Terran: the SCV building something (first depot) is the best target: hitting it stops the build.
        builders = workers.filter(lambda w: w.is_constructing_scv)
        if builders:
            return builders.closest_to(probe)
        # Otherwise the weakest worker in reach, so hits add up to kills.
        near = workers.closer_than(4, probe)
        pool = near or workers
        return min(pool, key=lambda w: (w.health + w.shield, w.distance_to(probe)))

    # ---------------------------------------------------------------- nat block --
    async def _block(self, r: Raider, probe: Unit) -> None:
        bot = self.bot
        nat = bot.scouting.enemy_natural()
        if nat is None or self.block_placed_at is not None:
            r.stage = Stage.TRAVEL if self.enabled else Stage.DONE
            if r.stage is Stage.DONE:
                self._finish(r, probe, "blocker done")
            return
        # Already taken: nothing to block.
        if bot.enemy_structures.filter(lambda s: s.distance_to(nat) < 4):
            log.info("[%s] natural already taken, no block", bot.time_formatted)
            self.block_placed_at = bot.time
            return
        if probe.distance_to(nat) > 2:
            # Stand on the spot before ordering: the money is only taken when the pylon is placed, so an
            # order given from far away lost the money race to probes and gateways at home and failed.
            probe.move(nat)
            return
        if bot.can_afford(U.PYLON):
            # The townhall spot is a half-grid point, which a 2x2 pylon can't sit on: take the nearest
            # valid spot. Anything within ~2 of the center still blocks the 5x5 townhall footprint.
            pos = await bot.find_placement(U.PYLON, nat.rounded, max_distance=2, placement_step=1)
            if pos is None:
                log.info("[%s] no spot for the natural block pylon", bot.time_formatted)
                self.block_placed_at = bot.time
                return
            probe.build(U.PYLON, pos)
            self.block_placed_at = bot.time
            log.info("[%s] block pylon at %s, nat %s, probe at %s, minerals %d", bot.time_formatted, pos, nat,
                     probe.position.rounded, bot.minerals)
            log.info("[%s] natural block pylon ordered at %s", bot.time_formatted, nat.rounded)

    def _pylon_bookkeeping(self) -> None:
        if self.block_placed_at is None or self.block_pylon_tag is not None or self.block_stood:
            return
        nat = self.bot.scouting.enemy_natural()
        if nat is None:
            return
        pylons = self.bot.structures(U.PYLON).closer_than(3, nat)
        if pylons:
            self.block_pylon_tag = pylons.first.tag
            self.block_stood = True  # once it has stood, a destroyed pylon is not replaced
            log.info("[%s] natural block pylon is down", self.bot.time_formatted)
        elif self.bot.time - self.block_placed_at > 25 and not self.bot.already_pending(U.PYLON):
            # The order never turned into a pylon (probe chased off, spot blocked): try again once.
            log.info("[%s] natural block pylon did not appear, retrying", self.bot.time_formatted)
            self.block_placed_at = None
            for r in self.raiders.values():
                if r.blocker and r.stage is not Stage.DONE:
                    r.stage = Stage.BLOCK

    async def _cannon(self) -> None:
        bot = self.bot
        if not self.nat_cannon or self.cannon_ordered or self.block_pylon_tag is None:
            return
        pylon = bot.structures.find_by_tag(self.block_pylon_tag)
        if pylon is None or not pylon.is_ready or not bot.structures(U.FORGE).ready:
            return
        if not bot.can_afford(U.PHOTONCANNON):
            return
        pos = await bot.find_placement(U.PHOTONCANNON, pylon.position.towards(bot.start_location, 2), max_distance=4)
        worker = bot.economy.pick_worker(pylon.position) if pos else None
        if worker is not None and pos is not None:
            worker.build(U.PHOTONCANNON, pos)
            self.cannon_ordered = True
            log.info("[%s] natural block cannon ordered", bot.time_formatted)
