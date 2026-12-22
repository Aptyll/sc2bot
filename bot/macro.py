"""Macro: probes, pylons, gas, expansions, tech buildings, upgrades and chrono boost.

Not a fixed script. Each step looks at time, supply and the build read and
places at most one new structure, in priority order. Timings follow herO's
skeleton from research/pro-study/hero.md (natural ~1:25, third ~3:45-4:15,
forge and +1 weapons ~4:30, 8-10 gates by ~6:30, fourth ~7:15), bent towards
defense: batteries early, cannons at every base, no all-ins.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from sc2.data import Race
from sc2.ids.ability_id import AbilityId
from sc2.ids.buff_id import BuffId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId as Up
from sc2.position import Point2
from sc2.unit import Unit

from bot import config
from bot.geometry import away_from_minerals

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

FORGE_UPGRADES = [
    Up.PROTOSSGROUNDWEAPONSLEVEL1, Up.PROTOSSGROUNDARMORSLEVEL1,
    Up.PROTOSSGROUNDWEAPONSLEVEL2, Up.PROTOSSGROUNDARMORSLEVEL2,
    Up.PROTOSSSHIELDSLEVEL1,
    Up.PROTOSSGROUNDWEAPONSLEVEL3, Up.PROTOSSGROUNDARMORSLEVEL3,
    Up.PROTOSSSHIELDSLEVEL2,
]
PREVIOUS_LEVEL = {
    Up.PROTOSSGROUNDWEAPONSLEVEL2: Up.PROTOSSGROUNDWEAPONSLEVEL1,
    Up.PROTOSSGROUNDWEAPONSLEVEL3: Up.PROTOSSGROUNDWEAPONSLEVEL2,
    Up.PROTOSSGROUNDARMORSLEVEL2: Up.PROTOSSGROUNDARMORSLEVEL1,
    Up.PROTOSSGROUNDARMORSLEVEL3: Up.PROTOSSGROUNDARMORSLEVEL2,
    Up.PROTOSSSHIELDSLEVEL2: Up.PROTOSSSHIELDSLEVEL1,
}


class Macro:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.warpgate_done = False
        self._warpgate_started = False
        self._last_structure_order = -99.0
        self._observers_wanted = 1
        self.saving_for: U | None = None
        self._production_spots: list[Point2] | None = None
        self._wall_pylon_ordered = -99.0
        self._wall_failures = 0
        self._wall_slot_ordered: dict[tuple[float, float], float] = {}

    # ------------------------------------------------------------- helpers --
    @property
    def bases(self) -> int:
        return self.bot.townhalls.amount

    def count(self, type_id: U) -> float:
        """Existing (incl. under construction) plus ordered."""
        bot = self.bot
        existing = bot.structures(type_id).amount if type_id not in (U.GATEWAY,) else (
            bot.structures(U.GATEWAY).amount + bot.structures(U.WARPGATE).amount
        )
        return existing + bot.worker_en_route_to_build(type_id)

    def enemy_race(self) -> Race | None:
        r = self.bot.enemy_race
        return None if r in (None, Race.Random) else r

    def upgrade_state(self, up: Up) -> float:
        return self.bot.already_pending_upgrade(up)

    # ---------------------------------------------------------------- step --
    async def step(self) -> None:
        self.balance_gas()
        self.train_probes()
        self.chrono()
        self.upgrades()
        self.morph_warpgates()
        await self.research_warpgate()
        self.train_robo()
        self.train_stargate()
        self.robo_research()
        if self.bot.time - self._last_structure_order > 0.5:
            if await self.build_structures():
                self._last_structure_order = self.bot.time

    def balance_gas(self) -> None:
        """Move probes off gas when gas piles up and minerals are short, and back when it evens out."""
        bot = self.bot
        eco = bot.economy
        # Gas sat at 600-1,000 through every CheatInsane mid-game while minerals were at zero:
        # those probes are worth more on minerals. Step down early, step back up only once gas runs low.
        if bot.minerals < 400 and bot.vespene > 450:
            eco.gas_workers_wanted = 1 if bot.vespene > 900 else 2
        elif bot.vespene < 200:
            eco.gas_workers_wanted = config.WORKERS_PER_GAS

    # --------------------------------------------------------------- probes --
    def under_threat(self) -> bool:
        """An all-in or timing attack is read and our army is still small: army before economy."""
        from bot.build_read import Signal

        bot = self.bot
        read = bot.scouting.read
        danger = any(read.has(s) for s in (Signal.TIMING_ATTACK, Signal.ONE_BASE, Signal.EARLY_POOL, Signal.PROXY))
        if danger and bot.time < 7 * 60 and bot.army.army_supply() < 24:
            return True
        # Reads can miss (a CheatInsane ling flood read as "greedy"): being out-armied at home counts too.
        if bot.time - bot.army.outmatched_at < 45 and bot.time < 10 * 60:
            return True
        return self.rebuilding()

    def rebuilding(self) -> bool:
        """Our army was mostly wiped out: put everything into units until it is back.

        Seen vs CheatInsane: after losing the army the bot kept buying probes, cannons and
        nexuses with all its income and never rebuilt, then died.
        """
        army = self.bot.army
        return self.bot.time > 6 * 60 and army.army_supply() < 0.35 * army.peak_army_supply

    def train_probes(self) -> None:
        bot = self.bot
        wanted = bot.economy.ideal_worker_count()
        if self.rebuilding():
            return
        if self.under_threat():
            # Stop around 2-base saturation and build units; tighter while the army is tiny.
            wanted = min(wanted, 30 if bot.army.army_supply() < 10 else 38)
        have = bot.workers.amount + bot.already_pending(U.PROBE) + len(bot.prism_cargo_workers())
        if have >= wanted:
            return
        for nexus in bot.townhalls.ready.idle:
            if have >= wanted or not bot.can_afford(U.PROBE):
                return
            nexus.train(U.PROBE)
            have += 1

    # --------------------------------------------------------------- chrono --
    def chrono(self) -> None:
        bot = self.bot
        casters = bot.townhalls.ready.filter(lambda n: n.energy >= 50)
        if not casters:
            return
        targets: list[Unit] = []
        if self.under_threat():
            targets += [g for g in bot.structures({U.WARPGATE, U.GATEWAY}).ready if not g.is_idle or g.type_id == U.WARPGATE]
        if bot.time < 240:
            targets += [n for n in bot.townhalls.ready if not n.is_idle]
        for t in (U.CYBERNETICSCORE, U.GATEWAY, U.FORGE, U.TWILIGHTCOUNCIL, U.TEMPLARARCHIVE):
            targets += [s for s in bot.structures(t).ready if not s.is_idle and self._is_researching(s)]
        targets += [s for s in bot.structures({U.ROBOTICSFACILITY, U.STARGATE}).ready if not s.is_idle]
        targets += list(bot.structures(U.WARPGATE).ready)
        targets += [n for n in bot.townhalls.ready if not n.is_idle]
        for t in targets:
            if t.has_buff(BuffId.CHRONOBOOSTENERGYCOST):
                continue
            caster = casters.closest_to(t)
            caster(AbilityId.EFFECT_CHRONOBOOSTENERGYCOST, t)
            return

    @staticmethod
    def _is_researching(s: Unit) -> bool:
        return bool(s.orders) and "RESEARCH" in s.orders[0].ability.id.name

    # ------------------------------------------------------------- upgrades --
    async def research_warpgate(self) -> None:
        """Patch 5.0.16 moved Warpgate research to the Gateway; it is unclear if 5.0.17 kept that.

        So we ask the game which building offers it instead of assuming.
        """
        bot = self.bot
        if self._warpgate_started:
            state = self.upgrade_state(Up.WARPGATERESEARCH)
            self.warpgate_done = state >= 1
            if state > 0:
                return
            self._warpgate_started = False  # the order was lost (building died, not enough money)
        if not bot.can_afford(Up.WARPGATERESEARCH):
            return
        candidates = list(bot.structures(U.CYBERNETICSCORE).ready.idle) + list(bot.structures(U.GATEWAY).ready.idle)
        if not candidates:
            return
        abilities = await bot.get_available_abilities(candidates)
        for building, ab in zip(candidates, abilities):
            if AbilityId.RESEARCH_WARPGATE in ab:
                building(AbilityId.RESEARCH_WARPGATE)
                self._warpgate_started = True
                log.info("[%s] warpgate research from %s", bot.time_formatted, building.type_id.name)
                return

    def upgrades(self) -> None:
        bot = self.bot
        if bot.structures(U.TWILIGHTCOUNCIL).ready:
            first, second = (Up.CHARGE, Up.BLINKTECH) if self.enemy_race() == Race.Zerg else (Up.BLINKTECH, Up.CHARGE)
            for up in (first, second):
                if self.upgrade_state(up) == 0:
                    if bot.can_afford(up):
                        bot.research(up)
                    break
        if bot.structures(U.TEMPLARARCHIVE).ready and self.upgrade_state(Up.PSISTORMTECH) == 0:
            if bot.can_afford(Up.PSISTORMTECH):
                bot.research(Up.PSISTORMTECH)
            elif not self.under_threat():
                return  # storm before the next forge level
        ordered: set[Up] = set()
        for _ in bot.structures(U.FORGE).ready.idle:
            for up in FORGE_UPGRADES:
                if up in ordered or self.upgrade_state(up) > 0:
                    continue
                prev = PREVIOUS_LEVEL.get(up)
                if prev is not None and self.upgrade_state(prev) < 1:
                    continue  # previous level still researching
                if not bot.can_afford(up):
                    return  # save up for the next one in order
                # research() returns False if the requirement (Twilight for level 2+) is missing
                if bot.research(up):
                    ordered.add(up)
                    break

    def morph_warpgates(self) -> None:
        if not self.warpgate_done:
            return
        bot = self.bot
        for g in bot.structures(U.GATEWAY).ready.idle:
            # 5.0.16 made the transform cost 25/25; 5.0.17 made it free again. Guard in case of a rollback.
            if bot.minerals < 25 or bot.vespene < 25:
                return
            g(AbilityId.MORPH_WARPGATE)

    def heavy_unit_waiting(self) -> U | None:
        """The immortal, colossus or phoenix an idle robotics facility or stargate should make next.

        Warpgates spend every 125 minerals the moment they appear, so a 275 mineral immortal never became
        affordable before we were maxed: at 15:00 in test games there were none. Everything else leaves this
        unit's cost alone (BulwarkBot.can_spend). Not while under threat: then units now beat units later.
        """
        bot = self.bot
        if not config.MIDGAME_TECH or self.under_threat() or bot.supply_left < 4:
            return None
        if not self.second_stage() or bot.scouting.incoming() is not None:
            return None
        if bot.structures(U.ROBOTICSFACILITY).ready.idle:
            unit = self.robo_unit_wanted()
            if unit is not None:
                return unit
        if bot.structures(U.STARGATE).ready.idle and self.phoenixes_wanted() > self.phoenixes():
            return U.PHOENIX
        return None

    def second_stage(self) -> bool:
        """Mineral-heavy extras (more immortals, phoenix hunters) wait for storm and for a real army.

        Buying everything at once left us about 20 army supply short when the 9:00 attack came. Storm goes
        first because it runs on gas, which sat at 300-400 unspent at 8:00, while minerals were at zero.
        """
        storm_done = not self.bot.midgame.templar or self.upgrade_state(Up.PSISTORMTECH) >= 1
        return storm_done and self.bot.army.army_supply() >= config.SECOND_STAGE_ARMY

    def phoenixes(self) -> float:
        bot = self.bot
        return bot.units(U.PHOENIX).filter(lambda u: not u.is_hallucination).amount + bot.already_pending(U.PHOENIX)

    def phoenixes_wanted(self) -> int:
        """Two guards, plus the hunting group when scouting has seen something for it to hunt."""
        bot = self.bot
        ready = bot.time > config.HUNTERS_FROM and self.second_stage() and not self.under_threat()
        hunters = bot.midgame.hunters if ready else 0
        return config.PHOENIX_GUARDS + hunters

    def train_robo(self) -> None:
        bot = self.bot
        resp = bot.scouting.read.response
        self._observers_wanted = 2 if resp.need_detection else 1
        for robo in bot.structures(U.ROBOTICSFACILITY).ready.idle:
            observers = bot.units({U.OBSERVER, U.OBSERVERSIEGEMODE}).amount + bot.already_pending(U.OBSERVER)
            prisms = bot.units({U.WARPPRISM, U.WARPPRISMPHASING}).filter(lambda u: not u.is_hallucination).amount
            prisms += bot.already_pending(U.WARPPRISM)
            if observers < self._observers_wanted and bot.can_afford(U.OBSERVER):
                robo.train(U.OBSERVER)
            elif prisms < 1 and bot.time > 300 and bot.can_afford(U.WARPPRISM):
                robo.train(U.WARPPRISM)
            else:
                unit = self.robo_unit_wanted()
                if unit is not None and bot.can_spend(unit):
                    robo.train(unit)

    def stargate_time(self) -> float:
        """Stargate for the phoenix guards: earlier once air or drop units have been seen."""
        from bot.build_read import Signal
        from bot.recon import GUARD_TARGETS

        sc = self.bot.scouting
        seen_air = any(t in sc.first_seen for t in GUARD_TARGETS - {U.OVERLORD, U.OVERSEER})
        if sc.read.has(Signal.AIR) or seen_air:
            return 240
        return config.STARGATE_TIME

    def train_stargate(self) -> None:
        """Keep the phoenix guards alive, and the hunting group when there is one."""
        bot = self.bot
        for sg in bot.structures(U.STARGATE).ready.idle:
            if self.phoenixes() >= self.phoenixes_wanted() or self.rebuilding():
                return
            if bot.can_spend(U.PHOENIX) and bot.supply_left >= 2:
                sg.train(U.PHOENIX)

    def robo_unit_wanted(self) -> U | None:
        """Late game: a few immortals or colossi so a maxed army can trade with a maxed army.

        Pure gateway armies capped at ~108 supply and lost every maxed trade vs CheatInsane.
        Colossi vs Terran and Zerg (splash vs bio and lings/hydras), immortals vs Protoss and as
        the fallback while the robotics bay is building.
        """
        bot = self.bot
        immortals_early = bot.midgame.immortals if config.MIDGAME_TECH and bot.time > config.IMMORTALS_FROM else 0
        if not self.second_stage():
            immortals_early = min(1, immortals_early)
        late = config.LATE_TECH and bot.time >= config.LATE_TECH_TIME and not self.under_threat()
        colossi = bot.units(U.COLOSSUS).amount + bot.already_pending(U.COLOSSUS)
        immortals = bot.units(U.IMMORTAL).amount + bot.already_pending(U.IMMORTAL)
        if immortals < immortals_early:
            return U.IMMORTAL
        if not late:
            return None
        if self.wants_colossus() and bot.structures(U.ROBOTICSBAY).ready and colossi < config.MAX_COLOSSI:
            return U.COLOSSUS
        if immortals < config.MAX_IMMORTALS:
            return U.IMMORTAL
        return None

    def wants_colossus(self) -> bool:
        # One splash tech at a time: storm takes the place of colossi.
        return self.enemy_race() in (Race.Terran, Race.Zerg) and not self.bot.midgame.templar

    def robo_research(self) -> None:
        bot = self.bot
        for bay in bot.structures(U.ROBOTICSBAY).ready.idle:
            if self.upgrade_state(Up.EXTENDEDTHERMALLANCE) == 0 and bot.can_afford(Up.EXTENDEDTHERMALLANCE):
                bay.research(Up.EXTENDEDTHERMALLANCE)

    # ----------------------------------------------------------- structures --
    def gas_target(self) -> int:
        bot = self.bot
        if self.bases < 2 or bot.time < 150:
            return 1 if bot.supply_used < 20 else 2
        if bot.time < 270:
            return 3  # 4 gases this early floated 400+ gas while minerals sat near zero
        if self.bases == 2 or bot.time < 330:
            return 4
        return min(8, 2 * bot.townhalls.ready.amount)

    def gateway_target(self) -> int:
        bot = self.bot
        resp = bot.scouting.read.response
        t = bot.time
        if t < 100:
            base = 1
        elif t < 170:
            base = 2
        elif t < 240:
            base = 3
        elif t < 330:
            base = 5
        else:
            base = max(6, min(14, bot.workers.amount // 6))
        return base + resp.extra_gateways

    def want_nexus(self) -> bool:
        bot = self.bot
        if self.rebuilding():
            return False
        resp = bot.scouting.read.response
        n = self.bases
        army = bot.army.army_supply()
        if bot.already_pending(U.NEXUS) or bot.worker_en_route_to_build(U.NEXUS):
            return False
        if n == 1:
            if resp.hold_expansion:
                return bot.time > 210 and army >= 8
            # Gateway -> Cybernetics Core -> nexus (~1:35): the core goes down the moment the gateway
            # finishes, so stalkers, sentries and warpgate start ~15 s sooner than gateway-nexus-core.
            return bot.supply_used >= 19 and self.count(U.GATEWAY) >= 1 and self.count(U.CYBERNETICSCORE) >= 1
        if n == 2:
            earliest = 200 if resp.expand_earlier else 225
            return bot.time > earliest and army >= 8 and not resp.hold_expansion
        if n == 3:
            return bot.time > 420 and bot.workers.amount >= 50
        # 5th base and beyond: when we are near the worker cap or bases are running dry.
        return bot.workers.amount >= 66 and bot.economy.mineral_slots_free() < 6

    async def build_structures(self) -> bool:
        bot = self.bot
        self.saving_for = None
        resp = bot.scouting.read.response
        t = bot.time

        if await self.pylons():
            return True
        if not bot.structures(U.PYLON).ready:
            return False

        # Order matters: earlier entries get the money first.
        if self.count(U.GATEWAY) < 1 and bot.supply_used >= 15:
            return await self.build_near_pylon(U.GATEWAY)
        # Cybernetics Core the moment the first gateway finishes, ahead of the nexus: stalkers, sentries
        # (hallucination scouting) and warpgate all wait on it. Early zealots instead were wasted money.
        if bot.structures(U.GATEWAY).ready and self.count(U.CYBERNETICSCORE) < 1:
            if bot.can_afford(U.CYBERNETICSCORE):
                return await self.build_near_pylon(U.CYBERNETICSCORE)
            self.saving_for = U.CYBERNETICSCORE
            return True
        if self.want_nexus():
            if bot.can_afford(U.NEXUS):
                return await self.expand()
            self.saving_for = U.NEXUS
            return True
        if await self.wall_pylon():
            return True
        if await self.assimilators():
            return True
        core_ready = bool(bot.structures(U.CYBERNETICSCORE).ready)
        if not core_ready:
            return False
        danger = resp.hold_expansion or resp.extra_cannons_natural > 0
        gates = self.gateway_target()
        # (structure, how many we want now), highest priority first. The first unmet entry gets the
        # money: if we can't afford it yet we save for it instead of spending on something lower.
        wants: list[tuple[U, int]] = [(U.GATEWAY, gates if self.under_threat() else min(gates, 3))]
        if t > 270 or (danger and t > 150) or resp.need_detection:
            wants.append((U.FORGE, 1))
        if t > (180 if self.enemy_race() != Race.Zerg else 260):
            wants.append((U.TWILIGHTCOUNCIL, 1))
        if config.PHOENIX_GUARDS and t > self.stargate_time():
            wants.append((U.STARGATE, 1))
        if t > 330 or resp.need_detection:
            wants.append((U.ROBOTICSFACILITY, 1))
        if (bot.midgame.templar and t > config.TEMPLAR_TIME and self.bases >= 3 and not self.under_threat()
                and self.upgrade_state(Up.BLINKTECH) > 0  # Blink first: stalkers are the core
                and (bot.army.army_supply() >= config.TEMPLAR_MIN_ARMY or self.count(U.TEMPLARARCHIVE))):
            wants.append((U.TEMPLARARCHIVE, 1))
        wants.append((U.GATEWAY, gates))
        if config.LATE_TECH and t > config.LATE_TECH_TIME and self.bases >= 3:
            if self.wants_colossus():
                wants.append((U.ROBOTICSBAY, 1))
            if t > config.LATE_TECH_TIME + 120:
                wants.append((U.ROBOTICSFACILITY, 2))
        # Second forge so weapons and armor research side by side (herO: armor from a 2nd forge at 6:50-8:10).
        if self.bases >= 2 and t > config.SECOND_FORGE_TIME and bot.structures(U.FORGE).ready:
            wants.append((U.FORGE, 2))
        for type_id, n in wants:
            if self.count(type_id) >= n:
                continue
            # Idle gateways get the money before more gateways (past 2) or a 2nd forge. The first forge,
            # twilight and robo still go through unless an all-in is coming: delaying them all cost
            # blink, charge and upgrades until 10:00 in a CheatInsane game.
            first_tech = (type_id in (U.FORGE, U.TWILIGHTCOUNCIL, U.ROBOTICSFACILITY, U.ROBOTICSBAY, U.STARGATE,
                                      U.TEMPLARARCHIVE)
                          and self.count(type_id) < (2 if type_id == U.FORGE else 1))
            early_gate = type_id == U.GATEWAY and self.count(U.GATEWAY) < 2
            if bot.army.production_starved() and not early_gate and not (first_tech and not self.under_threat()):
                continue
            if not bot.can_afford(type_id):
                # Army production and static defense leave this much money alone. Gateways save too:
                # without that the 2nd and 3rd gate waited until 3:30+ in CheatInsane games.
                self.saving_for = type_id
                return False
            return await self.build_near_pylon(type_id)
        return False

    async def pylons(self) -> bool:
        bot = self.bot
        if bot.supply_cap >= 200:
            return False
        pending = bot.already_pending(U.PYLON)
        if bot.supply_used < 14:
            return False
        if not bot.structures(U.PYLON) and not pending:
            return await self.build_pylon()
        # Supply that production can eat during one pylon build (~18s).
        gates = bot.structures({U.GATEWAY, U.WARPGATE}).ready.amount
        robos = bot.structures(U.ROBOTICSFACILITY).ready.amount
        burn = bot.townhalls.ready.amount * 1 + gates * 2 + robos * 2 + 2
        if bot.supply_left + pending * 8 < burn and pending < 1 + bot.supply_cap // 60:
            return await self.build_pylon()
        return False

    # ------------------------------------------------------------ placement --
    def production_spots(self) -> list[Point2]:
        """Pylon spots for a tidy production block in the main, computed once.

        A grid (7 apart, room for a pylon plus gateways around it) on the main's high ground,
        away from the mineral line, the geysers and the ramp, nearest the ramp side first.
        """
        if self._production_spots is not None:
            return self._production_spots
        bot = self.bot
        start = bot.start_location
        height = bot.get_terrain_height(start)
        minerals = bot.mineral_field.closer_than(10, start)
        mineral_center = minerals.center if minerals else start
        geysers = bot.vespene_geyser.closer_than(10, start)
        ramp = bot.main_base_ramp.top_center
        anchor = start.towards(ramp, 9)
        spots = []
        for dx in range(-21, 22, 7):
            for dy in range(-21, 22, 7):
                p = Point2((start.x + dx, start.y + dy))
                if not bot.in_map_bounds(p) or p.distance_to(start) < 7 or p.distance_to(start) > 22:
                    continue
                if abs(bot.get_terrain_height(p) - height) > 2 or not bot.in_placement_grid(p):
                    continue
                if p.distance_to(mineral_center) < p.distance_to(start) or p.distance_to(mineral_center) < 7:
                    continue  # mineral side of the nexus
                if any(p.distance_to(g) < 5 for g in geysers) or p.distance_to(ramp) < 6:
                    continue
                spots.append(p)
        spots.sort(key=lambda p: p.distance_to(anchor))
        self._production_spots = spots
        return spots

    async def build_pylon(self) -> bool:
        bot = self.bot
        if not bot.can_afford(U.PYLON):
            return False
        # Production pylons first: about one per two production buildings, in the main's grid.
        pylons = bot.structures(U.PYLON)
        production = bot.structures({U.GATEWAY, U.WARPGATE, U.FORGE, U.TWILIGHTCOUNCIL, U.ROBOTICSFACILITY, U.CYBERNETICSCORE})
        want_production_pylon = pylons.closer_than(22, bot.start_location).amount <= 1 + production.amount // 2
        for spot in self.production_spots() if want_production_pylon else []:
            if pylons.closer_than(3, spot):
                continue
            if await self.place(U.PYLON, spot, max_distance=3):
                return True
        nexuses = bot.townhalls.ready or bot.townhalls
        if not nexuses:
            return False
        # Spread pylons: behind the nexus with the fewest pylons around it.
        nexus = min(nexuses, key=lambda n: bot.structures(U.PYLON).closer_than(12, n).amount)
        minerals = bot.mineral_field.closer_than(10, nexus)
        spot = away_from_minerals(nexus.position, minerals.center, 7) if minerals else nexus.position
        return await self.place(U.PYLON, spot, max_distance=10)

    async def assimilators(self) -> bool:
        bot = self.bot
        if bot.gas_buildings.amount + bot.worker_en_route_to_build(U.ASSIMILATOR) >= self.gas_target():
            return False
        if not bot.can_afford(U.ASSIMILATOR):
            return False
        for nexus in bot.townhalls.ready:
            for geyser in bot.vespene_geyser.closer_than(10, nexus):
                if bot.gas_buildings.closer_than(1, geyser):
                    continue
                worker = bot.economy.pick_worker(geyser.position)
                if worker is None:
                    return False
                worker.build_gas(geyser)
                return True
        return False

    async def expand(self) -> bool:
        bot = self.bot
        loc = await bot.get_next_expansion()
        if loc is None:
            return False
        worker = bot.economy.pick_worker(loc)
        if worker is None:
            return False
        worker.build(U.NEXUS, loc)
        log.info("[%s] expanding (base %d)", bot.time_formatted, self.bases + 1)
        return True

    # ----------------------------------------------------------------- wall --
    WALL_TYPES = (U.GATEWAY, U.FORGE)

    def wall_built(self) -> int:
        """How many of the natural wall's building slots are filled."""
        wall = self.bot.wall
        if wall is None:
            return 0
        return sum(1 for b in wall.buildings if self.bot.structures.closer_than(1.0, Point2(b)))

    async def wall_pylon(self) -> bool:
        """The pylon behind the natural wall, as soon as the natural nexus is down: gateway 2 and 3 and
        the forge go into the wall, so it has to be powered by then."""
        bot = self.bot
        wall = bot.wall
        if wall is None or wall.pylon is None or bot.townhalls.amount < 2 or bot.time - self._wall_pylon_ordered < 20:
            return False
        spot = Point2(wall.pylon)
        if bot.structures(U.PYLON).closer_than(1.0, spot):
            return False
        if not bot.can_afford(U.PYLON):
            self.saving_for = U.PYLON
            return True
        if not await bot.can_place_single(U.PYLON, spot):
            self._wall_failures += 1
            if self._wall_failures > 20:
                log.info("[%s] wall pylon spot blocked, giving up on the wall", bot.time_formatted)
                bot.wall = None
            return False
        worker = bot.economy.pick_worker(spot)
        if worker is None:
            return False
        worker.build(U.PYLON, spot)
        self._wall_pylon_ordered = bot.time
        log.info("[%s] build PYLON for the natural wall at %s", bot.time_formatted, spot.rounded)
        return True

    async def wall_slot(self, type_id: U) -> Point2 | None:
        """A free, powered, placeable wall slot for this building type, if there is one."""
        bot = self.bot
        wall = bot.wall
        if wall is None or wall.pylon is None or type_id not in self.WALL_TYPES:
            return None
        if not bot.structures(U.PYLON).ready.closer_than(1.0, Point2(wall.pylon)):
            return None
        for b in wall.buildings:
            spot = Point2(b)
            if bot.structures.closer_than(1.0, spot):
                continue
            if bot.time - self._wall_slot_ordered.get(b, -99) < 15:
                continue  # a probe is on its way
            if await bot.can_place_single(type_id, spot):
                return spot
        return None

    async def build_near_pylon(self, type_id: U) -> bool:
        bot = self.bot
        if not bot.can_afford(type_id):
            return False
        if bot.tech_requirement_progress(type_id) < 1:
            return False
        slot = await self.wall_slot(type_id)
        if slot is not None:
            worker = bot.economy.pick_worker(slot)
            if worker is not None:
                worker.build(type_id, slot)
                self._wall_slot_ordered[(slot.x, slot.y)] = bot.time
                log.info("[%s] build %s in the natural wall at %s", bot.time_formatted, type_id.name, slot.rounded)
                return True
        # Around the production-grid pylon with the fewest buildings next to it, so blocks fill up neatly.
        pylons = bot.structures(U.PYLON).ready
        grid = [p for p in pylons if any(p.distance_to(s) < 3 for s in self.production_spots())]
        main_pylons = grid or list(pylons.closer_than(20, bot.start_location)) or list(pylons)
        if not main_pylons:
            return False
        crowd = bot.structures.exclude_type({U.PYLON})
        main_pylons.sort(key=lambda p: (crowd.closer_than(6, p).amount, p.distance_to(bot.start_location)))
        for pylon in main_pylons[:3]:
            pos = await bot.find_placement(type_id, pylon.position, max_distance=6, placement_step=1)
            if pos is None or not bot.state.psionic_matrix.covers(pos):
                continue
            if pos.distance_to(bot.main_base_ramp.top_center) < 5:
                continue  # keep the ramp open
            return await self.place(type_id, pos, max_distance=1)
        return False

    async def place(self, type_id: U, near: Point2, max_distance: int = 15) -> bool:
        bot = self.bot
        pos = await bot.find_placement(type_id, near, max_distance=max_distance, placement_step=2)
        if pos is None:
            return False
        # Keep the mineral lines clear.
        for nexus in bot.townhalls:
            minerals = bot.mineral_field.closer_than(10, nexus)
            if minerals and pos.distance_to(minerals.center) < nexus.distance_to(minerals.center) - 0.5:
                if pos.distance_to(nexus) < 9:
                    return False
        worker = bot.economy.pick_worker(pos)
        if worker is None:
            return False
        worker.build(type_id, pos)
        log.info("[%s] build %s", bot.time_formatted, type_id.name)
        return True
