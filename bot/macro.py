"""Macro: probes, pylons, gas, expansions, tech buildings, upgrades and chrono boost.

Not a fixed script. Each step looks at time, supply and the build read and
places at most one new structure, in priority order. Timings follow herO's
skeleton from research/pro-study/hero.md (natural ~1:25, third ~3:45-4:15,
forge and +1 weapons ~4:30, 8-10 gates by ~6:30, fourth ~7:15), bent towards
defense: batteries early, cannons at every base, no all-ins.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

import numpy as np
from sc2.data import Race
from sc2.ids.ability_id import AbilityId
from sc2.ids.buff_id import BuffId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId as Up
from sc2.position import Point2
from sc2.unit import Unit
from scipy.ndimage import minimum_filter
from scipy.spatial.distance import cdist

from bot import config
from bot.build_read import WORKERS
from bot.front import front_of, pylon_places
from bot.geometry import away_from_minerals
from bot.parts import asking, part
from bot.per_step import per_step
from bot.power import can_start
from bot.pvp import hold, tech
from bot.two_gates import TwoGates
from bot.wall import _footprint

if TYPE_CHECKING:
    from sc2.unit_command import UnitCommand

    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

FORGE_UPGRADES = [
    Up.PROTOSSGROUNDWEAPONSLEVEL1, Up.PROTOSSGROUNDARMORSLEVEL1,
    Up.PROTOSSGROUNDWEAPONSLEVEL2, Up.PROTOSSGROUNDARMORSLEVEL2,
    Up.PROTOSSGROUNDWEAPONSLEVEL3, Up.PROTOSSGROUNDARMORSLEVEL3,
    Up.PROTOSSSHIELDSLEVEL2,
]
ROBO_SECONDS = {"COLOSSUS": 54.0, "DISRUPTOR": 36.0, "IMMORTAL": 39.0, "WARPPRISM": 36.0}
FLYER_UPGRADES = [Up.PROTOSSAIRWEAPONSLEVEL1, Up.PROTOSSAIRWEAPONSLEVEL2]
# Shields 1 after the ground upgrades: in between, weapons 3 was done at 12:52 instead of about 11:40 on the ladder.
FORGE_UPGRADES.insert(6 if config.SHIELDS_LAST else 4, Up.PROTOSSSHIELDSLEVEL1)
PREVIOUS_LEVEL = {
    Up.PROTOSSGROUNDWEAPONSLEVEL2: Up.PROTOSSGROUNDWEAPONSLEVEL1,
    Up.PROTOSSGROUNDWEAPONSLEVEL3: Up.PROTOSSGROUNDWEAPONSLEVEL2,
    Up.PROTOSSGROUNDARMORSLEVEL2: Up.PROTOSSGROUNDARMORSLEVEL1,
    Up.PROTOSSGROUNDARMORSLEVEL3: Up.PROTOSSGROUNDARMORSLEVEL2,
    Up.PROTOSSSHIELDSLEVEL2: Up.PROTOSSSHIELDSLEVEL1,
}


# Terran flyers that make phoenixes worth their gas before the first colossi. Medivacs don't: stalkers shoot them.
PHOENIX_PREY = {U.BANSHEE, U.LIBERATOR, U.LIBERATORAG}
# Not with a small army (Macro.small_army).
LUXURIES = {U.FORGE, U.STARGATE, U.FLEETBEACON, U.ROBOTICSBAY, U.TEMPLARARCHIVE}


def time_of_probes(probes: int) -> float:
    """When a quiet game has this many probes, in seconds. Infinite from the last number in config.PLAN_PROBES on."""
    times, counts = zip(*config.PLAN_PROBES)
    return float(np.interp(probes, counts, times, right=np.inf))


class Macro:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.warpgate_done = False
        self._last_structure_order = -99.0
        self._observers_wanted = 1
        self.saving_for: U | Up | None = None
        # Spots a probe is walking to: when it was sent, and the size of the building.
        self._spot_ordered: dict[tuple[float, float], tuple[float, int]] = {}
        self._next_outside_search = 0.0
        self._next_new_spot = 0.0
        self._next_anywhere = 0.0
        self._opened: dict[int, float] = {}                          # nexus: when it last got a pylon for new places
        self._wall_pylon_ordered = -99.0
        self._wall_failures = 0
        self._wall_slot_ordered: dict[tuple[float, float], float] = {}
        self._unfinished: dict[int, tuple[Point2, list[tuple[float, float]]]] = {}  # building -> where, (time, life)...
        self._shot_down: list[tuple[float, Point2]] = []                # unfinished buildings lost: when, where
        self.cancelled = 0
        self.units_first_seconds = 0.0       # for the stats
        self.losing_for = 0.0                # seconds, short breaks included
        self._losing_since = self._losing_last = -999.0
        self.most_bases = 0                  # finished ones we had at the same time
        self._held, self._held_since = False, 0.0                    # what holding() said last, and since when
        self.held_for = 0.0                  # seconds, for the match tags
        self._base_pylon_at: dict[int, float] = {}                   # nexus -> when we last ordered its first pylon
        self._power_pylon_at = -99.0
        self._saved_for: U | Up | None = None                        # what `saving_for` was half a second ago
        self.gas_for_blink = False           # only its gas is missing: kept aside, the minerals are free
        self._upgrades_noted: dict[Up, int] = {}                     # 1: begun, 2: done
        self._upgrades_looked_at = -99.0
        self._walker: int | None = None                              # probe on its way to a nexus we can't pay for yet
        self._walker_wanted = -99.0
        # Nexus spots that do not work. All keyed by the spot.
        self._base_blocked: dict[Point2, tuple[float, float]] = {}   # refused by the game since, last refused
        self._base_tries: dict[Point2, list[float]] = {}             # when we sent a probe there
        self._base_paused: dict[Point2, float] = {}                  # left alone until
        self._no_base_spot_at = -99.0                                # when there was nowhere to put one
        self.two_gates = TwoGates(self)                              # they start two gateways early: units before our second base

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
        self.most_bases = max(self.most_bases, self.bot.townhalls.ready.amount)
        if self.bot.four_gate.opening:
            return await self._asking("four_gate", self.bot.four_gate.spend)
        self._part("losing", self._time_the_losing)
        self._part("gas", self.balance_gas)
        self._part("train_probes", self.train_probes)
        self._part("chrono", self.chrono)
        self._part("upgrades", self.upgrades)
        self._part("upgrades", self.note_upgrades)
        self._part("warpgates", self.morph_warpgates)
        await self._asking("warpgates", self.research_warpgate)
        self._part("robotics", self.train_robo)
        self._part("stargates", self.train_stargate)
        self._part("robotics", self.robo_research)
        self._part("cancel", self.cancel_dying)
        self._part("two_gates", self.two_gates.call_off)
        self._part("walker", self.call_off_walker)
        if self._part("units_first", self.units_first):
            self.units_first_seconds += self.bot.client.game_step / 22.4
        if self.bot.time - self._last_structure_order > 0.5:
            before, blink_gas = len(self.bot.actions), self.gas_for_blink
            if await self.build_structures():
                self._last_structure_order = self.bot.time
                self._go_on_saving(self.bot.actions[before:], blink_gas)

    def _go_on_saving(self, orders: list[UnitCommand], blink_gas: bool) -> None:
        """A pylon was ordered before build_structures() came to what we are saving for. The rest of the money is still for that.

        Until its next look, half a second later, nothing was held back, and the gateways took what was there. In a practice game two
        units got the 170 minerals that a pylon at 3:00 had left us for a nexus, and 14 s later the same again: it came at 3:37."""
        what = self._saved_for
        if not config.KEEP_SAVING or self.saving_for is not None or what is None:
            return
        if isinstance(what, U) and self.bot.game_data.units[what.value].creation_ability.id in {o.ability for o in orders}:
            return      # this was it
        self.saving_for, self.gas_for_blink = what, blink_gas and what is Up.BLINKTECH

    def _part(self, name: str, fn: Callable, *args: Any, otherwise: Any = None) -> Any:
        """An error in one of these must not stop the others (bot/parts.py)."""
        return part(self.bot, f"macro_{name}", fn, *args, otherwise=otherwise)

    async def _asking(self, name: str, fn: Callable, *args: Any, otherwise: Any = None) -> Any:
        return await asking(self.bot, f"macro_{name}", fn, *args, otherwise=otherwise)

    def balance_gas(self) -> None:
        """Move probes off gas when gas piles up and minerals are short, and back when it evens out."""
        bot = self.bot
        eco = bot.economy
        # Gas sat at 600-1,000 through every CheatInsane mid-game while minerals were at zero:
        # those probes are worth more on minerals. Step down early, step back up only once gas runs low.
        early_pool = bot.scouting.read.response.rushed
        rushed = early_pool and (bot.army.rush.imminent or bot.time < config.RUSH_LOW_GAS_UNTIL) and not self.gas_is_free()
        # Against Firo's marines and SCVs 280 to 420 gas lay unused while every stalker waited for minerals.
        here = bot.army.rush.pressed if config.GAS_UNTIL_THEY_COME else self.under_threat()
        short = (bot.time < config.RUSH_GAS_UNTIL and (here or early_pool or bot.army.rush.imminent)
                 and not bot.army.rush.air)
        geysers = sum(1 for g in bot.gas_buildings if g.is_ready and g.vespene_contents > 0)
        low = config.FEW_PROBES_MINERALS * (1 if eco.gas_workers_wanted > 1 else 2)  # no back and forth
        if (config.FEW_PROBES_MINE and bot.time > config.REFILL_GAS_FROM and bot.minerals < low
                and eco.workers_total() < config.PROBES_PER_GEYSER * geysers):
            # In one ladder loss 13 of the last 30 probes stayed on gas: three minutes with 400 to 900 gas and no minerals.
            some, plenty = config.FEW_PROBES_GAS
            eco.gas_workers_wanted = 0 if bot.vespene > plenty else 1 if bot.vespene > some else 2
        elif rushed and bot.vespene > 100:
            eco.gas_workers_wanted = 1  # zealots cost no gas
        elif short and bot.vespene > config.RUSH_GAS_BANK:
            eco.gas_workers_wanted = 1
        elif bot.minerals < 400 and bot.vespene > (config.EARLY_GAS_BANK if self.under_threat()
                                                   else config.PVZ_GAS_BANK if bot.pvz is not None and self.count(U.STARGATE)
                                                   else 450):
            eco.gas_workers_wanted = 1 if bot.vespene > 900 else 2
        elif bot.vespene < (100 if short else 200) and not rushed:
            eco.gas_workers_wanted = config.WORKERS_PER_GAS
        elif eco.gas_workers_wanted == 0:
            eco.gas_workers_wanted = 1  # enough probes again

    # --------------------------------------------------------------- probes --
    def under_threat(self) -> bool:
        """An all-in or timing attack is read and our army is still small: army before economy."""
        from bot.build_read import Signal

        bot = self.bot
        read = bot.scouting.read
        danger = any(read.has(s) for s in (Signal.TIMING_ATTACK, Signal.ONE_BASE, Signal.EARLY_POOL, Signal.PROXY))
        if danger and bot.time < 7 * 60 and bot.army.army_supply() < 24 and not bot.army.rush.beaten:
            return True
        # Reads can miss (a CheatInsane ling flood read as "greedy"): being out-armied at home counts too.
        if bot.time - bot.army.outmatched_at < 45 and bot.time < 10 * 60:
            return True
        if bot.army.rush.weaker:
            return True
        return self.rebuilding() or self.units_first()

    def losing_early(self) -> bool:
        """An early attack is here that our first units don't clearly beat: all money into gateways and units."""
        bot = self.bot
        return bot.time < 6 * 60 and (bot.scouting.read.response.rushed or bot.time - bot.army.outmatched_at < 20
                                      or bot.army.rush.weaker or bot.army.rush.pressed)

    def losing(self) -> bool:
        """Our army is being beaten right now, or what comes at our bases is bigger than it."""
        bot = self.bot
        return config.UNITS_FIRST and not self.second_base_due() and (
            bot.army.beaten or bot.army.rush.weaker or bot.time - bot.army.outmatched_at < config.BEATEN_SECONDS)

    def holding(self) -> bool:
        """Against Protoss: an attack from two bases is on its way, and we have two that are finished (bot/pvp.py, hold).

        If we waited with the second one (bot/two_gates.py) it need not be finished. In a practice game it was begun at 4:53, then came
        probes and a Twilight Council, and at 5:35 2,850 of ours met 3,900."""
        if self.bot.pvp is None:
            return False
        halls = self.bot.townhalls
        return (halls.ready.amount >= 2 or self.two_gates.waited and halls.amount == 2) and self._two_base_attack()

    @per_step
    def _two_base_attack(self) -> bool:
        from bot.build_read import Signal

        bot = self.bot
        army, sc = bot.army, bot.scouting
        looked = sc.army_located() and (sc.army_over_there() or bot.state.score.killed_value_units >= config.PVP_HOLD_BEATEN)
        on = hold(bot.time, self._held, sc.read.has(Signal.TIMING_ATTACK), sc.base_count(), army.value(army.units()),
                  sc.army_estimate(), looked)
        if on != self._held:
            self.held_for += 0.0 if on else bot.time - self._held_since
            self._held, self._held_since = on, bot.time
            log.info("[%s] %s: our army %.0f, theirs about %.0f", bot.time_formatted,
                     "everything into units, an attack from two bases is coming" if on else "back to the normal plan",
                     army.value(army.units()), sc.army_estimate())
        return on

    def second_base_due(self) -> bool:
        """An early rush kept us on one base, and our army beats what is left of it with ease.

        In a practice game against an early pool with Banelings that was so from 3:30 on. But we had just lost a fifth of the
        army, which blocks a nexus for 90 s: the second base started at 4:42 to 5:07, with 21 probes waiting for it.
        The same after an attack from one base that we waited for (bot/two_gates.py)."""
        if self.two_gates.over():
            return True
        return config.SECOND_BASE_FIRST and self.most_bases < 2 and self.bot.army.rush.ahead

    def units_first(self) -> bool:
        """The money goes into units before bases, tech, upgrades and more probes. With a little more than that banked
        every gateway is busy, and small things may be bought again. Not for a whole war: in one test game this was on for
        six minutes, 64 probes went down to 29 and none was replaced."""
        return (self.losing() and self.bot.minerals < config.UNITS_FIRST_BANK
                and self.losing_for < config.UNITS_FIRST_AT_MOST)

    def _time_the_losing(self) -> None:
        now = self.bot.time
        if self.losing():
            if now - self._losing_last > config.LOSING_PAUSE:
                self._losing_since = now
            self._losing_last = now
            self.losing_for = now - self._losing_since
        elif now - self._losing_last > config.LOSING_PAUSE:
            self.losing_for = 0.0

    def gates_fed(self) -> bool:
        """Units come first, and they have all the money they can use: no gateway waits for it, and there is a stalker's
        price for each one that is ready again in a few seconds. What is left may go into probes and geysers."""
        bot = self.bot
        if not config.SPARE_FOR_PROBES or bot.army.waiting_production:
            return False
        soon = bot.army.gates_ready_within(5.0)
        return bot.minerals >= 75 + 125 * soon and bot.supply_left >= 2 + 2 * soon

    def last_probes(self) -> bool:
        """So few probes left that the next one must not wait. In one ladder game the last one died with 30 minerals
        in the bank, and four healthy stalkers then stood there for eight minutes until we lost."""
        bot = self.bot
        return bool(bot.townhalls.ready) and bot.time > 60 and bot.workers.amount < config.LAST_PROBES

    def may_buy(self, what: U | Up) -> bool:
        """Affordable, and not with the money for the next nexus or the first immortal, or the gas for Blink: the army waits for those too."""
        if self.gas_for_blink and what is Up.BLINKTECH:
            return self.bot.can_afford(what)
        first_immortal = config.PVP_IMMORTAL_FIRST and self.saving_for is U.IMMORTAL and not self.immortals()
        if self.gas_for_blink or config.ALL_WAIT_FOR_NEXUS and self.saving_for is U.NEXUS or first_immortal and what is not Up.BLINKTECH:
            return self.bot.can_spend(what)
        return self.bot.can_afford(what)

    def rebuilding(self) -> bool:
        """Our army was mostly wiped out: put everything into units until it is back.

        Seen vs CheatInsane: after losing the army the bot kept buying probes, cannons and
        nexuses with all its income and never rebuilt, then died.
        """
        army = self.bot.army
        return self.bot.time > 6 * 60 and army.army_supply() < 0.35 * army.peak_army_supply

    def wants_probes(self) -> bool:
        bot = self.bot
        return bot.economy.workers_total() + len(bot.prism_cargo_workers()) < bot.economy.ideal_worker_count()

    def train_probes(self) -> None:
        bot = self.bot
        wanted = bot.economy.ideal_worker_count()
        rich = config.REBUILD_ALL_BANK and bot.minerals >= config.REBUILD_PROBES_FROM and bot.time > 6 * 60
        long_war = self.losing_for >= config.UNITS_FIRST_AT_MOST      # dead probes are replaced, up to the limit below
        if self.rebuilding() and not rich and not long_war and not self.last_probes():
            return
        if self.under_threat() and not rich and not self.gates_fed():
            # Stop around 2-base saturation and build units; tighter while the army is tiny.
            wanted = min(wanted, 30 if bot.army.army_supply() < 10 else 38)
        elif (config.PROBES_FROM_BANK and bot.time < config.PROBES_FROM_BANK_UNTIL and self.bases >= 2
              and bot.minerals >= config.PROBES_FROM_BANK_MINERALS):
            wanted = min(config.MAX_WORKERS, wanted + config.PROBES_FROM_BANK_EXTRA)
        wanted = min(wanted, self.two_gates.most_probes())
        if self.holding():
            wanted = min(wanted, config.PVP_HOLD_PROBES)
        elif self.push_expected() and bot.townhalls.amount == 2:
            wanted = min(wanted, config.PVT_PUSH_PROBES)
        have = bot.economy.workers_total() + bot.already_pending(U.PROBE) + len(bot.prism_cargo_workers())
        if have >= wanted:
            return
        if self.saving_for in (U.ZEALOT, U.STALKER, U.SENTRY) and have >= config.IMMINENT_PROBES and bot.minerals < 150:
            return
        away = bot.economy.closed | bot.economy.unsafe_bases
        if len(away) >= bot.townhalls.ready.amount:
            away = bot.economy.closed
        for nexus in bot.townhalls.ready.idle:
            if have >= wanted or not (bot.can_afford if have < config.PROBES_BEFORE_NEXUS else self.may_buy)(U.PROBE):
                return
            if nexus.tag in away:
                continue      # the probes just ran away from there, or the army has given it up for now
            nexus.train(U.PROBE)
            have += 1

    # --------------------------------------------------------------- chrono --
    def chrono(self) -> None:
        bot = self.bot
        keep = bot.army.recall.reserve()    # their last 50 energy bring a group home
        casters = bot.townhalls.ready.filter(lambda n: n.energy >= (100 if n.tag in keep else 50))
        if not casters:
            return
        targets: list[Unit] = []
        if self.first_eyes_pending():
            targets += [r for r in bot.structures(U.ROBOTICSFACILITY).ready if not r.is_idle]
        if (bot.pvt is not None and bot.pvt.first and not self.no_time_for_colossi()
                or bot.pvz is not None and config.PVZ_EARLY and self.colossi() <= config.PVZ_COLOSSI_FIRST):
            targets += [r for r in bot.structures(U.ROBOTICSFACILITY).ready
                        if r.orders and "COLOSSUS" in r.orders[0].ability.id.name]
        if self._energy_for_a_colossus() and not targets:
            casters = casters.filter(lambda n: n.energy >= 100)      # the rest is for the first colossus and the lance
            if not casters:
                return
        if self.colossi_early():
            targets += [b for b in bot.structures(U.ROBOTICSBAY).ready if b.orders]
        if self.holding():
            targets += [r for r in bot.structures(U.ROBOTICSFACILITY).ready if r.orders and "IMMORTAL" in r.orders[0].ability.id.name]
        if self.under_threat() or self.holding():
            targets += [g for g in bot.structures({U.WARPGATE, U.GATEWAY}).ready if not g.is_idle or g.type_id == U.WARPGATE]
        targets += [s for s in bot.structures(U.TWILIGHTCOUNCIL).ready
                    if self._is_researching(s) and self.upgrade_state(Up.CHARGE) == 0]  # Blink
        if config.PVP_CHRONO_IMMORTALS and bot.pvp is not None and not self.rebuilding():
            targets += [r for r in bot.structures(U.ROBOTICSFACILITY).ready
                        if r.orders and any(n in r.orders[0].ability.id.name for n in ("IMMORTAL", "DISRUPTOR"))]
        if bot.pvz is not None:
            targets += [r for r in bot.structures(U.ROBOTICSFACILITY).ready
                        if r.orders and "COLOSSUS" in r.orders[0].ability.id.name]
            targets += [s for s in bot.structures(U.STARGATE).ready if not s.is_idle]
        if bot.army.shipwatch.tempests():
            targets += [s for s in bot.structures(U.STARGATE).ready if not s.is_idle]
        if bot.pvt is not None and not self.rebuilding():
            targets += [r for r in bot.structures(U.ROBOTICSFACILITY).ready
                        if r.orders and any(n in r.orders[0].ability.id.name for n in ("IMMORTAL", "COLOSSUS"))]
            targets += [b for b in bot.structures(U.ROBOTICSBAY).ready if b.orders]
        if bot.time < 240 or (config.CHRONO_PROBES_FIRST and not self.under_threat() and self.wants_probes()):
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

    def _energy_for_a_colossus(self) -> bool:
        """The first one is begun soon. Against Zerg it went without chrono boost for 16 s in a practice game: all energy was used up."""
        if self.colossi() >= 1:
            return False
        if self.bot.pvz is not None:
            bay_in, robos = self.bay_in(), self.bot.structures(U.ROBOTICSFACILITY).ready
            return (self.bot.pvz.colossi > 0 and bool(robos) and bay_in is not None and bay_in < config.PVZ_CHRONO_FOR_BAY
                    and not self.under_threat())
        return self.colossi_early() and self.count(U.ROBOTICSBAY) > 0

    @staticmethod
    def _is_researching(s: Unit) -> bool:
        return bool(s.orders) and "RESEARCH" in s.orders[0].ability.id.name

    # ------------------------------------------------------------- upgrades --
    async def research_warpgate(self) -> None:
        """Patch 5.0.16 moved Warpgate research to the Gateway; it is unclear if 5.0.17 kept that.

        So we ask the game which building offers it instead of assuming.
        """
        bot = self.bot
        # Read it every step, whatever we remember ordering: at normal game speed the order can show up a step late.
        state = self.upgrade_state(Up.WARPGATERESEARCH)
        self.warpgate_done = state >= 1
        if state > 0 or not bot.can_afford(Up.WARPGATERESEARCH) or bot.army.rush.units_first() is not None:
            return
        candidates = list(bot.structures(U.CYBERNETICSCORE).ready.idle) + list(bot.structures(U.GATEWAY).ready.idle)
        if not candidates:
            return
        abilities = await bot.get_available_abilities(candidates)
        for building, ab in zip(candidates, abilities):
            if AbilityId.RESEARCH_WARPGATE in ab:
                building(AbilityId.RESEARCH_WARPGATE)
                log.info("[%s] warpgate research from %s", bot.time_formatted, building.type_id.name)
                return

    def note_upgrades(self) -> None:
        """The log says when each upgrade begins and when it is done."""
        if self.bot.time - self._upgrades_looked_at < 1.0:
            return
        self._upgrades_looked_at = self.bot.time
        for up in (Up.BLINKTECH, Up.CHARGE, Up.EXTENDEDTHERMALLANCE, Up.PSISTORMTECH, *FORGE_UPGRADES):
            state = self.upgrade_state(up)
            stage = 0 if state <= 0 else 1 if state < 1 else 2
            if stage > self._upgrades_noted.get(up, 0):
                self._upgrades_noted[up] = stage
                log.info("[%s] upgrade %s %s", self.bot.time_formatted, up.name, "begins" if stage == 1 else "is done")

    def upgrades(self) -> None:
        bot = self.bot
        if self.units_first() or self.holding():
            return
        if bot.structures(U.TWILIGHTCOUNCIL).ready:
            # Blink first against every race: stalkers are the core of the army.
            if self.upgrade_state(Up.BLINKTECH) == 0:
                if self.may_buy(Up.BLINKTECH) and not self.losing_early() and not self.blink_waits():
                    bot.research(Up.BLINKTECH)
            elif self.charge_due() and self.upgrade_state(Up.CHARGE) == 0 and self.may_buy(Up.CHARGE):
                bot.research(Up.CHARGE)
        # Against Protoss templar only become archons.
        if bot.pvp is None and bot.structures(U.TEMPLARARCHIVE).ready and self.upgrade_state(Up.PSISTORMTECH) == 0:
            if self.may_buy(Up.PSISTORMTECH):
                bot.research(Up.PSISTORMTECH)
        if bot.pvz is not None and bot.pvz.air_weapons and bot.structures(U.CYBERNETICSCORE).ready.idle:
            wanted = next((up for up in FLYER_UPGRADES if self.upgrade_state(up) == 0), None)
            if wanted is not None and bot.can_spend(wanted):
                bot.research(wanted)
        ordered: set[Up] = set()
        for _ in can_start(bot.structures(U.FORGE)):
            for up in self.forge_order():
                if up in ordered or self.upgrade_state(up) > 0:
                    continue
                prev = PREVIOUS_LEVEL.get(up)
                if prev is not None and self.upgrade_state(prev) < 1:
                    continue  # previous level still researching
                if not self.may_buy(up):
                    return  # save up for the next one in order
                # research() returns False if the requirement (Twilight for level 2+) is missing
                if bot.research(up):
                    ordered.add(up)
                    break

    def forge_order(self) -> list[Up]:
        """Against Zerg weapons 2 before armor 1: with it a Colossus kills a zergling in one shot instead of two."""
        if self.bot.pvz is None or not config.PVZ_WEAPONS_FIRST:
            return FORGE_UPGRADES
        weapons = Up.PROTOSSGROUNDWEAPONSLEVEL2
        rest = [up for up in FORGE_UPGRADES if up is not weapons]
        return [*rest[:1], weapons, *rest[1:]]

    def charge_time(self) -> float:
        plan = self.bot.pvp
        return config.PVP_CHARGE_TIME if plan is not None and not plan.air else config.CHARGE_TIME

    def charge_due(self) -> bool:
        """At its time, or as soon as zealots are a good part of the army: slow ones hardly reach anybody."""
        bot = self.bot
        many = (config.CHARGE_FOR_ZEALOTS and bot.time > config.PVP_CHARGE_TIME
                and bot.units(U.ZEALOT).amount >= config.CHARGE_ZEALOTS)
        soon_many = (bot.pvt is not None and bot.pvt.first > 0 and bot.army.army_supply() >= config.PVT_CHARGE_ARMY
                     and bot.time >= config.PVT_CHARGE_FROM)
        return many or soon_many or bot.time > self.charge_time()

    def blink_wanted(self) -> bool:
        """Blink not started yet, and enough army standing to spend 300/250 on it."""
        return self.upgrade_state(Up.BLINKTECH) == 0 and self.bot.army.army_supply() >= config.BLINK_MIN_ARMY

    def morph_warpgates(self) -> None:
        if not self.warpgate_done:
            return
        bot = self.bot
        gates = bot.structures(U.GATEWAY).ready
        ready = can_start(gates)
        if self.losing_early():
            # One at a time: with all of them changing at once nothing can be made for 7 s in the middle of the fight.
            changing = gates.filter(lambda g: g.orders and g.orders[0].ability.id == AbilityId.MORPH_WARPGATE)
            ready = [] if changing else ready[:1]
        for g in ready:
            # 5.0.16 made the transform cost 25/25; 5.0.17 made it free again. Guard in case of a rollback.
            if bot.minerals < 25 or bot.vespene < 25:
                return
            g(AbilityId.MORPH_WARPGATE)

    def spare(self, minerals: int, gas: int, saved_for: U | None = None) -> bool:
        """This much money (at least config.SPARE_GAS of gas) is lying around after the stalkers took theirs.
        What we are saving for `saved_for` itself counts as lying around.

        Extra tech is only bought from spare money. In test games every version that bought it earlier reached
        the first big fight (9:00-10:00) with 33-42 Blink stalkers instead of 47, and traded worse for it.
        """
        bot = self.bot
        own = saved_for is not None and self._saved_for == saved_for
        reserve_minerals, reserve_gas = (0, 0) if own else (bot.reserve_minerals, bot.reserve_vespene)
        return (bot.minerals - reserve_minerals >= minerals and bot.vespene - reserve_gas >= gas
                and bot.army.army_supply() >= config.EXTRA_TECH_ARMY)

    def phoenixes(self) -> float:
        bot = self.bot
        return bot.units(U.PHOENIX).filter(lambda u: not u.is_hallucination).amount + bot.already_pending(U.PHOENIX)

    def phoenixes_wanted(self) -> int:
        """Two guards, plus the hunting group when scouting has seen something for it to hunt."""
        bot = self.bot
        ready = bot.time > config.HUNTERS_FROM and self.spare(150, config.SPARE_GAS) and not self.under_threat()
        hunters = bot.midgame.hunters if ready else 0
        return config.PHOENIX_GUARDS + hunters

    @per_step
    def immortals(self) -> float:
        return self.bot.units(U.IMMORTAL).amount + self.bot.already_pending(U.IMMORTAL)

    @per_step
    def disruptors(self) -> float:
        return self.bot.units(U.DISRUPTOR).amount + self.bot.already_pending(U.DISRUPTOR)

    def immortal_due(self) -> U | None:
        """Against Protoss: a robotics facility is free, or will be in a moment. The money for its next immortal or
        disruptor comes first."""
        bot = self.bot
        unit = self.robo_unit_wanted() if bot.pvp is not None else None
        if unit is None or bot.supply_left < 4 or self.losing_early() and not self.two_gates.above or self._no_gas_for(unit):
            return None
        return unit if self._robo_free(config.PVP_SAVE_AHEAD) or self._first_robo_soon() else None

    def _first_robo_soon(self) -> bool:
        """Our only robotics facility stands in a few seconds. The money for its first immortal is there by then.

        Minomega's attack met us at 5:33 on the ladder with one immortal in it (5231266). Ours came at 6:08, 72 s after the robotics
        facility: it built an observer first, then waited 15 s for gas that went into the first weapon upgrade."""
        bot = self.bot
        robos = bot.structures(U.ROBOTICSFACILITY)
        return (config.PVP_IMMORTAL_FIRST and robos.amount == 1 and not robos.ready
                and (1 - robos.first.build_progress) * config.ROBOTICS_SECONDS < config.PVP_FIRST_IMMORTAL_AHEAD)

    def wants_disruptor_bay(self) -> bool:
        """After the first immortals, and not from the money for an army that is being beaten."""
        plan = self.bot.pvp
        return (plan is not None and plan.disruptors > 0 and self.immortals() >= config.PVP_IMMORTALS_BEFORE_BAY
                and bool(self.bot.structures(U.ROBOTICSFACILITY).ready) and self.upgrade_state(Up.BLINKTECH) > 0
                and not self.under_threat() and not self._no_gas_for(U.ROBOTICSBAY))

    def _robo_free(self, ahead: float) -> bool:
        """Does a robotics facility take the next unit now, or in a moment? One without power takes no order: until it has a
        pylon again, nothing waits for it."""
        return any(r.is_powered and (r.is_idle or r.orders[0].progress > ahead)
                   for r in self.bot.structures(U.ROBOTICSFACILITY).ready)

    def _no_gas_for(self, unit: U) -> bool:
        """Not enough and next to none coming. Waiting for it with every geyser empty, nothing would ever be built again,
        not even the nexus with new ones."""
        bot = self.bot
        return (bot.vespene < bot.calculate_cost(unit).vespene
                and bot.state.score.collection_rate_vespene < config.PVP_GAS_COMING)

    @per_step
    def colossi(self) -> float:
        return self.bot.units(U.COLOSSUS).amount + self.bot.already_pending(U.COLOSSUS)

    def bay_in(self) -> float | None:
        """Seconds until a Robotics Bay stands: 0 when one does, None when none is being built."""
        bays = self.bot.structures(U.ROBOTICSBAY)
        if not bays:
            return None
        return 0.0 if bays.ready else (1 - max(b.build_progress for b in bays)) * config.BAY_SECONDS

    def time_for_splash(self) -> bool:
        """Against Terran, while units come first: they are stronger on paper, but nobody fights us or is on the way. Then bay,
        lance and the next facility are bought all the same. More stalkers instead of them lost to marines every time."""
        bot = self.bot
        return (config.PVT_SPLASH and bot.pvt is not None and bot.pvt.first > 0 and not self.rebuilding()
                and not bot.army.in_combat and bot.scouting.incoming_army() is None)

    def robo_due(self) -> U | Up | None:
        """Against Terran and Zerg, what the money goes into first: the bay once it is time, the lance once there are colossi,
        and the next unit when a robotics facility is free or will be in a moment. Behind the gateways the stalkers took all
        the gas, and the first colossus was out at 10:14."""
        bot = self.bot
        plan = bot.pvt or bot.pvz
        enough = config.PVT_ROBO_ARMY if bot.pvt is None else config.PVT_TECH_ARMY
        if plan is None or self.no_time_for_colossi() or bot.army.army_supply() < enough or bot.army.shipwatch.short() > 0:
            return None
        if not self.units_first() or self.time_for_splash():
            if (bot.pvt is not None and bot.pvt.first and self.count(U.ROBOTICSBAY) and self.count(U.ROBOTICSFACILITY) < bot.pvt.robos
                    and bot.scouting.incoming_army() is None):      # its first unit is out 75 s from now: too late for the fight that comes
                return U.ROBOTICSFACILITY
            bay = bot.structures(U.ROBOTICSBAY)
            if (plan.bay and plan.colossi and not self.count(U.ROBOTICSBAY) and not self.small_army()
                    and bot.structures(U.ROBOTICSFACILITY).ready and not self._no_gas_for(U.ROBOTICSBAY)
                    and (bot.pvz is None or not self.third_base_first())):
                return U.ROBOTICSBAY
            if (bot.pvt is not None and can_start(bay) and self.upgrade_state(Up.EXTENDEDTHERMALLANCE) == 0
                    and self.enough_for_lance() and not self.third_base_first()):
                return Up.EXTENDEDTHERMALLANCE
        unit = self.robo_unit_wanted()
        if unit is None or self._no_gas_for(unit):
            return None
        if bot.supply_left < bot.calculate_supply_cost(unit) and not self.early_colossus(unit):
            return None
        if (config.PVT_EARLY and bot.pvt is not None and unit is U.COLOSSUS
                and self.bay_in() > (0 if self.third_base_first() else config.PVT_SAVE_FOR_BAY)):
            return None
        return unit if self._robo_free(config.PVT_SAVE_AHEAD) else None

    def early_colossus(self, unit: U | None) -> bool:
        """The first ones against Terran and Zerg wait for their six supply with the money put aside. Else gateways and probes take
        every two that come free: the bay stood at 4:32, the first colossus was begun at 5:02."""
        pvt, pvz = self.bot.pvt, self.bot.pvz
        first = (pvt.first if pvt is not None and config.PVT_FIRST_PUSH
                 else config.PVZ_COLOSSI_FIRST if pvz is not None and config.PVZ_EARLY else 0)
        return unit is U.COLOSSUS and self.colossi() < first and self.bot.supply_used < config.ROBO_FIRST_SUPPLY

    def third_base_first(self) -> bool:
        """The third nexus is due and not placed yet. It fits in before the first colossus. Once that one held its money back, and then
        its longer range did while it waited for gas, the nexus came at 5:16 in one game, 45 seconds later than in the others."""
        until = config.PVT_THIRD_FIRST_UNTIL if self.bot.pvz is None else config.PVZ_THIRD_FIRST_UNTIL
        return self.bases == 2 and self.bot.time < until and self.want_nexus()

    def colossi_early(self) -> bool:
        """Against Terran: robotics facility and bay come before Twilight Council, forge and a second observer, and more geysers
        pay for them. Not while an early attack is here or read, and not against an army that colossi are no answer to."""
        plan = self.bot.pvt
        return config.PVT_EARLY and plan is not None and plan.first > 0 and not self.no_time_for_colossi()

    def no_time_for_colossi(self) -> bool:
        """An early attack that our first units don't clearly beat. Against Terran only once it is on our side of the map: a
        colossus is out 40 s after its start, and against 20 marines it is worth more than the four stalkers of its price."""
        bot, rush = self.bot, self.bot.army.rush
        if not (config.PVT_EARLY and bot.pvt is not None and bot.pvt.first and rush.weaker):
            return self.losing_early()
        return (rush.fighting or rush.near_ratio < 99.0 or bot.scouting.read.response.rushed or rush.proxied
                or bot.time - bot.army.outmatched_at < 20 or bot.scouting.incoming_army() is not None)

    def colossi_come_first(self) -> bool:
        """The first of them are not on their way yet: other tech waits, but not forever."""
        return (self.colossi_early() and self.colossi() < config.PVT_FORGE_AFTER and self.bot.time < config.PVT_FORGE_AT_LATEST)

    def blink_waits(self, research: bool = True) -> bool:
        """Twilight Council after the first colossus and its longer range, Blink after the second colossus: it had taken the gas
        for that one, which was out at 7:05 then, 20 s after the push."""
        if self.bot.pvp is not None:
            return self._immortals_first(research)
        if self.bot.time >= config.PVT_BLINK_AT_LATEST or not self.colossi_early() or self.bot.army.shipwatch.wanted():
            return False
        return self.colossi() < (2 if research else 1) or not self.upgrade_state(Up.EXTENDEDTHERMALLANCE)

    def _immortals_first(self, research: bool) -> bool:
        """Against Protoss: Twilight Council after the first immortal has been begun, Blink after the second."""
        if not config.PVP_ROBO_FIRST or self.bot.pvp.air or self.bot.time >= config.PVP_BLINK_AT_LATEST:
            return False
        return self.immortals() < (2 if research else 1)

    def enough_for_lance(self) -> bool:
        """The longer range takes 100 s and the gas of three stalkers. Against a push that can come any moment these help sooner."""
        plan = self.bot.pvt
        return plan is None or (self.colossi() >= min(config.PVT_LANCE_COLOSSI, plan.first or 1) and not self.push_expected(0.0)
                                and not self.push_expected(config.PVT_LANCE_LEAD, config.PVT_LANCE_AT_LATEST))

    def _colossi_first(self) -> bool:
        """Against Terran storm waits for a few colossi, or for gas that nothing else uses. The tech for both costs 1,300."""
        bot = self.bot
        return (bot.pvt is not None and bot.pvt.colossi > 0 and self.colossi() < config.PVT_COLOSSI_BEFORE_STORM
                and bot.vespene < config.PVT_STORM_GAS)

    def _free_a_robo(self) -> None:
        """Enemies we can't see are at our bases or with our army, and we have no observer: it comes before everything else."""
        bot = self.bot
        if (not config.EYES_AT_ONCE or bot.units({U.OBSERVER, U.OBSERVERSIEGEMODE}) or bot.already_pending(U.OBSERVER)
                or not bot.army.blind_spots()):
            return
        robos = bot.structures(U.ROBOTICSFACILITY).ready
        if not robos or can_start(robos):
            return
        left = {r: (1 - r.orders[0].progress) * next((t for n, t in ROBO_SECONDS.items() if n in r.orders[0].ability.id.name), 30.0)
                for r in robos if r.orders}
        if left and min(left.values()) > config.EYES_WAIT:
            robo = max(left, key=left.get)
            robo(AbilityId.CANCEL_LAST)
            log.info("[%s] no observer against hidden enemies: %s cancelled", bot.time_formatted, robo.orders[0].ability.id.name)

    def prism_for_probes(self) -> bool:
        """It carries probes to new bases. That is worth 250 minerals only when they are to spare."""
        bot = self.bot
        return (bot.time > (300 if bot.pvz is None else config.PVZ_PRISM_TIME)
                and (not config.PRISM_FROM_BANK or bot.minerals - bot.reserve_minerals >= config.PRISM_BANK))

    def prism_for_attack(self) -> bool:
        """The first big attack leaves soon, and new units should arrive with it (bot/front_prism.py). The big robots it fights with
        come first."""
        bot = self.bot
        if (not config.FRONT_PRISM or bot.time < config.FRONT_PRISM_FROM or bot.supply_used < config.FRONT_PRISM_SUPPLY
                or self.units_first() or bot.army.in_combat):
            return False
        unit = self.robo_unit_wanted()
        if unit is None or bot.pvp is None and 200 - bot.supply_used < bot.calculate_supply_cost(unit):
            return True     # nothing else to do for the robotics facility: against Zerg it stood idle at 198 supply after two colossi
        robots = self.colossi() + self.immortals() + self.disruptors()
        return robots >= (config.FRONT_PRISM_AFTER if bot.pvp is None else config.FRONT_PRISM_AFTER_PVP)

    def second_observer_due(self) -> bool:
        """One goes with the army, one stays at home. Against Terran, when an early Starport is all we have seen, two colossi come
        before it: in two practice games it stood in their way, and the second colossus was out at 6:52 and 7:15 instead of 6:30.
        Once a Banshee has been seen one immortal does. Against Phobos both observers came first, and four Cyclones met no immortal."""
        from bot.build_read import CLOAK_UNITS

        bot, plan = self.bot, self.bot.pvt
        if (bot.pvz is not None and bot.time < config.PVZ_SECOND_OBSERVER and not bot.scouting.read.response.need_detection
                and self.robo_unit_wanted() is U.COLOSSUS):
            return False
        if bot.time > config.SECOND_OBSERVER_FROM:
            return True
        if not bot.scouting.read.response.need_detection:
            return False
        if plan is not None and self.immortals() + self.colossi() < config.PVT_SECOND_EYES_AFTER:
            return False
        colossi_first = config.PVT_EARLY and plan is not None and plan.first > 0 and self.colossi() < config.PVT_FORGE_AFTER
        return not colossi_first or any(t in bot.scouting.first_seen for t in CLOAK_UNITS)

    def train_robo(self) -> None:
        bot = self.bot
        resp = bot.scouting.read.response
        self._observers_wanted = 2 if self.second_observer_due() else 1
        self._free_a_robo()
        # Against Protoss an immortal comes before the observer, unless something cloaked is about or there is no gas for it. A few
        # come before the prism.
        immortal_can_wait = (not bot.can_afford(U.IMMORTAL) if not config.PVP_IMMORTAL_FIRST
                             else self._no_gas_for(U.IMMORTAL) or self.robo_unit_wanted() is not U.IMMORTAL)
        # With an attack on its way the second one comes first too: the observer made it 15 s late for the fight on Ley Lines.
        observer_first = (bot.pvp is None or resp.need_detection or self.eyes_first() is U.OBSERVER or immortal_can_wait
                          or self.immortals() >= (config.PVP_HOLD_IMMORTALS if self.holding() or self.two_gates.on else 1))
        prism_first = bot.pvp is None or self.immortals() >= min(config.PVP_PRISM_FROM_IMMORTALS, bot.pvp.immortals)
        if bot.pvt is not None:
            prism_first = self.robo_unit_wanted() is None or self.colossi() + self.immortals() >= config.PVT_PRISM_FROM
        if bot.pvz is not None:
            prism_first = self.colossi() >= bot.pvz.colossi
        for robo in can_start(bot.structures(U.ROBOTICSFACILITY)):
            observers = bot.units({U.OBSERVER, U.OBSERVERSIEGEMODE}).amount + bot.already_pending(U.OBSERVER)
            prisms = bot.units({U.WARPPRISM, U.WARPPRISMPHASING}).filter(lambda u: not u.is_hallucination).amount
            prisms += bot.already_pending(U.WARPPRISM)
            if observers < self._observers_wanted and observer_first and bot.can_afford(U.OBSERVER):
                robo.train(U.OBSERVER)
            elif self.eyes_first() is U.OBSERVER:
                return  # its gas is a few seconds away: no warp prism before it
            elif prisms < 1 and bot.can_afford(U.WARPPRISM) and (self.prism_for_attack() or prism_first and self.prism_for_probes()):
                robo.train(U.WARPPRISM)
                log.info("[%s] robotics facility starts a warp prism", bot.time_formatted)
            else:
                unit = self.robo_unit_wanted()
                if unit is U.COLOSSUS and self.bay_in() != 0:
                    return  # the bay stands in a few seconds
                if unit is not None and bot.can_spend(unit):
                    robo.train(unit)
                    log.info("[%s] robotics facility starts a %s", bot.time_formatted, unit.name)

    def stargate_time(self) -> float:
        """Stargate for the phoenix guards: earlier once air or drop units have been seen."""
        from bot.build_read import Signal
        from bot.recon import GUARD_TARGETS

        sc, plan = self.bot.scouting, self.bot.pvt
        if (plan is not None and plan.first and self.colossi() < config.PVT_PHOENIXES_AFTER and self.bot.time < config.PVT_PHOENIXES_BY
                and not any(t in sc.first_seen for t in PHOENIX_PREY)):
            return config.PVT_PHOENIXES_BY       # stargate and two phoenixes cost the gas of the first two colossi
        seen_air = any(t in sc.first_seen for t in GUARD_TARGETS - {U.OVERLORD, U.OVERSEER})
        if sc.read.has(Signal.AIR) or seen_air:
            return 240
        if config.SPARE_FOR_PROBES and sc.read.has(Signal.TIMING_ATTACK):
            return config.STARGATE_AFTER_ATTACK    # its 150 gas is three stalkers
        return config.STARGATE_TIME if self.bot.pvp is None else config.PVP_STARGATE_TIME

    def next_flyer(self) -> U | None:
        """Against Zerg: what an idle stargate should build now."""
        bot = self.bot
        have = {t: bot.units(t).filter(lambda u: not u.is_hallucination).amount + bot.already_pending(t)
                for t in (U.VOIDRAY, U.CARRIER)}
        return bot.pvz.next_flyer(round(self.phoenixes()), round(have[U.VOIDRAY]), round(have[U.CARRIER]),
                                  bool(bot.structures(U.FLEETBEACON).ready))

    def flyer_room(self) -> int:
        """Supply the gateways leave free near 200: what the stargates can start next."""
        bot = self.bot
        unit = self.next_flyer() if bot.pvz is not None and bot.structures(U.STARGATE).ready else None
        return 0 if unit is None else round(bot.calculate_supply_cost(unit)) * bot.structures(U.STARGATE).ready.amount

    def train_flyers(self) -> None:
        bot = self.bot
        if self.units_first():
            return         # a Carrier fights in 64 s, a warped-in stalker in 4
        for sg in can_start(bot.structures(U.STARGATE)):
            unit = self.next_flyer()
            if unit is None or not bot.can_spend(unit) or bot.supply_left < bot.calculate_supply_cost(unit):
                return
            sg.train(unit)
            log.info("[%s] stargate starts a %s", bot.time_formatted, unit.name)

    def void_rays_missing(self) -> int:
        bot = self.bot
        return bot.army.shipwatch.void_rays() - bot.units(U.VOIDRAY).amount - round(bot.already_pending(U.VOIDRAY))

    @per_step
    def tempests_missing(self) -> int:
        """Against Battlecruisers (bot/shipwatch.py): how many the stargates have to make now, those on their way counted. 0 before the
        Fleet Beacon stands."""
        bot = self.bot
        wanted = bot.army.shipwatch.tempests()
        if not wanted or not bot.structures(U.FLEETBEACON).ready:
            return 0
        return max(0, wanted - bot.units(U.TEMPEST).amount - round(bot.already_pending(U.TEMPEST)))

    def tempest_due(self) -> bool:
        """A stargate could start one now: its money is kept, or the gateways take it 125 at a time."""
        return self.tempests_missing() > 0 and bool(can_start(self.bot.structures(U.STARGATE)))

    def leaves_a_tempest(self, unit: U) -> bool:
        """After paying for this unit there is enough for the Tempest that is due, or for the Fleet Beacon before it. In a replayed match
        the Stalkers took the money: the beacon began 45 s after the stargate stood, the first Tempest 80 s after the beacon."""
        bot = self.bot
        if self.tempest_due():
            due = U.TEMPEST
        elif self.saving_for is U.FLEETBEACON and bot.army.shipwatch.tempests():
            due = U.FLEETBEACON
        else:
            return True
        cost, needed = bot.calculate_cost(unit), bot.calculate_cost(due)
        return bot.minerals - cost.minerals >= needed.minerals and bot.vespene - cost.vespene >= needed.vespene

    def tempest_supply(self) -> int:
        """Supply the gateways leave free near 200 for what the stargates start next, and for the round after that: in a replayed match
        14 Zealots and 18 Stalkers had filled 194 when the second Tempest was out."""
        return 5 * min(self.tempests_missing(), config.SHIP_TEMPEST_ROUNDS * self.bot.structures(U.STARGATE).ready.amount)

    def train_stargate(self) -> None:
        """Keep the phoenix guards alive, and the hunting group when there is one."""
        bot = self.bot
        if bot.pvz is not None:
            self.train_flyers()
            return
        for sg in can_start(bot.structures(U.STARGATE)):
            if self.tempests_missing() > 0:
                if bot.can_afford(U.TEMPEST) and bot.supply_left >= 5:
                    sg.train(U.TEMPEST)
                    log.info("[%s] stargate starts a TEMPEST against battlecruisers", bot.time_formatted)
                return
            if self.void_rays_missing() > 0:
                if bot.can_afford(U.VOIDRAY) and bot.supply_left >= 4:
                    sg.train(U.VOIDRAY)
                    log.info("[%s] stargate starts a VOIDRAY against battlecruisers", bot.time_formatted)
                return
            if self.phoenixes() >= self.phoenixes_wanted() or self.rebuilding() or self.units_first():
                return
            if self.may_buy(U.PHOENIX) and bot.supply_left >= 2 and not self._robo_needs_the_last_supply():
                sg.train(U.PHOENIX)

    def _robo_needs_the_last_supply(self) -> bool:
        """A colossus takes 6. In a test game the third to fifth phoenix took the room from 190 supply on, and there was no colossus ever after."""
        bot = self.bot
        unit = self.robo_unit_wanted() if bot.pvt is not None and config.ROOM_FOR_PLAN else None
        if unit is None or self.phoenixes() < config.PHOENIX_GUARDS:
            return False
        n = bot.structures(U.ROBOTICSFACILITY).ready.amount
        return 200 - bot.supply_used - 2 < n * bot.calculate_supply_cost(unit)

    def robo_unit_wanted(self) -> U | None:
        """Late game: a few immortals or colossi so a maxed army can trade with a maxed army.

        Pure gateway armies capped at ~108 supply and lost every maxed trade vs CheatInsane.
        Colossi vs Terran and Zerg (splash vs bio and lings/hydras), immortals vs Protoss and as
        the fallback while the robotics bay is building.
        """
        bot = self.bot
        if bot.pvp is not None:
            if (self.disruptors() < bot.pvp.disruptors and bot.structures(U.ROBOTICSBAY).ready
                    and self.immortals() >= config.PVP_IMMORTALS_BEFORE_BAY):
                return U.DISRUPTOR
            return U.IMMORTAL if self.immortals() < bot.pvp.immortals else None
        if bot.pvz is not None:
            bay_in = self.bay_in()
            return U.COLOSSUS if bay_in is not None and bay_in <= config.PVZ_SAVE_FOR_BAY and self.colossi() < bot.pvz.colossi else None
        if bot.pvt is not None:
            if bot.army.shipwatch.short() > 0:
                return None        # Battlecruisers: nothing it makes can shoot up
            return bot.pvt.next_unit(self.colossi(), self.immortals(), self.bay_in())
        immortals_early = bot.midgame.immortals if bot.midgame_tech and bot.time > config.IMMORTALS_FROM else 0
        if not self.spare(275, config.SPARE_GAS):
            immortals_early = 0
        # While the army is being beaten an immortal is as good as two stalkers, and it doesn't take a gateway.
        late = config.LATE_TECH and bot.time >= config.LATE_TECH_TIME and (not self.under_threat() or self.units_first())
        colossi, immortals = self.colossi(), self.immortals()
        if immortals < immortals_early:
            return U.IMMORTAL
        if not late:
            return None
        if self.wants_colossus() and bot.structures(U.ROBOTICSBAY).ready and colossi < config.MAX_COLOSSI:
            return U.COLOSSUS
        if immortals < config.MAX_IMMORTALS:
            return U.IMMORTAL
        return None

    def robo_supply(self) -> int:
        """Supply that gateways leave free for the next unit of every idle robotics facility.

        Near 200 supply, stalkers took every 2 supply that came free. In 23 ladder games the robotics facilities stood
        idle 78% of the time between 8:00 and 14:00, most of it with the money for an immortal in the bank.
        """
        unit = self.robo_unit_wanted() if config.ROOM_FOR_ROBO else None
        if unit is None:
            return 0
        robos, plan = self.bot.structures(U.ROBOTICSFACILITY).ready, self.bot.pvt
        if self.bot.pvz is not None and config.PVZ_EARLY and not self._army_now():
            # We were full at 9:00 with 51 stalkers and one colossus, so the second one came at 10:28.
            missing = max(0, self.bot.pvz.colossi - self.colossi())
            return int(min(missing, config.ROOM_PER_ROBO * robos.amount) * self.bot.calculate_supply_cost(unit))
        # Against Terran also for the one that comes after the unit being built.
        n = len(can_start(robos)) if plan is None else robos.amount
        if plan is not None and config.ROOM_FOR_PLAN:
            missing = max(0, plan.colossi - self.colossi()) + max(0, plan.immortals - self.immortals())
            n = min(missing, n if self._army_now() else config.ROOM_PER_ROBO * max(n, plan.robos))
        return int(n * self.bot.calculate_supply_cost(unit))

    def _army_now(self) -> bool:
        """We just lost a fight: three stalkers in 4 seconds are better than a colossus in a minute, however much is banked."""
        return self.losing() or self.rebuilding()

    def room_for_plan(self) -> bool:
        """Against Protoss, once the late mix has begun: the last supply is for the units that are worth more, while there is gas
        for them. Not in the middle of a war or while something bigger than our army is coming: then every zealot counts."""
        bot = self.bot
        return (config.PVP_ROOM and bot.pvp is not None and bot.time >= config.PVP_LATE_FROM and not self._army_now()
                and not bot.army.at_war() and not self._no_gas_for(U.IMMORTAL))

    def bank_robos(self) -> int:
        """Against Protoss: robotics facilities beyond the plan, from a bank that two of them can't use."""
        bot = self.bot
        if bot.pvp is None or bot.pvp.air or bot.time < 600 or self._no_gas_for(U.IMMORTAL):
            return 0
        return sum(bot.minerals >= bank for bank in config.PVP_BANK_ROBOS)

    def phoenix_supply(self) -> int:
        """The same for the phoenixes against Terran and Protoss, once there is a stargate: they took the room of the colossi."""
        bot = self.bot
        on = config.ROOM_FOR_PLAN and not self._army_now() if bot.pvt is not None else self.room_for_plan()
        if not on or not self.count(U.STARGATE):
            return 0
        return round(2 * max(0, config.PHOENIX_GUARDS + bot.midgame.hunters - self.phoenixes()))

    def probe_supply(self) -> int:
        """Supply that gateways leave free for probes when many are missing: one for each nexus.

        In two of our long ladder losses raids killed 20 to 30 probes at full supply. Stalkers took every place that came
        free, and the probes stayed gone for four and six minutes.
        """
        bot = self.bot
        if not config.ROOM_FOR_PROBES or bot.minerals > config.SPARE_PYLONS_BANK or self.units_first():
            return 0
        missing = bot.economy.ideal_worker_count() - bot.economy.workers_total()
        return bot.townhalls.ready.amount if missing >= config.ROOM_FOR_PROBES_MISSING else 0

    def robo_waits(self) -> bool:
        """Nearly full, so the money is better spent on an immortal or colossus than on two more stalkers."""
        bot = self.bot
        if bot.supply_used < config.ROBO_FIRST_SUPPLY or not self.robo_supply() or self.saving_for is not None:
            return False
        if not bot.structures(U.ROBOTICSFACILITY).ready:
            return False    # the room is for one still to be built
        if bot.pvz is not None and config.PVZ_EARLY and not self._robo_free(config.PVT_SAVE_AHEAD):
            return False    # or for the one after the next
        cost = bot.calculate_cost(self.robo_unit_wanted())
        return bot.minerals < cost.minerals or bot.vespene < cost.vespene

    def wants_colossus(self) -> bool:
        if self.bot.pvz is not None:
            return self.bot.pvz.bay and self.bot.pvz.colossi > 0
        if self.bot.pvt is not None:
            return self.bot.pvt.colossi > 0
        # One splash tech at a time: storm takes the place of colossi. But a Robotics Bay that stands is paid for, and storm
        # is still minutes away then. Two ladder games against Terran had the bay and got neither colossi nor storm.
        return self.enemy_race() in (Race.Terran, Race.Zerg) and (
            not self.bot.midgame.templar or (config.USE_THE_BAY and bool(self.bot.structures(U.ROBOTICSBAY))))

    def robo_research(self) -> None:
        bot = self.bot
        if bot.pvp is not None:
            return      # against Protoss the bay is there for disruptors, there are no colossi
        if bot.pvz is not None and not (self.colossi() >= config.PVZ_COLOSSI_FIRST and self.spare(0, config.SPARE_GAS)):
            return      # two or three colossi did as well without the longer range in staged fights: only from spare gas
        for bay in can_start(bot.structures(U.ROBOTICSBAY)):
            if (self.upgrade_state(Up.EXTENDEDTHERMALLANCE) == 0 and self.may_buy(Up.EXTENDEDTHERMALLANCE)
                    and self.enough_for_lance() and (not self.units_first() or self.time_for_splash())):
                bay.research(Up.EXTENDEDTHERMALLANCE)

    # ----------------------------------------------------------- structures --
    def gas_target(self) -> int:
        bot = self.bot
        rush = bot.army.rush
        if rush.imminent and not rush.air or bot.scouting.read.response.rushed and bot.time < config.RUSH_LOW_GAS_UNTIL:
            return 2 if self.gas_is_free() else 1
        early = max((n for second, n in config.PVT_GASES if self.plan_time() >= second), default=0) if self.colossi_early() else 0
        if self.two_gates.on:
            return 2 if self.count(U.GATEWAY) >= 2 else 1        # stalkers and immortals from 2:00 on
        if self.bases < 2 or bot.time < config.THIRD_GAS_TIME and not early:
            # The second one after the core: it used to be bought 12 s before, and 200 gas then lay unused at 2:30.
            return 1 if bot.supply_used < 20 or (config.CORE_BEFORE_GAS and not self.count(U.CYBERNETICSCORE)) else 2
        if self.holding():
            return 4        # stalkers and immortals are what stops it
        if bot.time < 270:
            return early or 3  # 4 gases this early floated 400+ gas while minerals sat near zero
        if self.bases == 2 or bot.time < 330:
            return 4
        target = min(8, 2 * len(self.gas_bases()))
        # Late in the mid game 2,000-9,000 minerals sat in the bank with gas near zero: take more geysers then.
        gas_short = bot.vespene < (max(300, bot.minerals // 2) if config.BANK_GAS else 300)
        if ((bot.midgame_tech or config.BANK_GAS) and bot.time > config.MORE_GAS_FROM
                and bot.minerals > config.MORE_GAS_MINERALS and gas_short and all(g.is_ready for g in bot.gas_buildings)):
            target = max(target, self.live_gases() + 1)
        return min(config.MAX_GASES, target)

    def gas_bases(self) -> list[Unit]:
        """Bases whose geysers we take, from the mid game on also one whose nexus will stand when the assimilators do. Ordered after the
        nexus, they were done 30 to 50 seconds after it, next to 800 to 1,500 minerals that waited for gas."""
        halls = self.bot.townhalls
        soon = [] if self.bot.time < config.GAS_AHEAD_FROM else [
            n for n in halls.not_ready if (1 - n.build_progress) * config.NEXUS_SECONDS < config.GAS_AHEAD]
        return [*halls.ready, *(soon if soon and not self.under_threat() else [])]

    def gas_is_free(self) -> bool:
        """One base with more probes than its minerals need, and the core is nearly there: two full geysers cost next to nothing."""
        bot = self.bot
        return (config.RUSH_FULL_GAS and self.bases < 2 and bot.economy.workers_total() >= config.RUSH_FULL_GAS_PROBES
                and any(c.build_progress > 0.6 for c in bot.structures(U.CYBERNETICSCORE)))

    def live_gases(self) -> int:
        """Assimilators that still have gas under them. Without mid-game tech empty ones count too, as before."""
        if not self.bot.midgame_tech and not (config.BANK_GAS and self.bot.time > config.MORE_GAS_FROM):
            return self.bot.gas_buildings.amount
        return sum(1 for g in self.bot.gas_buildings if g.vespene_contents > 0)

    def plan_time(self) -> float:
        """The clock for tech and gateways: how late it would be in a quiet game with this many probes.

        They used to come at fixed times. In a test game that held an early zergling attack we had 30 probes at 5:00
        instead of 48, and still bought a forge, a stargate, weapons 1 and a 6th gateway. From 5:00 to 6:00 only 22% of
        the minerals went into the army, and the gateways stood idle.
        """
        t = self.bot.time
        if not config.PLAN_BY_PROBES:
            return t
        return min(t, max(t - config.PLAN_LAG, time_of_probes(self.bot.economy.workers_total())))

    def gateway_target(self) -> int:
        bot = self.bot
        resp = bot.scouting.read.response
        t = self.plan_time()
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
        base += resp.extra_gateways
        if bot.pvz is not None:
            base = max(min(base, config.PVZ_GATEWAYS), base - config.PVZ_GATEWAYS_PER_STARGATE * self.count(U.STARGATE))
        if config.BANK_GATEWAYS and t > 600 and bot.minerals > config.BANK_GATEWAYS_FROM:
            extra = 1 + int((bot.minerals - config.BANK_GATEWAYS_FROM) // config.BANK_PER_GATEWAY)
            base = max(base, min(config.BANK_GATEWAYS_MAX, base + extra))
        # Every gateway is busy and money still piles up: we can use another one. In rush games 300-470 minerals
        # sat unused from 3:36 to 4:30 while the army died in ones and twos.
        have = self.count(U.GATEWAY)
        building = have - bot.structures({U.GATEWAY, U.WARPGATE}).ready.amount
        spare = 0 if bot.army.waiting_production else bot.minerals - 150 * building
        if (bot.time < 330 and self.under_threat() or t < bot.time) and spare >= 250:
            base = max(base, min(have + 1, 8))
        if config.GATES_BY_INCOME and bot.time < config.GATES_BY_INCOME_UNTIL and spare < config.GATES_SPARE:
            base = min(base, self.gates_we_feed())
        return base

    def gates_we_feed(self) -> int:
        """So many gateways does our income keep busy. Between two rounds of units they are all busy and the money for the
        next round is there: that used to buy a gateway, and the round after it came up short."""
        bot = self.bot
        threat = self.under_threat() and self.bases >= 2
        left = config.GATES_SHARE * bot.state.score.collection_rate_minerals
        left -= config.ROBO_EATS * bot.structures(U.ROBOTICSFACILITY).ready.amount
        if not threat and bot.economy.workers_total() < bot.economy.ideal_worker_count() - config.PROBES_NEARLY_DONE:
            left -= config.NEXUS_EATS * bot.townhalls.ready.amount
        return max(config.GATES_ANYWAY_THREAT if threat else config.GATES_ANYWAY, int(left / config.GATE_EATS))

    def want_nexus(self) -> bool:
        bot = self.bot
        if self.rebuilding() and not (config.REBUILD_ALL_BANK and bot.minerals >= config.REBUILD_BASES_FROM):
            return False
        resp = bot.scouting.read.response
        n = self.bases
        army = bot.army.army_supply()
        # Being beaten at home: units first. In restaged ladder losses we kept re-buying a nexus while it burned.
        if self.bases >= 2 and (bot.army.giving_ground or self.losing_early()):
            return False
        # The same with one base left: with the natural gone, we used to save 400 for the next one mid-attack.
        weaker = bot.army.rush.weaker and not self.two_gates.over()
        if weaker or n == 1 and bot.natural is not None and bot.army.rush.covered(bot.natural):
            return False
        # Not from the money for the next round of units. At 500 banked we ordered a nexus, had 100 left, took it back for
        # the units, had 500 again and ordered the next one, twice a second.
        if self.losing() and bot.minerals < config.NEXUS_WHILE_LOSING:
            return False
        if bot.already_pending(U.NEXUS) or bot.worker_en_route_to_build(U.NEXUS):
            return False
        if n == 1:
            if self.two_gates.on:
                return self.two_gates.over()
            cannons = bot.army.rush.cannons
            if (resp.hold_natural or cannons.rushed and not cannons.natural_is_free()) and not bot.army.rush.beaten:
                return bot.time > 210 and army >= 8
            # Gateway -> nexus (~1:15) -> Cybernetics Core (~1:35). Nothing else can be bought while the first
            # gateway builds: core first left 450 minerals unused at 1:24 and the nexus 20 s later.
            # A few seconds' wait for the scout: against an early pool the 400 goes into gateways and zealots.
            if self.enemy_race() in (Race.Zerg, None) and not bot.scouting.seen_main and bot.time < 90:
                return False
            return bot.supply_used >= 17 and self.count(U.GATEWAY) >= 1
        if n == 2:
            if self.holding() and bot.minerals < config.PVP_HOLD_BANK:
                return False
            earliest = 200 if resp.expand_earlier else 225
            return (self.plan_time() > earliest and army >= self.army_before_third() and not self.small_army()
                    and not resp.hold_expansion and not self.push_expected())
        if n == 3:
            return (bot.time > 420 and bot.economy.workers_total() >= 50 and not self.small_army()
                    and not self.fight_before_fourth())
        # 5th base and beyond: when we are near the worker cap or bases are running dry.
        if config.REPLACE_DRY_BASES and bot.economy.running_dry():
            return True
        return bot.economy.workers_total() >= 66 and bot.economy.mineral_slots_free() < 6

    def base_before_robo(self) -> bool:
        """After the opening, when we have more probes than patches that last: the next nexus comes before the next colossus or immortal."""
        bot = self.bot
        return (config.DRY_BASE_FIRST and bot.time > config.DRY_BASE_FROM and bot.economy.running_dry() and not self.units_first()
                and bot.time - self._no_base_spot_at > config.DRY_BASE_NO_SPOT and self.want_nexus())

    def _nexus_before_core(self) -> bool:
        """The spot of our second nexus was blocked until now (bot/unblock.py): it still comes before the Cybernetics Core. With the core
        first the 400 minerals took another 30 seconds. Not when cannons are coming: then the first units matter more (bot/cannon_watch.py)."""
        bot = self.bot
        cannons = bot.army.rush.cannons
        cleared = bot.unblock.just_cleared and not cannons.rushed or cannons.only_a_pylon
        return cleared and self.bases < 2 and self.want_nexus()

    def push_expected(self, lead: float = config.PVT_PUSH_LEAD, until: float = config.PVT_PUSH_UNTIL) -> bool:
        """Against a Terran who stays on two bases: his push can be here at 5:20. A third nexus, Twilight Council, forge and the longer range of
        the colossi, 1,100 minerals and gas between 4:20 and 5:40, were what we had too little then. So units, an immortal and the first
        colossus come first, until our army is worth this many times what we think he has. That guess is a tenth to a third too high.

        A third base of his ends it, also with a big army behind it: waiting on, we lost to his push at 6:20 instead."""
        bot, plan = self.bot, self.bot.pvt
        if plan is None or not plan.first or not config.PVT_FIRST_PUSH or bot.scouting.base_count() >= 3 or bot.time >= until:
            return False
        return (self.colossi() < 1 or bot.army.in_combat or bot.scouting.incoming_army() is not None
                or bot.army.value(bot.army.units()) < lead * bot.scouting.army_estimate())

    def army_before_third(self) -> int:
        """Army supply that has to stand before 400 minerals go into the third nexus."""
        from bot.build_read import Signal

        bot = self.bot
        attack = bot.time < config.THIRD_AT_LATEST and bot.scouting.read.has(Signal.TIMING_ATTACK)
        return config.THIRD_ARMY_SUPPLY if config.THIRD_AFTER_ARMY and attack else 8

    def fight_before_fourth(self) -> bool:
        """Their army is about as strong as ours: units now, the fourth nexus after the fight."""
        bot = self.bot
        if bot.minerals >= config.FOURTH_NEAR_FULL and bot.army.gas_units_only():
            return False     # in practice games 600 to 1,100 minerals lay unused from 8:00 on, and the nexus came 30 to 40 s later
        return (config.FOURTH_AFTER_FIGHT and bot.time < config.FOURTH_AT_LATEST and bot.minerals < config.FOURTH_BANK
                and bot.army.value(bot.army.units()) < config.FOURTH_LEAD * bot.scouting.army_estimate())

    def small_army(self) -> bool:
        """Our army is much smaller than usual for this time: it comes before more bases and before LUXURIES.

        In a test game that an early zergling attack had set back, the third nexus came at 6:09 with 18 army supply, forge
        and stargate at 6:30, the fourth nexus at 7:31 with 26. Their army was worth twice as much as ours at 6:30.
        """
        bot = self.bot
        if bot.army.shipwatch.short() >= 3:
            return True         # Battlecruisers are coming, and too few of us can shoot up
        times, supply = zip(*config.SMALL_ARMY)
        return (config.SMALL_ARMY_FIRST and bot.time >= times[0] and bot.minerals < config.REBUILD_BASES_FROM
                and bot.army.army_supply() < np.interp(bot.time, times, supply))

    async def build_structures(self) -> bool:
        bot = self.bot
        self._saved_for, self.saving_for = self.saving_for, None
        self.gas_for_blink = False
        resp = bot.scouting.read.response
        t = bot.time

        if await self._asking("gate", bot.gate.build):
            return True
        if self._core_due() and bot.supply_left >= (4 if bot.army.rush.imminent else 1):
            pass  # the core before the next pylon: every unit waits for it
        elif await self._asking("pylons", self.pylons):
            return True
        if not bot.structures(U.PYLON).ready:
            return False

        # Order matters: earlier entries get the money first.
        if self.count(U.GATEWAY) < 1 and bot.supply_used >= 15:
            return await self.build_near_pylon(U.GATEWAY)
        # An early pool or a proxy: more gateways at once, without waiting for the core.
        early_gates = 1 if not (resp.rushed or bot.army.rush.proxied) else 3 if bot.minerals >= 350 else 2
        if self.two_gates.on and bot.can_afford(U.GATEWAY) and self.two_gates.second_gateway():
            return await self.build_near_pylon(U.GATEWAY)
        core_money = 0 if resp.rushed or self.count(U.CYBERNETICSCORE) else 150  # against barracks we need stalkers
        if self.count(U.GATEWAY) < early_gates and bot.minerals >= 150 + core_money:
            return await self.build_near_pylon(U.GATEWAY)
        # Cybernetics Core the moment the first gateway finishes: stalkers, sentries (hallucination scouting)
        # and warpgate all wait on it. Only against an early pool one zealot goes first.
        zealot_first = resp.rushed and not bot.units(U.ZEALOT) and not bot.already_pending(U.ZEALOT)
        gates_up = bot.structures({U.GATEWAY, U.WARPGATE} if config.REPLACE_TECH else U.GATEWAY).ready
        if gates_up and self.count(U.CYBERNETICSCORE) < 1 and not zealot_first and not self._nexus_before_core():
            if bot.can_afford(U.CYBERNETICSCORE):
                return (await self.build_near_pylon(U.CYBERNETICSCORE)
                        or t > config.ANYWHERE_FROM and await self.build_anywhere(U.CYBERNETICSCORE))
            self.saving_for = U.CYBERNETICSCORE
            return True
        if self.holding():
            self._drop_third()
        if self.units_first() or bot.army.rush.imminent:
            for w in bot.workers.filter(lambda w: w.orders and w.orders[0].ability.id == AbilityId.PROTOSSBUILD_NEXUS):
                w.stop()  # the nexus was paid for when the probe set out: this gives the 400 back
                self._forget_base_try(w.order_target)
        second_base = self.two_gates.over() and self.want_nexus()
        base_first = second_base or self.base_before_robo()
        if not second_base and self._eyes_before_units():
            if not bot.can_afford(U.ROBOTICSFACILITY):
                self.saving_for = U.ROBOTICSFACILITY
                return False
            if await self.build_near_pylon(U.ROBOTICSFACILITY):
                return True
        # Waiting on our ramp, the first immortal comes before two more stalkers: the robotics facility stood idle from 3:05 to 3:33.
        unit = self.immortal_due() if self.two_gates.above and not self.immortals() else None
        unit = unit or (bot.army.rush.units_first() if not second_base else None)
        if unit is not None:
            self.saving_for = unit
            return False
        eyes = self.eyes_first()
        if eyes is not None:
            if not bot.can_afford(eyes):
                self.saving_for = eyes
                return False
            if eyes is U.ROBOTICSFACILITY and await self.build_near_pylon(eyes):
                return True
        # A robotics facility against Protoss never waits: 45 stalkers and one immortal lost to 8 immortals every time.
        # Not even while units come first: the warpgates took all the money, and it stood idle for 38 s at 6:16.
        unit = self.immortal_due() if not base_first else None
        if unit is not None:
            self.saving_for = unit
            return False
        if self.two_gates.on and not second_base:
            return await self.two_gates.build()
        if self.holding() and not self.units_first():
            return await self._build_to_hold()
        tech = bot.army.shipwatch.next_building(self.count(U.STARGATE), self.count(U.FLEETBEACON))
        # The Fleet Beacon needs a finished stargate, and its money is there when that one finishes.
        stargate = max((s.build_progress for s in bot.structures(U.STARGATE)), default=0.0) if tech is U.FLEETBEACON else 1.0
        if tech is not None and stargate >= config.SHIP_BEACON_SAVES:
            if stargate < 1 or not bot.can_afford(tech):
                self.saving_for = tech
                return False
            if await self.build_near_pylon(tech):
                log.info("[%s] %s for Tempests, he has %d battlecruisers", bot.time_formatted, tech.name, bot.army.shipwatch.known())
                return True
        due = self.robo_due() if not base_first else None       # the same against Terran
        if due in (U.ROBOTICSBAY, U.ROBOTICSFACILITY) and bot.can_afford(due):
            if await self.build_near_pylon(due):
                return True
        elif due is not None:
            self.saving_for = due
            return False
        if self.units_first():
            # Only what makes units sooner. A geyser when stalkers wait for gas: we stayed on two of them until 8:30.
            gas, minerals = config.GAS_FOR_UNITS
            if (config.ONLY_GAS_WAITS and (bot.vespene < gas or self.gates_fed()) and bot.minerals >= minerals
                    and await self.assimilators()):
                return True
            # And another gateway, when all of them are busy and there is money for both.
            building = self.count(U.GATEWAY) - bot.structures({U.GATEWAY, U.WARPGATE}).ready.amount
            if (not bot.army.waiting_production and bot.minerals >= 250 + 150 * building
                    and self.count(U.GATEWAY) < self.gateway_target()):
                return await self.build_near_pylon(U.GATEWAY)
            return False
        # Save for Blink: production used to eat the money and it finished as late as 10:00.
        if (self.blink_wanted() and not self.losing_early() and not self.blink_waits() and bot.structures(U.TWILIGHTCOUNCIL).ready
                and not bot.can_afford(Up.BLINKTECH)):
            self.saving_for = Up.BLINKTECH
            self.gas_for_blink = config.ONLY_GAS_WAITS and bot.minerals >= config.BLINK_SPARE_MINERALS
            if not self.gas_for_blink:
                return False
        if self.robo_waits() and not base_first:
            self.saving_for = self.robo_unit_wanted()
            return False
        if self.want_nexus():
            spot, free = await self._asking("next_base", self.next_base_spot, otherwise=(None, False))
            if spot is not None and not (free and bot.can_afford(U.NEXUS)):
                self.saving_for = U.NEXUS
                if free or bot.unblock.soon:
                    self._walk_ahead(spot)
                return True
            if spot is not None and self.expand(spot):
                return True
            # Nowhere to put one right now: nothing else may wait for it, and no money is held back.
            self._no_base_spot_at = bot.time
        if await self._asking("wall", self.wall_pylon):
            return True
        if await self._asking("assimilators", self.assimilators):
            return True
        core_ready = bool(bot.structures(U.CYBERNETICSCORE).ready)
        if not core_ready:
            # Second gateway while the core builds, so two stalkers start together.
            if (self.bases >= 2 and self.count(U.CYBERNETICSCORE) >= 1 and self.count(U.GATEWAY) < 2
                    and bot.can_afford(U.GATEWAY)):
                return await self.build_near_pylon(U.GATEWAY)
            return False
        t = self.plan_time()   # from here on by the size of our economy, not by the clock
        # A forge this early is only for cannons.
        danger = config.STATIC_DEFENSE and (resp.hold_expansion or resp.extra_cannons_natural > 0)
        cannons_see = resp.need_detection and (config.STATIC_DEFENSE or not config.EARLY_DETECTION)
        gates = self.gateway_target()
        # (structure, how many we want now), highest priority first. The first unmet entry gets the
        # money: if we can't afford it yet we save for it instead of spending on something lower.
        wants: list[tuple[U, int]] = [(U.GATEWAY, gates if self.under_threat() else min(gates, 3))]
        plan = bot.pvp or bot.pvt or bot.pvz
        robos = plan.robos + self.bank_robos() if plan is not None else 0
        if robos and not self.losing_early():
            wants.insert(1 if self.under_threat() else 0, (U.ROBOTICSFACILITY, 1))
        # Later upgrades need one too, so a dead one is replaced.
        twilight = self.blink_wanted() or (
            config.REPLACE_TECH and self.upgrade_state(Up.BLINKTECH) > 0 and not self.under_threat())
        if t > config.TWILIGHT_TIME and twilight and not self.losing_early() and not self.blink_waits(research=False):
            wants.append((U.TWILIGHTCOUNCIL, 1))
        if t > 270 and not self.colossi_come_first() or (danger and t > 150) or cannons_see:
            wants.append((U.FORGE, 1))
        if bot.pvz is not None:
            wants += [(U.STARGATE, bot.pvz.stargates), (U.FLEETBEACON, int(bot.pvz.beacon))]
        elif config.PHOENIX_GUARDS and t > self.stargate_time():
            wants.append((U.STARGATE, 1))
        if t > (330 if bot.pvz is None else config.PVZ_ROBO_TIME) or resp.need_detection:
            wants.append((U.ROBOTICSFACILITY, max(1, robos)))
        if self.wants_disruptor_bay():
            wants.append((U.ROBOTICSBAY, 1))
        if (bot.midgame.templar and t > config.TEMPLAR_TIME and self.bases >= 3 and not self.under_threat()
                and not self._colossi_first()
                and self.upgrade_state(Up.BLINKTECH) > 0  # Blink first: stalkers are the core
                and self.spare(0, config.SPARE_GAS, saved_for=U.TEMPLARARCHIVE)):
            wants.append((U.TEMPLARARCHIVE, 1))
        # Only from gas that piles up: stalkers and immortals come first.
        if (bot.pvp is not None and bot.pvp.archons and self.bases >= 3 and not self.under_threat()
                and self.upgrade_state(Up.BLINKTECH) > 0 and self.spare(0, config.SPARE_GAS)):
            wants.append((U.TEMPLARARCHIVE, 1))
        if (bot.pvt is not None and t > config.PVT_SECOND_FORGE_TIME and self.bases >= 2 and bot.structures(U.FORGE).ready
                and not self.under_threat()):
            wants.append((U.FORGE, 2))
        wants.append((U.GATEWAY, gates))
        if config.LATE_TECH and t > config.LATE_TECH_TIME and self.bases >= 3:
            if self.wants_colossus():
                wants.append((U.ROBOTICSBAY, 1))
            if t > config.LATE_TECH_TIME + 120 and bot.pvz is None:
                wants.append((U.ROBOTICSFACILITY, 2))
        # Second forge so weapons and armor research side by side (herO: armor from a 2nd forge at 6:50-8:10).
        second_forge = config.SECOND_FORGE_TIME if bot.pvz is None else config.PVZ_SECOND_FORGE_TIME
        if self.bases >= 2 and t > second_forge and bot.structures(U.FORGE).ready:
            wants.append((U.FORGE, 2))
            # And a third for shields, from money that has nowhere else to go once we are full.
            if (bot.minerals > config.THIRD_FORGE_BANK and t > config.LATE_TECH_TIME
                    and self.upgrade_state(Up.PROTOSSSHIELDSLEVEL2) == 0):
                wants.append((U.FORGE, 3))
        small, pushed = self.small_army(), self.push_expected()
        flyer_first = bot.pvz is not None and self._save_for_flyer()
        for type_id, n in wants:
            if self.count(type_id) >= n or small and type_id in LUXURIES or pushed and type_id in (U.TWILIGHTCOUNCIL, U.FORGE):
                continue
            if self.gas_for_blink and bot.calculate_cost(type_id).vespene:
                continue
            if (flyer_first and type_id == U.GATEWAY and self.count(U.GATEWAY) >= config.PVZ_GATEWAYS
                    and bot.minerals < 600):
                continue
            # Idle gateways get the money before more gateways (past 2) or a 2nd forge. The first forge,
            # twilight and robo still go through unless an all-in is coming: delaying them all cost
            # blink, charge and upgrades until 10:00 in a CheatInsane game.
            first_tech = (type_id in (U.FORGE, U.TWILIGHTCOUNCIL, U.ROBOTICSFACILITY, U.ROBOTICSBAY, U.STARGATE,
                                      U.TEMPLARARCHIVE)
                          and self.count(type_id) < (2 if type_id == U.FORGE else max(1, robos) if type_id == U.ROBOTICSFACILITY
                                                     else 1))
            first_tech = first_tech or bot.pvz is not None and type_id in (U.STARGATE, U.FLEETBEACON)
            early_gate = type_id == U.GATEWAY and self.count(U.GATEWAY) < (
                config.PVT_PUSH_GATES if pushed and t >= config.PVT_PUSH_GATES_FROM else 2)
            if bot.army.production_starved() and not early_gate and not (
                    first_tech and (type_id == U.TWILIGHTCOUNCIL or not self.under_threat())):
                continue
            if not bot.can_afford(type_id):
                # Army production and static defense leave this much money alone. Gateways save too:
                # without that the 2nd and 3rd gate waited until 3:30+ in CheatInsane games.
                self.saving_for = type_id
                return False
            if await self._asking("place", self.build_near_pylon, type_id):
                return True
            if (type_id == U.ROBOTICSFACILITY and not self.count(type_id) and bot.army.rush.nest.guns()
                    and await self._asking("place", self.build_anywhere, type_id)):
                return True
            if t < config.SKIP_FULL_FROM:
                return False
            # No room for this one (or its pylon is on the way): the rest does not have to wait for it.
        if flyer_first:
            self.saving_for = self.next_flyer()
        return False

    async def _build_to_hold(self) -> bool:
        """An attack from two bases is coming (holding): gateways, a robotics facility, gas for both, and nothing else."""
        bot = self.bot
        gates = self.count(U.GATEWAY)
        building = gates - bot.structures({U.GATEWAY, U.WARPGATE}).ready.amount
        enough = config.TWO_GATES_BESIDE_BASE if self.two_gates.above and bot.townhalls.ready.amount < 2 else config.PVP_HOLD_GATES
        wanted = (U.GATEWAY if gates < enough else U.ROBOTICSFACILITY if not self.count(U.ROBOTICSFACILITY) else None)
        if wanted is not None:
            if bot.can_afford(wanted):
                return await self.build_near_pylon(wanted)
            self.saving_for = wanted
            return False
        if self.want_nexus():        # only with a full bank
            spot, free = await self._asking("next_base", self.next_base_spot, otherwise=(None, False))
            if spot is not None and free and bot.can_afford(U.NEXUS) and self.expand(spot):
                return True
        if await self._asking("assimilators", self.assimilators):
            return True
        if not bot.army.waiting_production and bot.minerals >= 250 + 150 * building and gates < self.gateway_target():
            return await self.build_near_pylon(U.GATEWAY)
        return False

    def _drop_third(self) -> None:
        """Our third nexus was begun seconds before we saw the attack coming: take the money back.

        In a practice game it was paid for 12 s before, and 1,900 of ours met 3,150 in the open between the two bases. Not when only the
        size of their army speaks for an attack, and not in the first seconds: in two quiet games our scouts then saw their third base, the
        alarm was over after 4 and 25 s, and our nexus was gone.

        Asked before units_first(): the weaker we are, the more it matters. It used to be a part of the plan below, which stops while
        units come first. So with 825 of ours against 2,342 the nexus stayed, and the game was lost at 7:02."""
        from bot.build_read import Signal

        bot = self.bot
        if bot.minerals >= config.PVP_HOLD_BANK:
            return
        for w in bot.workers.filter(lambda w: w.orders and w.orders[0].ability.id == AbilityId.PROTOSSBUILD_NEXUS):
            w.stop()
            self._forget_base_try(w.order_target)
        if (bot.time - self._held_since < config.PVP_HOLD_LOOK or not bot.scouting.read.has(Signal.TIMING_ATTACK)
                or bot.townhalls.ready.amount < 2):         # what is being built is our second one
            return
        for n in bot.townhalls.not_ready:
            if n.build_progress < config.PVP_HOLD_DROP:
                log.info("[%s] an attack from two bases is coming: third nexus cancelled", bot.time_formatted)
                n(AbilityId.CANCEL_BUILDINPROGRESS)

    def _save_for_flyer(self) -> bool:
        """A stargate stands idle: keep the money for its next unit, or the gateways spend it 125 at a time."""
        bot = self.bot
        return (bool(can_start(bot.structures(U.STARGATE))) and not self.under_threat() and not self.units_first()
                and bot.army.ground_supply() >= config.PVZ_GROUND_FIRST)

    def first_eyes_pending(self) -> bool:
        """Invisible units are coming or here, and we have no observer yet.

        A Terran's cloaked Banshee can be here at 4:30, whatever else he does. In a test match two Reapers read as a rush, our
        robotics facility waited until we saw the Banshee at 4:47, and the whole army died to units it could not see."""
        bot = self.bot
        wanted = (bot.scouting.read.response.need_detection
                  or bot.pvt is not None and config.PVT_EYES_FROM <= bot.time < config.PVT_EYES_UNTIL)
        return config.EARLY_DETECTION and wanted and not bot.units({U.OBSERVER, U.OBSERVERSIEGEMODE})

    def eyes_first(self) -> U | None:
        """What to buy next, before everything but an answer to a rush, so that we can see invisible units.

        The robotics facility used to come after forge and stargate, and the observer waited for gas behind stalkers:
        yenniku's banshee killed 29 probes in 48 s before ours was there.
        """
        bot = self.bot
        if not self.first_eyes_pending() or bot.already_pending(U.OBSERVER) or not bot.structures(U.CYBERNETICSCORE).ready:
            return None
        if self.count(U.ROBOTICSFACILITY) < 1:
            return U.ROBOTICSFACILITY
        return U.OBSERVER if can_start(bot.structures(U.ROBOTICSFACILITY)) else None

    def _eyes_before_units(self) -> bool:
        """Against a Terran who only raids us the robotics facility comes right after the second stalker, before an idle gateway.

        That match played on from 2:55 against raiders that react to us, to 5:45: 850 lost instead of 1,830, and an army worth 1,140
        instead of 550. A real rush sends no invisible units, there every unit counts."""
        from bot.build_read import Signal

        bot = self.bot
        if (self.eyes_first() is not U.ROBOTICSFACILITY or bot.pvt is None or bot.army.army_supply() < config.PVT_EYES_ARMY
                or self._no_gas_for(U.ROBOTICSFACILITY)):
            return False
        read = bot.scouting.read
        rush = any(read.has(s) for s in (Signal.PROXY, Signal.WORKER_RUSH, Signal.EARLY_POOL, Signal.TIMING_ATTACK))
        return not rush and (not read.has(Signal.ONE_BASE) or read.has(Signal.AIR))

    def _core_due(self) -> bool:
        """The first gateway is (almost) done and the core is next."""
        gates = self.bot.structures(U.GATEWAY)
        return (self.count(U.CYBERNETICSCORE) < 1 and bool(gates) and max(g.build_progress for g in gates) > 0.75)

    async def pylons(self) -> bool:
        bot = self.bot
        pending = bot.already_pending(U.PYLON)
        if await self.pylon_for_the_dark() or await self.pylon_for_new_base():
            return True
        if not config.SUPPLY_TO_THE_POINT:
            if bot.supply_cap >= 200:
                return False
        else:
            # A nexus that is nearly done brings 15 too. With money to burn a few spare pylons are welcome: some die.
            nexuses = bot.townhalls.not_ready.filter(lambda n: n.build_progress > config.NEXUS_SUPPLY_SOON).amount
            enough = 200 if bot.minerals < config.SPARE_PYLONS_BANK else config.SUPPLY_WITH_SPARES
            if self.supply_made() - self.supply_at_risk() + 8 * pending + 15 * nexuses >= enough:
                return False
        if bot.supply_used < 14:
            return False
        if not bot.structures(U.PYLON) and not pending:
            return await self.build_pylon()
        # Supply that production can eat during one pylon build (~18s).
        gates = bot.structures({U.GATEWAY, U.WARPGATE}).ready.amount
        if bot.army.rush.imminent:
            # A gateway that is done when the pylon is, too: against Firo's barracks we sat at 23/23 from 1:45 to 2:16,
            # and the first zealot was out at 2:45.
            gates = bot.structures({U.GATEWAY, U.WARPGATE}).filter(lambda g: g.build_progress > 0.5).amount
        robos = bot.structures(U.ROBOTICSFACILITY).ready.amount
        stargates = bot.structures(U.STARGATE).ready.amount if bot.pvz is not None else 0
        burn = bot.townhalls.ready.amount * 1 + gates * 2 + robos * self.robo_burn() + stargates * 4 + 2
        if bot.army.shipwatch.known():
            burn += config.SHIP_PYLON_SPARE + self.tempest_supply()
        # Supply at a base the army is not holding is about to die. Replace it now: waiting for it cost us 40 s
        # without a single new unit, in the middle of the fight we were regrouping for.
        at_risk = self.supply_at_risk()
        limit = 1 + bot.supply_cap // 60 + min(3, at_risk // 8)
        if (config.PYLON_FROM_BANK and bot.minerals >= config.PYLON_BANK and bot.time > config.PYLON_BANK_TIME
                and self.saving_for is not U.NEXUS):
            burn, limit = burn + 8, limit + 1
        # Pylons or a nexus died: everything that is missing at once. Three at a time took 75 s, with 955 minerals in the bank.
        limit += min(config.PYLONS_AT_ONCE, max(0, -int(bot.supply_left)) // 8)
        if bot.supply_left - at_risk + pending * 8 < burn and pending < limit:
            return await self.build_pylon()
        return False

    def robo_burn(self) -> int:
        """Supply a robotics facility takes while a pylon is built. Against Terran and Zerg it is what the next unit really costs, 4
        or 6: with 2 we had less than two supply left for 15 to 19 s between 3:20 and 5:10."""
        early = config.PVT_FIRST_PUSH and self.bot.pvt is not None or config.PVZ_EARLY and self.bot.pvz is not None
        unit = self.robo_unit_wanted() if early else None
        return 2 if unit is None else int(self.bot.calculate_supply_cost(unit))

    async def pylon_for_the_dark(self) -> bool:
        """A pylon died and buildings lost power: they do nothing until a new one stands beside them."""
        bot = self.bot
        if not config.POWER_PYLONS or bot.time - self._power_pylon_at < 15 or not bot.can_afford(U.PYLON):
            return False
        dark = bot.structures(self.PLANNED_TYPES + (U.WARPGATE,)).ready.filter(lambda s: not s.is_powered)
        for building in dark:
            near = [p for b in (bot.layout.blocks if bot.layout else []) for p in b.pylons
                    if building.distance_to(Point2(p)) < 6 and not self._spot_taken(p)]
            for spot in sorted(near, key=lambda p: building.distance_to(Point2(p))):
                if await self._order_at(U.PYLON, spot):
                    self._power_pylon_at = bot.time
                    return True
            if await self.place(U.PYLON, building.position, max_distance=5):
                self._power_pylon_at = bot.time
                return True
        return False

    async def pylon_for_new_base(self) -> bool:
        """Every new base gets a pylon by the time its nexus is done, so new units warp in there instead of walking.

        On the ladder the third base had its first pylon 67 s after the nexus, and the fourth never got one in 15 of 20
        games. It is one of the pylons we need for supply anyway.
        """
        bot = self.bot
        if not config.PYLON_PER_BASE or not bot.can_afford(U.PYLON) or self.units_first() or bot.army.rush.imminent:
            return False
        pylons = bot.structures(U.PYLON)
        for nexus in bot.townhalls:
            if nexus.distance_to(bot.start_location) < 5 or nexus.tag in bot.economy.unsafe_bases or self.hot(nexus.position):
                continue
            if nexus.build_progress < config.PYLON_AT_PROGRESS or pylons.closer_than(12, nexus):
                continue
            if bot.army.rush.contested(nexus.position, config.RUSH_NO_PYLON):
                continue
            if bot.time - self._base_pylon_at.get(nexus.tag, -99.0) < 20:
                continue  # the probe is walking there, or there is no room
            self._base_pylon_at[nexus.tag] = bot.time
            if await self._pylon_at_base(nexus):
                return True
        return False

    def supply_made(self) -> int:
        """What all our pylons and nexuses are good for. The game's own number stops at 200: with 1,500 minerals banked we
        built pylons without end, 123 of them (882 supply) in one test game and 52 in a ladder game."""
        bot = self.bot
        return 8 * bot.structures(U.PYLON).ready.amount + 15 * bot.townhalls.ready.amount

    def supply_at_risk(self) -> int:
        """Supply from the nexuses and pylons at bases the army has given up for now."""
        bot = self.bot
        lost = bot.townhalls.ready.tags_in(bot.economy.unsafe_bases)
        pylons = bot.structures(U.PYLON).ready
        return sum(15 + 8 * pylons.closer_than(12, nexus).amount for nexus in lost)

    # ------------------------------------------------------------ placement --
    PLANNED_TYPES = (U.GATEWAY, U.CYBERNETICSCORE, U.FORGE, U.TWILIGHTCOUNCIL, U.ROBOTICSFACILITY, U.ROBOTICSBAY,
                     U.STARGATE, U.TEMPLARARCHIVE, U.FLEETBEACON)
    SMALL_TYPES = (U.PYLON, U.PHOTONCANNON, U.SHIELDBATTERY)  # 2x2, the rest is 3x3

    def _spot_taken(self, spot: tuple[float, float]) -> bool:
        """Something stands on this layout spot, or a probe is on its way to build there."""
        return self.bot.time - self._spot_ordered.get(spot, (-99, 0))[0] < 15 or self._stands_on(spot)

    def _stands_on(self, spot: tuple[float, float]) -> bool:
        return (round(2 * spot[0]), round(2 * spot[1])) in self._standing_on()

    @per_step
    def _standing_on(self) -> set[tuple[int, int]]:
        """Where a building of ours stands less than 1 away, in half cells (every building's middle is on a half cell)."""
        middles = [(round(2 * s.position.x), round(2 * s.position.y)) for s in self.bot.structures]
        return {(x + dx, y + dy) for x, y in middles for dx in (-1, 0, 1) for dy in (-1, 0, 1)}

    def _powered(self, spot: tuple[float, float]) -> bool:
        return self.bot.state.psionic_matrix.covers(Point2(spot))

    def is_reserved(self, pos: Point2) -> bool:
        """Ground in the main no unit should be warped in on: a spot kept for a building, or a corner units can't leave."""
        layout = self.bot.layout
        return layout is not None and (int(pos.x), int(pos.y)) in layout.reserved

    def _built_cells(self) -> set[tuple[int, int]]:
        """Cells under our buildings, and under the ones probes are on their way to build."""
        bot = self.bot
        cells = {c for (x, y), (t, size) in self._spot_ordered.items() if bot.time - t < 15 for c in _footprint((x, y), size)}
        for s in bot.structures:
            size = 5 if s.type_id == U.NEXUS else 2 if s.type_id in self.SMALL_TYPES else 3
            cells.update(_footprint((s.position.x, s.position.y), size))
        return cells

    def shut_in(self, spot: tuple[float, float], size: int, new: set[tuple[int, int]] | frozenset = frozenset()) -> bool:
        """Can no probe get to this building place, because buildings and cliffs close it off? new: cells about to be built on.

        The game says yes to such a place. The probe walks there, the order vanishes, and we send the next one. A pylon place
        between two gateways and two pylons was ordered 11 times from 6:54 to 12:14, another one 12 times.
        """
        if not config.SKIP_SHUT_IN:
            return False
        walk = self.bot.game_info.pathing_grid.data_numpy
        built = self._built_cells() | new
        inside = set(_footprint(spot, size))
        seen, todo = set(inside), list(inside)
        while todo:
            x, y = todo.pop()
            for c in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if c not in seen and c not in built and 0 <= c[1] < walk.shape[0] and 0 <= c[0] < walk.shape[1] and walk[c[1], c[0]]:
                    seen.add(c)
                    todo.append(c)
            if len(seen) - len(inside) > config.SHUT_IN_CELLS:
                return False
        return True

    # ---------------------------------------------------- buildings under fire --
    def cancel_dying(self) -> None:
        """Take the money back (75%) from a building that will be shot down before it is finished."""
        bot = self.bot
        now = bot.time
        for s in bot.structures.not_ready:
            _, history = self._unfinished.setdefault(s.tag, (s.position, []))
            history.append((now, s.health + s.shield))
            while now - history[0][0] > config.CANCEL_WINDOW:
                history.pop(0)
            seconds, life = now - history[0][0], history[-1][1]
            if not config.CANCEL_DYING or seconds < 0.5 * config.CANCEL_WINDOW:
                continue
            rate = (history[0][1] - life) / seconds
            to_go = (1.0 - s.build_progress) * (s._type_data.cost.time or 0.0) / 22.4
            if rate > 0 and life / rate < min(config.CANCEL_SECONDS_LEFT, to_go):
                s(AbilityId.CANCEL_BUILDINPROGRESS)
                self.cancelled += 1
                log.info("[%s] cancelled %s at %s, about to die (%.0f left, losing %.0f a second)", bot.time_formatted,
                         s.type_id.name, s.position.rounded, life, rate)
        for tag, (where, _) in list(self._unfinished.items()):
            building = bot.structures.find_by_tag(tag)
            if building is None:
                self._shot_down.append((now, where))
            if building is None or building.is_ready:
                del self._unfinished[tag]
        self._shot_down = [(t, p) for t, p in self._shot_down if now - t < config.HOT_SPOT_SECONDS]

    def hot(self, where: Point2) -> bool:
        """Something new would be shot down here: enemies stand around, or it just happened to the last one."""
        if not config.AVOID_HOT_SPOTS:
            return False
        if any(p.distance_to(where) < config.HOT_SPOT_RADIUS for _, p in self._shot_down):
            return True
        bot = self.bot
        near = bot.army.enemy_fighters().closer_than(config.HOT_SPOT_RADIUS, where).filter(lambda e: e.type_id not in WORKERS)
        theirs = bot.army.value(near)
        if theirs < config.HOT_SPOT_MIN_VALUE:
            return False  # a scout or a stray zergling is no reason to change the build order
        return theirs > bot.army.value(bot.army.units().closer_than(config.HOT_SPOT_RADIUS + 3, where))

    async def _order_at(self, type_id: U, spot: tuple[float, float]) -> bool:
        bot = self.bot
        pos = Point2(spot)
        if self.hot(pos):
            return False
        size = 2 if type_id in self.SMALL_TYPES else 3
        if bot.army.rush.contested(pos):
            return False
        cells = set(_footprint(spot, size))
        if bot.layout is not None and bot.layout.boxes_in(self._built_cells(), cells):
            return False
        # Nor where it would shut in a building place that a probe is still walking to.
        waiting = [(p, n) for p, (t, n) in self._spot_ordered.items() if bot.time - t < 15 and not self._stands_on(p)]
        if any(self.shut_in(p, n, new) for p, n, new in [(spot, size, set()), *((p, n, cells) for p, n in waiting if p != spot)]):
            return False
        if not await bot.can_place_single(type_id, pos):
            return False
        worker = bot.economy.pick_worker(pos)
        if worker is None:
            return False
        worker.build(type_id, pos)
        self._spot_ordered[spot] = (bot.time, size)
        where = "in the main" if bot.layout is not None and (int(pos.x), int(pos.y)) in bot.layout.main else "at another base"
        log.info("[%s] build %s %s at %s", bot.time_formatted, type_id.name, where, spot)
        return True

    def _pylons_to_open(self) -> list[tuple[float, float]]:
        """The middle pylon of every block that has none yet, in building order."""
        if self.bot.layout is None:
            return []
        return [b.pylons[0] for b in self.bot.layout.blocks if not self._spot_taken(b.pylons[0])]

    def _open_spots(self) -> int:
        """Free building spots in blocks whose middle pylon stands or is on its way."""
        if self.bot.layout is None:
            return 0
        return sum(not self._spot_taken(s) for b in self.bot.layout.blocks if self._spot_taken(b.pylons[0])
                   for s in b.buildings)

    async def build_pylon(self) -> bool:
        """A pylon where it is most useful: next building block, then a base without one, then second and
        third pylons in blocks that are in use (they keep the block powered if one dies)."""
        bot = self.bot
        if not bot.can_afford(U.PYLON):
            return False
        to_open = self._pylons_to_open()
        if to_open and self._open_spots() < 3:
            for spot in to_open:
                if await self._order_at(U.PYLON, spot):
                    return True
        others = bot.townhalls.ready.filter(lambda n: n.distance_to(bot.start_location) > 5)
        others = others.tags_not_in(bot.economy.unsafe_bases)  # not where the army has given up for now
        # Nor at a base under attack: marines at the natural shot six pylons in a row there, 600 minerals.
        others = others.filter(lambda n: not bot.army.rush.contested(n.position, config.RUSH_NO_PYLON))
        thin = others.filter(lambda n: bot.structures(U.PYLON).closer_than(12, n).amount < 2)
        if thin and await self._pylon_at_base(thin.first):
            return True
        if bot.layout is not None:
            backups = [p for b in bot.layout.blocks if any(self._spot_taken(s) for s in b.buildings)
                       for p in bot.layout.pylon_order(b) if not self._spot_taken(p)]
            for spot in backups + to_open:
                if await self._order_at(U.PYLON, spot):
                    return True
        # The main is full (or has no plan): behind the nexus with the fewest pylons.
        nexuses = others or bot.townhalls.tags_not_in(bot.economy.unsafe_bases) or bot.townhalls
        if not nexuses:
            return False
        return await self._pylon_at_base(min(nexuses, key=lambda n: bot.structures(U.PYLON).closer_than(12, n).amount))

    @per_step
    def _fronts(self) -> list[tuple[float, float]]:
        """Where the army waits and fights at our bases outside the main: nothing of ours is built in its way (bot/front.py)."""
        bot = self.bot
        if not config.CLEAR_FRONT:
            return []
        ground = bot.army.posts.ground
        return [p for nexus in bot.townhalls if nexus.distance_to(bot.start_location) > 5
                for p in front_of(ground.path_to_enemy(nexus.position))]

    async def _pylon_beside_front(self, nexus: Unit) -> bool:
        """Beside the way out of this base, where a gateway or two fit next to it if possible."""
        bot = self.bot
        resources = [r.position for r in (bot.mineral_field + bot.vespene_geyser).closer_than(10, nexus)]
        places = [Point2(p) for p in pylon_places(nexus.position, resources, self._fronts(), config.CLEAR_FRONT_PYLON)
                  if not self._spot_taken(p)]
        room = self._room()
        places.sort(key=lambda p: -min(10, sum(q.distance_to(p) < 6.5 for q in self._roomy_near(p, 6, room))))
        for spot in (await self._placeable(U.PYLON, places))[:5]:
            if await self._order_at(U.PYLON, (spot.x, spot.y)):
                return True
        return False

    async def _pylon_at_base(self, nexus: Unit) -> bool:
        if config.CLEAR_FRONT and await self._pylon_beside_front(nexus):
            return True
        minerals = self.bot.mineral_field.closer_than(10, nexus)
        # At most 6.96 from the nexus, or units warp in there three times slower (bot/warpin.py). 6 leaves room for rounding.
        distance = 6 if config.FAST_WARP else 7
        spot = away_from_minerals(nexus.position, minerals.center, distance) if minerals else nexus.position
        return await self.place(U.PYLON, spot, max_distance=10)

    async def assimilators(self) -> bool:
        bot = self.bot
        if self.live_gases() + bot.worker_en_route_to_build(U.ASSIMILATOR) >= self.gas_target():
            return False
        if not bot.can_afford(U.ASSIMILATOR):
            return False
        if bot.time < 300 and bot.gas_buildings and bot.vespene > config.EARLY_GAS_BANK and not self.colossi_early():
            return False  # minerals are what the first units are short of
        for nexus in self.gas_bases():
            if nexus.tag in bot.economy.closed | bot.economy.raided | bot.economy.unsafe_bases:
                continue      # enemies in its mineral line, or in front of it and stronger than we are
            for geyser in bot.vespene_geyser.closer_than(10, nexus):
                # An enemy gas building on our geyser: the order fails every time, and nothing after it gets built.
                if (bot.gas_buildings.closer_than(1, geyser) or bot.enemy_structures.closer_than(1, geyser)
                        or self.hot(geyser.position)):
                    continue
                worker = bot.economy.pick_worker(geyser.position)
                if worker is None:
                    return False
                worker.build_gas(geyser)
                return True
        return False

    def expand(self, spot: Point2) -> bool:
        """Send a probe to build the next nexus."""
        bot = self.bot
        worker = bot.workers.find_by_tag(self._walker) if self._walker is not None else None
        self._release_walker()
        if worker is None or not bot.safety.can_build(worker.position, spot):
            worker = bot.economy.pick_worker(spot)
        if worker is None:
            return False
        worker.build(U.NEXUS, spot)
        self._note_base_try(spot)
        log.info("[%s] expanding (base %d)", bot.time_formatted, self.bases + 1)
        return True

    def _walk_ahead(self, spot: Point2) -> None:
        """The probe leaves before the 400 minerals are there and arrives with them. The game takes the money at the
        order, so waiting for all of it first made every nexus as late as the walk is long: 7 to 13 seconds."""
        bot = self.bot
        if not config.WALK_AHEAD:
            return
        probe = bot.workers.find_by_tag(self._walker) if self._walker is not None else None
        if probe is None:
            if self._walker is not None:  # killed on the way: after a few of those another base is next
                self._release_walker()
                self._note_base_try(spot)
                return
            probe = bot.economy.pick_worker(spot)
            if probe is None:
                return
            seconds = config.WALK_DETOUR * probe.distance_to(spot) / config.PROBE_SPEED
            income = config.WALK_INCOME_SHARE * bot.state.score.collection_rate_minerals / 60
            if bot.minerals + seconds * income < bot.calculate_cost(U.NEXUS).minerals:
                return
            self._walker = probe.tag
            bot.reserved_workers.add(probe.tag)
        self._walker_wanted = bot.time
        if not bot.safety.can_build(probe.position, spot):
            probe.stop()                  # enemies stand there or on the way
            self._release_walker()
        elif probe.distance_to(spot) > 2:
            probe.move(spot)

    def call_off_walker(self) -> None:
        """No nexus after all (we are being beaten, or something else came first): back to the minerals."""
        if self._walker is not None and self.bot.time - self._walker_wanted > 2:
            probe = self.bot.workers.find_by_tag(self._walker)
            if probe is not None:
                probe.stop()
            self._release_walker()

    def _release_walker(self) -> None:
        if self._walker is not None:
            self.bot.reserved_workers.discard(self._walker)
            self._walker = None

    async def next_base_spot(self) -> tuple[Point2 | None, bool]:
        """Where the next nexus goes, and whether the game lets us build there right now.

        The planned third base, else the closest free one on foot. In 9 of 63 ladder games that spot was wrong or
        blocked (creep, a hatchery, a burrowed zergling). The same nexus was ordered up to 1,254 times, for minutes,
        and nothing else got built. So a spot that stays blocked is skipped.
        """
        bot = self.bot
        if bot.unblock.soon:
            return bot.natural, False
        spots = [p for p in bot.expansion_locations_list if not bot.townhalls.closer_than(bot.EXPANSION_GAP_THRESHOLD, p)]
        on_foot = await bot.client.query_pathings([[bot.start_location, p] for p in spots]) if spots else []
        order = [p for d, p in sorted(zip(on_foot, spots), key=lambda pair: pair[0]) if d > 0]
        if self.bases < 2 and bot.time < config.NATURAL_ONLY_UNTIL:
            # Early on a blocked natural is worth the wait, a far away base is not worth the walk. By name: with an enemy pylon
            # on it there is no way to its middle, and the probe set out for the next base.
            order = [bot.natural] if config.UNBLOCK and bot.natural in spots else order[:1]
        planned = bot.third_base.next_base()
        if planned is not None:
            order.insert(0, planned)
        for spot in order:
            if self._base_paused.get(spot, 0.0) > bot.time or self._not_worth_it(spot):
                continue
            if await bot.can_place_single(U.NEXUS, spot):  # our own units standing there are no problem
                return spot, True
            # An enemy walking across is gone in a moment, and so is the creep of a hatchery that stood there. A building is not.
            if not bot.enemy_structures.closer_than(8, spot) and (self._blocked_for(spot) < config.BASE_BLOCKED_PATIENCE
                                                                  or bot.unblock.just_cleared):
                return spot, False
        if self.bases < 2 and bot.army.rush.cannons.goal is not None:
            return bot.natural, False       # cannons or pylons of theirs are in the way, and we are killing them right now
        return None, False

    def _not_worth_it(self, spot: Point2) -> bool:
        """Mined out, held by the enemy, or a new nexus would be shot down there."""
        bot = self.bot
        if not config.REPLACE_DRY_BASES:
            return False
        if not bot.mineral_field.closer_than(10, spot) or self.hot(spot):
            return True
        theirs = [s for s in bot.scouting.structures.values() if s.position.distance_to(spot) < 10]
        if spot == bot.natural and bot.army.rush.cannons.rushed:
            theirs = [s for s in theirs if s.type_id not in (U.PYLON, U.PHOTONCANNON)]     # want_nexus() has looked at those
        return bool(theirs)

    def _blocked_for(self, spot: Point2) -> float:
        """How many seconds the game has refused this spot without a break."""
        now = self.bot.time
        since, last = self._base_blocked.get(spot, (now, now))
        if now - last > 5:
            since = now
        self._base_blocked[spot] = (since, now)
        return now - since

    def _note_base_try(self, spot: Point2) -> None:
        """What we cannot see blocks a spot too: the probe walks there, the order vanishes, and we send it again."""
        now = self.bot.time
        if self.bot.unblock.team:
            return                   # we know what blocks it, and probes are on it
        tries = [t for t in self._base_tries.get(spot, []) if now - t < config.BASE_SPOT_WINDOW] + [now]
        if len(tries) >= config.BASE_SPOT_TRIES:
            self._base_paused[spot] = now + config.BASE_SPOT_PAUSE
            log.info("[%s] base spot %s: %d probes sent, taking another base if this one fails too",
                     self.bot.time_formatted, spot, len(tries))
            tries = []
        self._base_tries[spot] = tries

    def _forget_base_try(self, target: Point2 | int | None) -> None:
        """We called that probe back ourselves: nothing is wrong with the spot."""
        if isinstance(target, Point2):
            for spot, tries in self._base_tries.items():
                if tries and spot.distance_to(target) < 2:
                    tries.pop()

    # ----------------------------------------------------------------- wall --
    WALL_TYPES = (U.GATEWAY, U.FORGE)

    def wall_built(self) -> int:
        """How many of the natural wall's building slots are filled."""
        wall = self.bot.wall
        if wall is None:
            return 0
        return sum(1 for b in wall.buildings if self.bot.structures.closer_than(1.0, Point2(b)))

    async def wall_pylon(self) -> bool:
        """The pylon of the natural gateway, once the gateways in the main are down: the next one goes there,
        so it has to be powered by then."""
        bot = self.bot
        wall = bot.wall
        if self.count(U.GATEWAY) < config.GATES_BEFORE_WALL or bot.army.rush.imminent:
            return False  # its 100 minerals would delay the 2nd gateway, or the next unit
        if wall is None or wall.pylon is None or bot.townhalls.amount < 2 or bot.time - self._wall_pylon_ordered < 20:
            return False
        spot = Point2(wall.pylon)
        if (bot.structures(U.PYLON).closer_than(1.0, spot) or self.hot(spot) or bot.army.rush.weaker
                or bot.army.rush.contested(spot, config.RUSH_NO_PYLON)):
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
        if wall is None or wall.pylon is None or type_id not in self.WALL_TYPES or bot.army.rush.weaker:
            return None  # weaker than what is coming: the next gateway goes where it survives, into the main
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

    def wall_slot_soon(self, type_id: U) -> bool:
        """The natural gateway's pylon is on its way: wait those few seconds instead of using the main."""
        bot = self.bot
        wall = bot.wall
        if type_id != U.GATEWAY or wall is None or wall.pylon is None or self.under_threat():
            return False
        if self.count(U.GATEWAY) < 1 or self.wall_built() >= len(wall.buildings):
            return False
        pylons = bot.structures(U.PYLON).closer_than(1.0, Point2(wall.pylon))
        if pylons:
            return not pylons.first.is_ready
        return bot.time - self._wall_pylon_ordered < 15  # the probe is still walking there

    async def build_near_pylon(self, type_id: U) -> bool:
        bot = self.bot
        if not bot.can_afford(type_id):
            return False
        if bot.tech_requirement_progress(type_id) < 1:
            return False
        in_main = type_id == U.GATEWAY and self.count(U.GATEWAY) < config.GATES_BEFORE_WALL
        slot = None if in_main else await self.wall_slot(type_id)
        if slot is not None:
            worker = bot.economy.pick_worker(slot)
            if worker is not None:
                worker.build(type_id, slot)
                self._wall_slot_ordered[(slot.x, slot.y)] = bot.time
                log.info("[%s] build %s in the natural wall at %s", bot.time_formatted, type_id.name, slot.rounded)
                return True
        elif not in_main and self.wall_slot_soon(type_id):
            return False
        # Units walk out of a robo, and out of gateways until they are warpgates: only spots with a clear exit.
        needs_exit = type_id == U.ROBOTICSFACILITY or (type_id == U.GATEWAY and not self.warpgate_done)
        layout = bot.layout
        if layout is not None and type_id in self.PLANNED_TYPES and not self._keep_for_tech(type_id):
            for spot in layout.buildings:
                if (needs_exit and spot not in layout.exits) or self._spot_taken(spot) or not self._powered(spot):
                    continue
                if await self._order_at(type_id, spot):
                    return True
            # Every powered spot is used: open the next block, unless its pylon is already on the way.
            if any(self._spot_taken(b.pylons[0]) and not self._powered(b.pylons[0]) for b in layout.blocks):
                return False
            for spot in self._pylons_to_open():
                if await self._order_at(U.PYLON, spot):
                    return True
        return await self.build_outside_plan(type_id)

    def _keep_for_tech(self, type_id: U) -> bool:
        """The last free spots in the main are not for a gateway or forge while tech buildings are to come.

        11 gateways used to fill the main by 6:10, and the Templar Archives or Robotics Bay then had nowhere to go. Against
        Protoss the archives still came at 10:40 instead of 8:00 that way, and in one game never, with 3,000 gas in the bank.
        """
        if type_id not in (U.GATEWAY, U.FORGE) or self.count(U.GATEWAY) < 3:
            return False
        if self.bot.pvp is not None:
            return self._free_spots() <= sum(max(0, n - self.count(t)) for t, n in tech(self.bot.pvp).items())
        if self.bot.pvz is not None:
            to_come = max(0, 2 - self.count(U.STARGATE)) + (not self.count(U.FLEETBEACON))
            return self._free_spots() <= to_come
        splash = (self.bot.midgame_tech and not self.count(U.TEMPLARARCHIVE)) or (
            config.LATE_TECH and self.wants_colossus() and not self.count(U.ROBOTICSBAY) and not self.count(U.TEMPLARARCHIVE))
        if not splash:
            return False
        return self._free_spots() <= 1

    def _free_spots(self) -> int:
        return sum(not self._spot_taken(s) for b in self.bot.layout.blocks for s in b.buildings)

    async def build_outside_plan(self, type_id: U) -> bool:
        """The main is full, or has no plan: a spot next to a pylon with room to walk all the way around it."""
        bot = self.bot
        if bot.time < self._next_outside_search:
            return False  # nothing fit a moment ago; searching every pylon isn't free
        pylons = list(bot.structures(U.PYLON).ready)
        if bot.layout is not None:
            pylons = [p for p in pylons if (int(p.position.x), int(p.position.y)) not in bot.layout.main]
        crowd = bot.structures.exclude_type({U.PYLON})
        pylons.sort(key=lambda p: (crowd.closer_than(6, p).amount, p.distance_to(bot.start_location)))
        room = self._room()
        for clear, _ in self._clearances():
            spots = []
            for pylon in pylons:
                near = [p for p in self._roomy_near(pylon.position, 6, room, clear) if p.distance_to(pylon) < 6.5]
                spots += sorted(near, key=lambda p: p.distance_to(pylon))[:5]
            spots = await self._placeable(type_id, spots)
            for spot in spots:
                if await self._order_at(type_id, (spot.x, spot.y)):
                    return True
            if spots:
                break
        self._next_outside_search = bot.time + 5
        enough = config.BANK_GATEWAYS_PYLON if bot.supply_used >= 180 else config.BANK_GATEWAYS_PYLON_ALWAYS
        rich = config.BANK_GATEWAYS and bot.minerals >= enough
        # Until 200 supply we need the pylon anyway, and beside the fronts there is less room than there used to be in them.
        needed = config.CLEAR_FRONT and self.supply_made() < 200
        if (type_id != U.GATEWAY or rich or needed) and bot.time >= self._next_new_spot:
            return await self.open_spot_at_a_base()
        return False

    async def build_anywhere(self, type_id: U) -> bool:
        """The one building that everything waits for, and no tidy place for it: any place with power where nobody shoots. Without one a pylon at
        the base that is furthest from them, and it goes there next.

        Three cannons in our main shot the Cybernetics Core at 3:48 (practice game on Persephone, 2026-12-24). They reached most places of our
        plan, and a Stalker of theirs stood near the others. The new one came at 5:34: until then 600 gas lay there and we made only Zealots."""
        bot, army = self.bot, self.bot.army
        if bot.time < self._next_anywhere:
            return False
        self._next_anywhere = bot.time + 1.5
        danger = [*army.rush._guns, *(e.position for e in army.enemy_fighters() if e.type_id not in WORKERS)]

        def away(p: Point2) -> float:
            return min((p.distance_to(d) for d in danger), default=99.0)

        halls, fields = bot.townhalls, [*bot.mineral_field, *bot.vespene_geyser]
        ramp = bot.main_base_ramp.top_center
        cells = {(int(p.position.x) + dx, int(p.position.y) + dy) for p in bot.structures(U.PYLON).ready
                 for dx in range(-6, 7) for dy in range(-6, 7)}
        spots = [p for p in (Point2((x + 0.5, y + 0.5)) for x, y in cells)
                 if self._powered(p) and away(p) > config.ANYWHERE_AWAY and p.distance_to(ramp) > 5
                 and all(p.distance_to(n) > 5.5 for n in halls) and all(p.distance_to(f) > 3.5 for f in fields)]
        spots.sort(key=lambda p: (-min(away(p), 20.0), p.distance_to(bot.start_location)))
        for p in (await self._placeable(type_id, spots[:60]))[:10]:
            worker = None if self.shut_in((p.x, p.y), 3) else bot.economy.pick_worker(p)
            if worker is not None:
                worker.build(type_id, p)
                self._spot_ordered[(p.x, p.y)] = (bot.time, 3)
                log.info("[%s] build %s at (%.1f, %.1f), no tidy place is left for it", bot.time_formatted, type_id.name, p.x, p.y)
                return True
        for nexus in sorted(halls.ready, key=lambda n: -away(n.position)):
            if away(nexus.position) > config.ANYWHERE_AWAY + 3 and not bot.structures(U.PYLON).closer_than(12, nexus):
                return await self._pylon_at_base(nexus)
        return False

    async def open_spot_at_a_base(self) -> bool:
        """A pylon next to clear ground at one of our bases, so what fits nowhere gets a place.

        With 11 gateways the main's plan is full. The Templar Archives then never went up in 2 of 3 test games,
        with 1,000+ gas banked, because no standing pylon had room for a 3x3 around it.
        """
        bot = self.bot
        self._next_new_spot = bot.time + 10
        if not bot.can_afford(U.PYLON):
            return False
        enemy, room, fronts = bot.enemy_start_locations[0], self._room(), self._fronts()
        home = bot.army.posts.ground.to_us
        for clear, reach in self._clearances():
            for nexus in bot.townhalls.ready.sorted_by_distance_to(bot.start_location):
                if bot.time < self._opened.get(nexus.tag, -99.0) + 30:
                    continue        # that pylon takes 18 s, plus the probe's walk
                roomy = self._roomy_near(nexus.position, reach, room, clear)
                spots = [p for p in roomy if 7.5 < p.distance_to(nexus) < reach and home(p) < home(nexus.position) + 12]
                spots.sort(key=lambda p: -p.distance_to(enemy))  # behind the nexus, not in front of it
                beside = [Point2((int(spot.x) + dx, int(spot.y) + dy)) for spot in spots[:8]
                          for dx, dy in ((5, 0), (-4, 0), (0, 5), (0, -4))]  # just outside the clear ring _room asks for
                beside = [p for p in beside if all(p.distance_to(f) >= config.CLEAR_FRONT_PYLON for f in fronts)]
                beside.sort(key=lambda p: -min(10, sum(q.distance_to(p) < 6.5 for q in roomy)))      # room for more than one
                for spot in await self._placeable(U.PYLON, beside):
                    if await self._order_at(U.PYLON, (int(spot.x), int(spot.y))):
                        self._opened[nexus.tag] = bot.time
                        return True
        return False

    def _clearances(self) -> list[tuple[float, int]]:
        """(cells a building stays off the ground in front of a base, cells from the nexus where we look for a new place).

        Closer to it and further out only when nothing else fits and money piles up: 9 gateways and 3,955 minerals banked at 11:00 on
        Ley Lines, 9 and 6,460 at 13:00 on Persephone. At bases 2 to 4 of the ladder maps 2 to 5 gateways fit, that way 10 to 15."""
        rich = self.bot.minerals >= config.CLEAR_FRONT_BANK
        return [(config.CLEAR_FRONT_BUILDING, 13)] + [(config.CLEAR_FRONT_RICH, 18)] * rich

    async def _placeable(self, type_id: U, spots: list[Point2]) -> list[Point2]:
        """The spots the game would let us build on, in the same order. One question for all: each one costs time."""
        if not spots:
            return []
        return [p for p, ok in zip(spots, await self.bot.can_place(type_id, spots)) if ok]

    def _room(self) -> np.ndarray:
        """The cells ([y, x]) where a 3x3 building would leave two walkable cells on every side."""
        walk = self.bot.game_info.pathing_grid.data_numpy
        room = minimum_filter(walk, size=7, mode="constant", cval=0)
        area = self.bot.game_info.playable_area
        room[:area.y + 3] = room[area.y + area.height - 3:] = 0
        room[:, :area.x + 3] = room[:, area.x + area.width - 3:] = 0
        return room

    def _roomy_near(self, where: Point2, reach: int, room: np.ndarray, clear: float = config.CLEAR_FRONT_BUILDING) -> list[Point2]:
        """Middles for a 3x3 building near here with room all around (see _room), off the mining lanes, the bases,
        the natural's choke, the ramp and `clear` cells off the ground our army fights on."""
        bot = self.bot
        x0, y0 = max(0, int(where.x) - reach), max(0, int(where.y) - reach)
        xs, ys = np.nonzero(room[y0:int(where.y) + reach + 1, x0:int(where.x) + reach + 1].T)
        spots = np.column_stack((x0 + xs + 0.5, y0 + ys + 0.5))
        keep_off = [
            (6, [bot.main_base_ramp.top_center, bot.main_base_ramp.bottom_center]),
            (5, bot.wall.line if bot.wall is not None else []),
            (7, bot.expansion_locations_list),      # a nexus stands here, or will
            (6, [r.position for r in bot.mineral_field] + [r.position for r in bot.vespene_geyser]),
            (clear, self._fronts()),
        ]
        for distance, points in keep_off:
            if len(points) and len(spots):
                spots = spots[cdist(spots, np.array(points, dtype=float)).min(axis=1) >= distance]
        return [Point2(p) for p in spots.tolist()]

    async def place(self, type_id: U, near: Point2, max_distance: int = 15) -> bool:
        bot = self.bot
        pos = await bot.find_placement(type_id, near, max_distance=max_distance, placement_step=2)
        size = 2 if type_id in self.SMALL_TYPES else 3
        if pos is not None and self.shut_in(pos, size):
            steps = range(-max_distance, max_distance + 1, 2)
            around = sorted((near.offset((dx, dy)) for dx in steps for dy in steps), key=near.distance_to)
            pos = next((p for p in await self._placeable(type_id, around) if not self.shut_in(p, size)), None)
        if pos is None or self.hot(pos) or bot.army.rush.contested(pos):        # three pylons in a row were shot by the same cannon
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
        log.info("[%s] build %s at %s", bot.time_formatted, type_id.name, pos.rounded)
        return True
