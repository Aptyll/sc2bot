"""BulwarkBot: macro Protoss that is safe early and attacks from the mid game.

Game plan in one line: out-mine the opponent (speed mining, perfect
saturation, warp prism transfers), scout with hallucinated phoenixes, hold
early attacks at home, and from about 10:00 keep striking the enemy's outer
bases (bot/strike.py).
"""

from __future__ import annotations

import gc
import json
import logging
import os
import time
from collections import Counter

from sc2.bot_ai import BotAI
from sc2.data import ActionResult, Race, Result
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId
from sc2.unit import Unit
from sc2.unit_command import UnitCommand

from bot import config
from bot.airsupport import AirSupport
from bot.army import Army
from bot.base_spots import repair_base_spots
from bot.build_read import WORKERS
from bot.compat import harden_game_data
from bot.defense import StaticDefense
from bot.buried import Buried
from bot.dodge import Dodge
from bot.early_positions import EarlyPositions
from bot.economy import Economy
from bot.four_gate import FourGate
from bot.glaives import Glaives
from bot.gate import Gate
from bot.hunters import Hunters
from bot.macro import Macro
from bot.midgame import Evidence, MidgamePlan, make_plan, tech_on
from bot.prism import PrismLogistics
from bot import pvp, pvt
from bot.nova import Nova
from bot.orders import settle
from bot.parts import asking, part
from bot.probe_safety import ProbeSafety
from bot.pvz import LURKERS, THEIR_FLYERS, Situation, ZergPlan, ZergWatch, air_share, make_zerg_plan, roach_share
from bot.recon import GUARD_TARGETS, Recon
from bot.scouting import Scouting
from bot.templar import TemplarControl
from bot.third_base import ThirdBaseTaker
from bot.unblock import Unblock
from bot.wall_planner import gate_plan, main_layout_plan, natural_wall_plan, our_natural

log = logging.getLogger(__name__)


