"""Warp prism worker transfers.

When a new nexus finishes, up to 8 probes are moved there by warp prism
instead of walking. Two modes (config.PRISM_TRANSFER_MODE):

ferry
    The prism flies to the probes, loads them from range (the pickup range
    means the probes do not have to walk all the way to it), flies in a straight
    line over cliffs and drops them right at the new mineral line.

leapfrog ("in and out")
    The prism drops the probes, flies ahead, and re-loads them from max range,
    over and over. Each re-load "teleports" the probes forward by the pickup
    range.

Honest note on leapfrog: on paper it is not faster than ferrying. While the
probes walk, the prism only pulls ahead at (prism speed - probe speed), and
the distance gained per cycle works out to exactly what carrying them would
have covered in the same time (see geometry.leapfrog_travel_time and its
test). Real command and unload delays make it a little slower. The win of
the prism comes from the pickup range at the start, the straight air path,
and dropping right on the patches. Leapfrog is kept so it can be measured in
real games: every transfer logs its distance and time.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING

from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit

from bot import config
from bot.front_prism import FrontPrism
from bot.geometry import leapfrog_hop_point

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

TRANSFER_TIMEOUT = 60.0


class Stage(Enum):
    PICKUP = 1
    FLY = 2
    LEAP_WALK = 3
    DROP = 4


@dataclass
class Transfer:
    workers: set[int]
    nexus: int
    destination: Point2
    started: float
    ground_distance: float
    stage: Stage = Stage.PICKUP
    stage_since: float = 0.0
    loaded_once: set[int] = field(default_factory=set)


class PrismLogistics:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.prism_tag: int | None = None
        self.job: Transfer | None = None
        self.history: list[dict] = []          # measurements for tuning
        self._pending_targets: list[int] = []  # nexus tags that just finished
        self.front = FrontPrism(bot)           # between transfers it flies with our attacks

    # ---------------------------------------------------------------- events --
    def on_nexus_complete(self, nexus: Unit) -> None:
        if nexus.distance_to(self.bot.start_location) > 5:
            self._pending_targets.append(nexus.tag)

    def on_unit_destroyed(self, tag: int) -> None:
        if tag == self.prism_tag:
            self.prism_tag = None
            if self.job is not None:
                self._finish("prism died")
        if self.job is not None:
            self.job.workers.discard(tag)

    # ------------------------------------------------------------------ step --
    @property
    def prism(self) -> Unit | None:
        bot = self.bot
        if self.prism_tag is not None:
            p = bot.units.find_by_tag(self.prism_tag)
            if p is not None:
                return p
        prisms = bot.units({U.WARPPRISM, U.WARPPRISMPHASING}).filter(lambda u: not u.is_hallucination)
        if prisms:
            self.prism_tag = prisms.first.tag
            return prisms.first
        return None

    async def step(self) -> None:
        prism = self.prism
        if prism is None:
            self._pending_targets.clear()
            self.front.gone()
            return
        if self.job is None and self.front.step(prism):
            self._pending_targets.clear()      # it is far away
            return
        if prism.type_id == U.WARPPRISMPHASING:
            prism(AbilityId.MORPH_WARPPRISMTRANSPORTMODE)
            return
        if self.job is None and self._pending_targets:
            await self._start_job(self._pending_targets.pop(0), prism)
        if self.job is None:
            self._idle(prism)
            return
        if self.bot.time - self.job.started > TRANSFER_TIMEOUT:
            self._finish("timeout")
            return
        self._run(prism)

    # ------------------------------------------------------------- planning --
    async def _start_job(self, nexus_tag: int, prism: Unit) -> None:
        bot = self.bot
        target = bot.townhalls.ready.find_by_tag(nexus_tag)
        if target is None:
            return
        if self._raid_at(nexus_tag):
            self._pending_targets.append(nexus_tag)      # when it is over
            return
        # Source: the base with the most probes on minerals (not the new one).
        best_src, best_workers = None, []
        for th in bot.townhalls.ready:
            if th.tag == nexus_tag:
                continue
            ws = bot.economy.workers_at_base(th.tag)
            if len(ws) > len(best_workers):
                best_src, best_workers = th, ws
        if best_src is None:
            return
        surplus = len(best_workers) - 12  # leave the old base mining well
        count = min(config.PRISM_CAPACITY, max(0, surplus))
        if count < 3:
            return
        # From edge to edge: the middle of a nexus is not walkable, so the game answered "no way" for every
        # transfer and the prism never carried a single probe.
        ground = await bot.client.query_pathing(best_src.position.towards(target.position, 4),
                                                target.position.towards(best_src.position, 4))
        ground = None if ground is None else ground + 8
        air = best_src.distance_to(target)
        if ground is None or ground < config.PRISM_MIN_GROUND_DISTANCE or ground - air < config.PRISM_MIN_SAVING:
            log.info("[%s] prism transfer skipped: ground %.0f vs air %.0f", bot.time_formatted, ground or -1, air)
            return
        units = [bot.workers.find_by_tag(t) for t in best_workers]
        units = [u for u in units if u is not None and not u.is_carrying_resource]
        units.sort(key=lambda u: u.distance_to(prism))
        chosen = {u.tag for u in units[:count]}
        if len(chosen) < 3:
            return
        bot.reserved_workers.update(chosen)
        self.job = Transfer(chosen, nexus_tag, self._drop_point(target), bot.time, ground)
        log.info("[%s] prism transfer of %d probes, ground path %.0f, mode %s",
                 bot.time_formatted, len(chosen), ground, config.PRISM_TRANSFER_MODE)

    def _drop_point(self, nexus: Unit) -> Point2:
        """In its mineral line."""
        minerals = self.bot.mineral_field.closer_than(10, nexus)
        return minerals.center.towards(nexus.position, 2.5) if minerals else nexus.position

    def _raid_at(self, nexus_tag: int) -> bool:
        eco = self.bot.economy
        return nexus_tag in eco.closed | eco.raided or self.bot.townhalls.find_by_tag(nexus_tag) is None

    def _turn_back(self, prism: Unit, walking: list[Unit], aboard: set[int]) -> None:
        """Enemies where the probes were going: those aboard go to the closest base without any, the others stay."""
        job = self.job
        assert job is not None
        quiet = [h for h in self.bot.townhalls.ready if not self._raid_at(h.tag)]
        if not aboard or not quiet:
            self._finish("raid at the new base")
            return
        for w in walking:
            job.workers.discard(w.tag)
            self.bot.reserved_workers.discard(w.tag)
            w.stop()
        nexus = min(quiet, key=lambda h: h.distance_to(prism))
        job.nexus, job.destination = nexus.tag, self._drop_point(nexus)
        log.info("[%s] prism transfer turns back, enemies at the new base", self.bot.time_formatted)
        self._set_stage(Stage.FLY)

    # ------------------------------------------------------------ execution --
    def _workers(self) -> list[Unit]:
        assert self.job is not None
        return [w for t in self.job.workers if (w := self.bot.workers.find_by_tag(t)) is not None]

    def _run(self, prism: Unit) -> None:
        job = self.job
        assert job is not None
        walking = self._workers()
        aboard = prism.passengers_tags & job.workers
        if self._raid_at(job.nexus):
            self._turn_back(prism, walking, aboard)
            if self.job is None:
                return

        if job.stage is Stage.PICKUP:
            waited = self.bot.time - job.started
            if aboard and (not walking or waited > 15):
                # Anyone still walking after 15s is left behind and goes back to mining.
                for w in walking:
                    job.workers.discard(w.tag)
                    self.bot.reserved_workers.discard(w.tag)
                    w.stop()
                self._set_stage(Stage.FLY if config.PRISM_TRANSFER_MODE == "ferry" else Stage.DROP)
                return
            center = Point2.center([w.position for w in walking]) if walking else prism.position
            # Meet in the middle: probes walk to the prism, the prism flies to them.
            for w in walking:
                w.move(prism.position)
            self._load_in_range(prism, walking)
            if prism.distance_to(center) > 1:
                prism.move(center)
            return

        if job.stage is Stage.FLY:
            if aboard:
                prism(AbilityId.UNLOADALLAT_WARPPRISM, job.destination)
            else:
                self._finish("arrived")
            return

        # leapfrog
        if prism.distance_to(job.destination) < config.PRISM_LOAD_RANGE and not walking:
            self._set_stage(Stage.FLY)
            return
        if job.stage is Stage.DROP:
            if aboard:
                prism(AbilityId.UNLOADALLAT_WARPPRISM, prism.position)
            elif self.bot.time - job.stage_since > 1.0:  # give a just-issued load time to land
                self._set_stage(Stage.LEAP_WALK)
            return
        if job.stage is Stage.LEAP_WALK:
            if not walking:
                self._set_stage(Stage.DROP if aboard else Stage.FLY)
                return
            for w in walking:
                w.move(job.destination)
            front = min(walking, key=lambda w: w.distance_to(job.destination))
            if front.distance_to(job.destination) <= config.PRISM_LOAD_RANGE:
                self._finish("arrived")
                return
            hop = leapfrog_hop_point(front.position, job.destination)
            if prism.distance_to(hop) > 1:
                prism.move(hop)
            elif any(w.distance_to(prism) <= config.PRISM_LOAD_RANGE for w in walking):
                self._load_in_range(prism, walking)
                self._set_stage(Stage.DROP)

    def _set_stage(self, stage: Stage) -> None:
        assert self.job is not None
        self.job.stage = stage
        self.job.stage_since = self.bot.time

    @staticmethod
    def _load_in_range(prism: Unit, workers: list[Unit]) -> None:
        first = True
        for w in workers:
            if w.distance_to(prism) <= config.PRISM_LOAD_RANGE:
                prism(AbilityId.LOAD_WARPPRISM, w, queue=not first)
                first = False

    def _finish(self, reason: str) -> None:
        job = self.job
        if job is None:
            return
        bot = self.bot
        for t in job.workers:
            bot.reserved_workers.discard(t)
            w = bot.workers.find_by_tag(t)
            if w is not None:
                w.stop()  # idle -> economy assigns it to the closest base with room
        prism = self.prism
        if prism is not None and prism.passengers_tags:
            prism(AbilityId.UNLOADALLAT_WARPPRISM, prism.position)
        took = bot.time - job.started
        self.history.append({
            "mode": config.PRISM_TRANSFER_MODE,
            "ground_distance": round(job.ground_distance, 1),
            "seconds": round(took, 1),
            "result": reason,
            "probes": len(job.workers),
        })
        log.info("[%s] prism transfer %s after %.1fs (ground path %.0f)", bot.time_formatted, reason, took, job.ground_distance)
        self.job = None

    def _idle(self, prism: Unit) -> None:
        """Park the prism behind the main mineral line, out of harm's way."""
        bot = self.bot
        minerals = bot.mineral_field.closer_than(10, bot.start_location)
        spot = minerals.center.towards(bot.start_location, -4) if minerals else bot.start_location
        if prism.distance_to(spot) > 3 and not prism.is_moving:
            prism.move(spot)