class BulwarkBot(BotAI):
    NAME = "Bulwark"

    def __init__(self) -> None:
        super().__init__()
        self.reserved_workers: set[int] = set()
        self.reserve_minerals = 0
        self.reserve_vespene = 0
        self.scouting = Scouting(self)
        self.recon = Recon(self)
        self.hunters = Hunters(self)
        self.templar = TemplarControl(self)
        self.nova = Nova(self)          # Disruptors
        self.air = AirSupport(self)     # Void Rays and Carriers
        self.evidence = Evidence()      # most of each enemy unit seen at once
        self.midgame = MidgamePlan()    # extra tech wanted on top of the stalker core
        self.pvp: pvp.PvpPlan | None = None    # the army against Protoss; None against the other races
        self._pvp_memory = pvp.Memory()
        self.pvz: ZergPlan | None = None     # colossi and flyers beside the stalkers, only against Zerg
        self._zerg_watch = ZergWatch()
        self._zerg_plans: set[ZergPlan] = set()
        self.pvt: pvt.TerranPlan | None = None     # colossi and immortals beside the stalkers, only against Terran
        self._pvt_memory = pvp.Memory()
        self.economy = Economy(self)
        self.safety = ProbeSafety(self)
        self.prism = PrismLogistics(self)
        self.enemy_workers_killed = 0
        self.probes_lost = 0
        self._my_worker_tags: set[int] = set()
        self.defense = StaticDefense(self)
        self.early = EarlyPositions(self)
        self.gate = Gate(self)
        self.four_gate = (Glaives if config.EARLY_PLAN == "glaives" else FourGate)(self)     # an early attack, against a few opponents
        self.army = Army(self)
        self.macro = Macro(self)
        self.third_base = ThirdBaseTaker(self)
        self.unblock = Unblock(self)
        self.buried = Buried(self)     # burrowed lurkers no observer sees
        self.dodge = Dodge(self)
        self.timeline: list[dict] = []
        self.errors: dict[str, int] = {}
        self._next_stats = 60.0
        self.new_second = False   # see _tick()
        self._second = -1
        self._loop = 0
        self.late_looks = 0       # at normal speed: how often the game was further than the next look when we were done thinking
        self.orders_late = False  # normal speed: orders show only after a look or two (set in on_start)
        self._spent_at = -99      # game loop of the last look at which we ordered buildings, units or upgrades
        self.wall = None          # bot/wall.py WallPlan for our natural, computed at game start
        self.natural = None
        self.layout = None        # bot/layout.py Layout of our main, computed at game start

    async def on_before_start(self) -> None:
        """At normal speed the game runs on while on_start plans for one to three seconds: put the probes to work first."""
        if not self.realtime:
            return
        await self._run("first orders", self.economy.step)
        for nexus in self.townhalls:
            nexus.train(U.PROBE)
        await self._do_actions(self.actions)
        self.actions.clear()

    async def on_start(self) -> None:
        self.client.game_step = 2  # act every 2 game frames (~11 times per game second)
        self.orders_late = self.realtime
        harden_game_data(self.game_data)
        if config.REPAIR_BASE_SPOTS:
            try:
                await repair_base_spots(self)  # first: everything below plans around the base spots
            except Exception:
                log.exception("checking the base spots failed; using them as they are")
        self.scouting.on_start()
        try:
            t0 = time.perf_counter()
            self.wall, self.natural = natural_wall_plan(self)
            w = self.wall
            log.info("natural wall: %s (%.0f ms)", "none" if w is None else
                     f"choke {w.width} cells, {len(w.buildings)} buildings, gap {len(w.gap)}, pylon {w.pylon}",
                     (time.perf_counter() - t0) * 1000)
        except Exception:
            log.exception("wall planning failed; building without a wall")
            self.wall, self.natural = None, our_natural(self)
        if config.GATE and self.enemy_race in (Race.Zerg, Race.Random):
            try:
                t0 = time.perf_counter()
                self.gate.plan = gate_plan(self, self.wall)
                log.info("gate: %s (%.0f ms)", self.gate.plan or "none", (time.perf_counter() - t0) * 1000)
            except Exception:
                log.exception("planning the gate failed; a zergling flood meets the open entrance")
        try:
            self.third_base.on_start()
        except Exception:
            log.exception("third base planning failed; taking the closest base instead")
        try:
            t0 = time.perf_counter()
            self.layout = main_layout_plan(self)
            log.info("main layout: %s (%.0f ms)", "none" if self.layout is None else
                     f"{len(self.layout.buildings)} building spots in {len(self.layout.blocks)} blocks",
                     (time.perf_counter() - t0) * 1000)
        except Exception:
            log.exception("layout planning failed; placing buildings one by one")
            self.layout = None
        self.defense.on_start()
        try:
            self.early.on_start()
        except Exception:
            log.exception("early positions failed; the army uses its plain rally point")
        try:
            t0 = time.perf_counter()
            self.scouting.scout.on_start()  # needs our natural, to find theirs
            log.info("probe scout planned (%.0f ms)", (time.perf_counter() - t0) * 1000)
        except Exception:
            log.exception("planning the probe scout failed; no early scouting")
        self.four_gate.on_start()
        log.info("Bulwark starting on %s vs %s", self.game_info.map_name, self.enemy_race)
        # What exists now stays for the whole game. Python's garbage collection went through all of it again and again:
        # a pause of 30 to 45 ms, half of the time between two looks at normal speed.
        gc.unfreeze()   # a second game in the same process
        gc.collect()
        gc.freeze()

    def _tick(self) -> None:
        """new_second is True about once a second, for things that are too slow for every step.

        Don't check `game_loop % n == 0` for that: at normal game speed steps skip loops, and once the loop number is odd
        it can stay odd for minutes.
        """
        loop = self.state.game_loop
        self.new_second, self._second = loop // 22 != self._second, loop // 22
        if self.realtime and 0 < self._loop < loop - self.client.game_step:
            self.late_looks += 1
        self._loop = loop

    def _reserve(self) -> None:
        """What units and extras must leave for the building or upgrade that macro is saving for."""
        saving = self.macro.saving_for
        if saving is not None:
            cost = self.calculate_cost(saving)
            self.reserve_minerals, self.reserve_vespene = cost.minerals, cost.vespene
        else:
            self.reserve_minerals = self.reserve_vespene = 0
        if self.macro.gas_for_blink:
            self.reserve_vespene = max(self.reserve_vespene, self.calculate_cost(UpgradeId.BLINKTECH).vespene)
        if self.macro.tempest_due():
            cost = self.calculate_cost(U.TEMPEST)
            self.reserve_minerals = max(self.reserve_minerals, cost.minerals)
            self.reserve_vespene = max(self.reserve_vespene, cost.vespene)
        if self.macro.last_probes():
            self.reserve_minerals += 50

    async def on_step(self, iteration: int) -> None:
        # python-sc2 gives up the game on any error that gets out of here or out of the on_... functions below.
        # So each part runs isolated: a bug in one logs an error instead of losing the game.
        self._tick()
        self._my_worker_tags = set(self.workers.tags)
        await self._run("four_gate", self.four_gate.hide)  # our gas buildings in their main are no base of ours
        await self._run("memory", self.scouting.update_memory)
        await self._run("unblock", self.unblock.look)      # before the build read, which takes a pylon at our natural for a proxy
        await self._run("midgame", self._plan_midgame)
        await self._run("reserve", self._reserve)

        # Order matters.
        await self._run("templar", self.templar.merge)     # spent templar become archons; before army, which moves the rest
        await self._run("buried", self.buried.update)
        await self._run("army", self.army.step)            # may pull workers for defense
        await self._run("unblock", self.unblock.step)      # probes that clear the spot of our second nexus
        await self._run("prism", self.prism.step)          # may reserve workers for a transfer
        await self._run("scouting", self.scouting.step)    # probe scout
        await self._run("recon", self.recon.step)          # hallucinated phoenix rotation, phoenix guards
        await self._run("hunters", self.hunters.step)      # phoenix hunting group
        await self._run("third_base", self.third_base.step)  # probes that open a mineral wall
        await self._run("safety", self.safety.step)        # which mineral lines are too dangerous right now
        await self._run("economy", self.economy.step)      # every remaining probe mines (speed mining)
        await self._spend()
        await self._run("worms", self.army.worms.focus)    # whoever is next to an open nydus worm shoots it
        await self._run("nova", self.nova.step)            # disruptor shots, whatever the army told them
        await self._run("nest", self.army.rush.nest.step)  # nobody goes under their cannons alone
        await self._run("buried", self.buried.step)        # nobody waits in the reach of lurkers we can't see
        await self._run("dodge", self.dodge.step)          # last: gets units out of storms and shots, whatever they were told
        if self.time >= self._next_stats:
            self._next_stats += 60
            await self._run("stats", self._log_stats)

    async def _do_actions(self, actions: list[UnitCommand], prevent_double: bool = True) -> list[ActionResult] | None:
        """python-sc2 sends the orders of a look with this."""
        if prevent_double and config.LAST_ORDER_COUNTS:
            actions = settle(actions)
        return await super()._do_actions(actions, prevent_double)

    async def _spend(self) -> None:
        """Probes, buildings, upgrades, units. At normal speed we wait until the last orders show.

        With a human in the game an order shows 2 to 4 loops after we gave it, and we look every 2. So everything was
        ordered twice: a second probe waited in nearly every nexus, paid for and not started, and at 7:00 we had 5 probes
        fewer than in the same game step by step.
        """
        if self.orders_late and self.state.game_loop - self._spent_at < config.ORDERS_SHOW_AFTER:
            return
        given = len(self.actions)
        await self._run("macro", self.macro.step)          # probes, pylons, buildings, upgrades, chrono
        await self._run("defense", self.defense.step)      # cannons and batteries
        await self._run("production", self.army.produce)   # spend the rest on gateway units
        if len(self.actions) > given:
            self._spent_at = self.state.game_loop

    def _log_stats(self) -> None:
        self.timeline.append(self.stats())
        log.info("[%s] stats %s", self.time_formatted, self.timeline[-1])

    @property
    def midgame_tech(self) -> bool:
        return tech_on(self.enemy_race.name if self.enemy_race else None)

    def _plan_against_zerg(self) -> None:
        """Which colossi and flyers we want by now (bot/pvz.py)."""
        seen = self.scouting.snapshot()
        self._zerg_watch.update(seen.units)
        have = {t: self.units(t).filter(lambda u: not u.is_hallucination).amount for t in (U.VOIDRAY, U.CARRIER)}
        ground = self.army.army_supply() - 4 * have[U.VOIDRAY] - 6 * have[U.CARRIER]
        plan = make_zerg_plan(Situation(
            time=self.time, workers=self.workers.amount, ground_supply=ground,
            calm=not self.macro.under_threat() and not self.macro.losing_early(),
            gas=self.vespene, roach_share=roach_share(seen.units),
            anti_air=self._zerg_watch.anti_air(seen.structures),
            their_flyers=any(t in self.scouting.first_seen for t in THEIR_FLYERS),
            stargates=self.structures(U.STARGATE).ready.amount, beacon=bool(self.structures(U.FLEETBEACON).ready),
            void_rays=have[U.VOIDRAY], carriers=have[U.CARRIER], air_share=air_share(seen.units),
            bay=self.macro.count(U.ROBOTICSBAY) > 0, colossi=round(self.macro.colossi()),
            den=any(t in self.scouting.first_seen for t in LURKERS | {U.HYDRALISKDEN})))
        if plan not in self._zerg_plans:       # it goes back and forth with the gas in the bank: log each one once
            self._zerg_plans.add(plan)
            log.info("[%s] against Zerg: %s (roaches %.2f, anti-air %.0f)", self.time_formatted, plan,
                     roach_share(seen.units), self._zerg_watch.anti_air(seen.structures))
        self.pvz = plan

    def _plan_midgame(self) -> None:
        """Decide the extra tech about once a second."""
        if not self.new_second:
            return
        if config.PVP_ARMY and self.enemy_race is Race.Protoss:
            self._plan_pvp()
        if config.PVZ and self.enemy_race is Race.Zerg and self.time >= config.PVZ_FROM:
            self._plan_against_zerg()
        if config.PVT_ROBO and self.enemy_race is Race.Terran and self.time >= config.PVT_FROM:
            self._plan_pvt()
        if not self.midgame_tech:
            return
        seen = self.scouting.snapshot()
        self.evidence.update(seen.units)
        plan = make_plan(self.evidence, seen.structures, self.midgame)
        if (plan.immortals, plan.templar, plan.hunters) != (self.midgame.immortals, self.midgame.templar, self.midgame.hunters):
            log.info("[%s] mid-game tech: %d immortals, templar %s, %d phoenix hunters (%s)", self.time_formatted,
                     plan.immortals, "yes" if plan.templar else "no", plan.hunters, plan.why)
        self.midgame = plan

    def _plan_pvp(self) -> None:
        seen = self.scouting.snapshot()
        self._pvp_memory.update(self.time, seen.units)
        plan = pvp.plan(self.time, self.townhalls.amount, self._pvp_memory.peak(), seen.structures, self.pvp)
        if plan != self.pvp:
            log.info("[%s] army against Protoss: %d robos, %d immortals, %d disruptors, %s%s", self.time_formatted,
                     plan.robos, plan.immortals, plan.disruptors,
                     ", ".join(f"{v:.0%} {k}s" for k, v in plan.mix.items()), " (they fly)" if plan.air else "")
        self.pvp = plan

    def _plan_pvt(self) -> None:
        self._pvt_memory.update(self.time, self.scouting.snapshot().units)
        macro = self.macro
        danger = macro.under_threat() or macro.units_first()
        enough = config.PVT_TECH_ARMY if config.PVT_EARLY else config.PVT_ROBO_ARMY
        calm = not macro.no_time_for_colossi() and (not danger or self.army.army_supply() >= enough and macro.time_for_splash())
        plan = pvt.plan(self.time, self.townhalls.amount, self.army.army_supply(), calm, self._pvt_memory.peak(), self.pvt)
        if plan != self.pvt:
            log.info("[%s] against Terran: %s", self.time_formatted, plan)
        self.pvt = plan

    async def _run(self, name: str, fn) -> None:
        before = self.errors.get(name, 0)
        await asking(self, name, fn)
        if name == "army" and self.errors.get(name, 0) > before:
            part(self, "army_trouble", self.army.in_trouble, self.errors[name])

    def failed(self, name: str) -> int:
        """For whoever just caught an error in that part (bot/parts.py). Returns how often it has failed in this game."""
        self.errors[name] = self.errors.get(name, 0) + 1
        if self.errors[name] <= 3 or self.errors[name] % 500 == 0:
            log.exception("[%s] error in %s (count %d)", self.time_formatted, name, self.errors[name])
        if os.environ.get("BULWARK_STRICT"):
            raise
        return self.errors[name]

    def can_spend(self, type_id) -> bool:
        """Affordable and still leaves the money macro is saving for (a nexus, gateway or tech)."""
        if not self.can_afford(type_id):
            return False
        if self.macro.saving_for == type_id:
            return True
        cost = self.calculate_cost(type_id)
        # What costs no gas can't take any: with 80 gas held back for an immortal, 12 warpgates stood idle on 6,000 minerals.
        gas_left = not cost.vespene or self.vespene - cost.vespene >= self.reserve_vespene
        return self.minerals - cost.minerals >= self.reserve_minerals and gas_left

    def has_ability(self, ability) -> bool:
        """True if the connected game client knows this ability (older clients lack some)."""
        return ability.value in self.game_data.abilities

    def stats(self) -> dict:
        sc = self.state.score
        return {
            "t": round(self.time),
            "workers": self.workers.amount,
            "bases": self.townhalls.ready.amount,
            "supply": self.supply_used,
            "army_supply": self.army.army_supply(),
            "income_m": round(sc.collection_rate_minerals),
            "income_g": round(sc.collection_rate_vespene),
            "gas_probes": [len(self.economy.gas_of), self.macro.live_gases()],
            "collected": round(sc.collected_minerals + sc.collected_vespene),
            "killed": round(sc.killed_value_units + sc.killed_value_structures),
            "lost": round(sc.lost_minerals_army + sc.lost_vespene_army + sc.lost_minerals_economy + sc.lost_vespene_economy),
            "idle_prod": round(sc.idle_production_time),
            "bank": [self.minerals, self.vespene],
            "gates": self.structures({U.GATEWAY, U.WARPGATE}).amount,
            "units_first": round(self.macro.units_first_seconds),
            "upgrades": sorted(u.name for u in self.state.upgrades),
            "tech": sorted(t.name for t in {s.type_id for s in self.structures} if t in (
                U.FORGE, U.TWILIGHTCOUNCIL, U.ROBOTICSFACILITY, U.ROBOTICSBAY, U.STARGATE, U.TEMPLARARCHIVE,
                U.FLEETBEACON)),
            "enemy_army_guess": round(self.scouting.army_estimate()),
            "army_value": round(self.army.value(self.army.units())),
            "enemy_workers_killed": self.enemy_workers_killed,
            "probes_lost": self.probes_lost,
            "probe_flights": [self.safety.left, self.safety.ducked, round(self.safety.closed_seconds), self.safety.hid],
            "enemy_bases": self.scouting.snapshot().bases,
            "enemy_types_seen": len(self.scouting.first_seen),
            "enemy_nat_at": self.scouting.enemy_natural_at,
            "read": self.scouting.read.summary(),
            "mode": self.army.mode.value,
            "hallucinations": self.recon.casts,
            "scout_coverage": None if self.recon.coverage() is None else round(self.recon.coverage(), 2),
            "scout_enemy_half": round(self.recon.scout_enemy_half / self.recon.scout_samples, 2) if self.recon.scout_samples else None,
            "fresh_bases_60s": round(self.recon.fresh_bases / self.recon.fresh_samples, 2) if self.recon.fresh_samples else None,
            "fresh_army_30s": round(self.recon.fresh_army / self.recon.fresh_samples, 2) if self.recon.fresh_samples else None,
            "static_defense": config.STATIC_DEFENSE,
            "sentries": self.units(U.SENTRY).filter(lambda u: not u.is_hallucination).amount,
            "scout_targets": dict(self.recon.target_kinds),
            "phoenixes": self.recon.guards().amount,
            "guard_kills": self.recon.guard_kills,
            "hunters": self.hunters.group().amount,
            "hunter_kills": dict(self.hunters.kills),
            "lifts": self.hunters.lifts,
            "storms": self.templar.storms,
            "feedbacks": self.templar.feedbacks,
            "archon_merges": self.templar.merges,
            "army_mix": {t.name.lower(): n for t, n in sorted(Counter(u.type_id for u in self.army.units()).items(), key=lambda kv: kv[0].name)},
            "wall_built": self.macro.wall_built(),
            "battery_energy_used": round(self.defense.battery_energy_used),
            "fallbacks": self.army.fallbacks,
            "regroups": [self.army.regroup.times, round(self.army.regroup.seconds)],
            "recalls": [self.army.recall.times, self.army.recall.brought],
            "strikes": len(self.army.strike.history),
            "forges": self.structures(U.FORGE).amount,
            "split": self.army.posts.active,
            "split_joins": self.army.posts.joins,
            "split_raids": self.army.posts.raids,
            "outer_guard": self.outer_guard(),
            "rovers": len(self.army.rovers.side),
            "rovers_lost": self.army.rovers.lost,
            "blink_escapes": self.army.rovers.blinks,
            "middle_seen": round(self.army.rovers.seen_share(), 2),
            "pickets": sum(1 for r in self.army.detached.values() if r == "picket"),
        }

    def outer_guard(self) -> list[int]:
        """Army units within 14 of each of our two outermost bases."""
        if self.townhalls.amount < 2:
            return []
        army = self.army.units()
        return [army.closer_than(14, b).amount for b in self.army.posts.outer()]

    def prism_cargo_workers(self) -> list[int]:
        prism = self.prism.prism
        if prism is None:
            return []
        return [t for t in prism.passengers_tags if t in self.prism.job.workers] if self.prism.job else []

    async def on_unit_destroyed(self, unit_tag: int) -> None:
        self.reserved_workers.discard(unit_tag)
        await self._run("count_loss", lambda: self._count_loss(unit_tag))
        for name in ("army", "economy", "scouting", "safety", "recon", "prism", "buried"):
            part = getattr(self, name)
            await self._run(name + "_loss", lambda part=part: part.on_unit_destroyed(unit_tag))

    def _count_loss(self, unit_tag: int) -> None:
        """Before the other parts forget the unit."""
        seen = self.scouting.units.get(unit_tag)
        if seen is not None and seen.type_id in WORKERS:
            self.enemy_workers_killed += 1
        if seen is not None and seen.type_id in GUARD_TARGETS and self.recon.guards():
            self.recon.guard_kills += 1  # rough: an enemy flyer died while we had guards
        if seen is not None:
            self.hunters.on_enemy_destroyed(seen.type_id, seen.position)
        if unit_tag in self._my_worker_tags:
            self.probes_lost += 1
            self.safety.on_probe_lost(unit_tag)

    async def on_building_construction_complete(self, unit: Unit) -> None:
        if unit.type_id == U.NEXUS:
            await self._run("prism", lambda: self.prism.on_nexus_complete(unit))

    async def on_end(self, game_result: Result) -> None:
        log.info("Game over: %s at %s", game_result, self.time_formatted)
        _, usual, longest, _ = self.step_time
        log.info("Thinking took %.1f ms per look, %.0f ms at most; %d of %d looks came late; errors: %s",
                 usual, longest, self.late_looks, self._total_steps_iterations, dict(self.errors) or "none")
        log.info("Speed-mining commands issued: %d", self.economy.speed_mine_commands)
        for row in self.prism.history:
            log.info("Prism transfer: %s", row)
        out = os.environ.get("BULWARK_STATS")
        if out:
            record = {
                "result": game_result.name,
                "time": round(self.time),
                "enemy_race": self.enemy_race.name if self.enemy_race else None,
                "map": self.game_info.map_name,
                "final": self.stats(),
                "timeline": self.timeline,
                "prism": self.prism.history,
                "strikes": self.army.strike.history,
                "probe_flights": self.safety.history,
                "speed_mine_commands": self.economy.speed_mine_commands,
                "errors": self.errors,
                "hallucination_lifetimes": [round(x, 1) for x in self.recon.lifetimes],
            }
            with open(out, "a") as f:
                f.write(json.dumps(record) + "\n")
