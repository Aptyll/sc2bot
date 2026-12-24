"""Practice opponents that copy early rushes, and how often Bulwark survives them.

    python tools/rush_lab.py --rushes all --maps ladder --seeds 1 --parallel 3 --out replays/rush.jsonl
    python tools/rush_lab.py --rushes flood --maps TorchesAIE_v4 --bot-dir /path/to/another/checkout
    python tools/rush_lab.py --summary replays/old.jsonl replays/new.jsonl

The built-in AI's "rush" is one attack with one shape, and most real rushes look different. Four of these copy the build
times, worker counts and wave sizes of ladder games we lost (pool, flood, roach, marines); the rest are standard rushes
from research/early-attacks.md and some that no ladder bot has tried on us yet. They keep attacking until --time-limit.

--bot-dir runs the Bulwark code of another folder, to compare two versions on the same maps and seeds. Copy a version
to its own folder before a long batch, so that edits don't leak into running games.
--hide-race plays as against someone who picked Random: Bulwark learns the race from the first unit it sees (~1:00).
--bonus 0.4 gives the attacker 0.4 free units for every one it makes, for a rush played better than ours are.
A game counts as held when we end it with a nexus, at least 20 probes, and no bigger enemy army than ours at home.
NO ATTACK means that the opponent never came, so the game proves nothing: read its RUSHER lines in the log. The same
goes for CRASHED, and for one that leaves most of its money unspent.
Each game runs two clients: 3 at once is the most for 4 cores and 16 GB.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROXY_DISTANCE = 40                             # cells from our natural, on the way to the enemy
LADDER_MAPS = ["MagannathaAIE_v2", "UltraloveAIE_v2", "LeyLinesAIE_v3", "TorchesAIE_v4", "PersephoneAIE_v4",
               "IncorporealAIE_v4", "PylonAIE_v4"]
PRODUCTION = {"BARRACKS", "FACTORY", "GATEWAY", "STARPORT", "STARGATE", "ROBOTICSFACILITY"}


@dataclass
class Rush:
    race: str
    workers: int                                # stop making workers here
    build: list = field(default_factory=list)   # (worker count that must exist, or seconds if > 30, structure name)
    units: list = field(default_factory=list)   # (unit, most to own or None), in order of preference
    first_wave: int = 8                         # attack once this many are out...
    wave: int = 6                               # ...then send reinforcements in groups of this many
    gas: int = 0                                # workers on gas
    gas_until: float = 999.0
    upgrade: str | None = None
    queens: int = 0
    proxy: bool = False                         # production goes up near our natural
    hunt_workers: bool = False                  # run past the army and kill probes
    drones: int = 0                             # workers that join the first wave
    hidden: str | None = None                   # only these attack, and banshees cloak near us
    hatch_at: float = 0.0                       # when a hatchery goes up in our natural or right beside it (0 = never), then...
    spines: int = 1                             # ...so many spine crawlers around it, each by its own drone
    drones_at: float = 0.0                      # those workers leave at this time, without waiting for a wave
    crafty: bool = False                        # they move like a person's: see crafty_workers()
    at_home: int = 0                            # with proxy: this many production buildings still go up at home
    mule: bool = False                          # orbital command and MULEs
    cannons: bool = False                       # pylons and photon cannons at our natural, then closer and closer to our nexus
    fast_cannons: int = 0                       # so many there as early as they can stand, then a normal game behind them
    inside: int = 0                             # so many in the far corner of our main behind pylons: see cannons_inside()
    block: bool = False                         # one pylon right where our second nexus goes, otherwise a normal game
    bunkers: int = 0                            # so many beside our natural, built by an SCV that waits there. All marines go in
    banelings: int = 0                          # zerglings turned into banelings for the first wave, and kept up after it
    staged: int = 0                             # this many banelings appear next to one of our mineral lines every 20 s

    def away(self, i: int) -> bool:
        """Does this entry of the build list go up near our natural? A pylon goes where the next building that makes units
        does, or that one has no power."""
        names = [name for _, name in self.build]
        if names[i] == "PYLON":
            i = next((k for k in range(i, len(names)) if names[k] in PRODUCTION), i)
        if not self.proxy or names[i] not in PRODUCTION | {"PYLON"}:
            return False
        return sum(name in PRODUCTION for name in names[:i + 1]) > self.at_home

    @property
    def attacks(self) -> bool:
        """The normal openings never do before the time limit."""
        return self.first_wave < 99 or self.drones_at > 0 or self.cannons or self.fast_cannons > 0 or self.inside > 0 or self.bunkers > 0


RUSHES = {
    # Normal openings that never attack before the time limit: how often do we see a rush that is not there?
    "zerg_third": Rush("Zerg", 40, [(46, "HATCHERY"), (60, "EXTRACTOR"), (66, "SPAWNINGPOOL"), (165, "HATCHERY")],
                       [("ZERGLING", 6)], 99, 99, gas=3, queens=4),
    "zerg_twobase": Rush("Zerg", 34, [(50, "HATCHERY"), (58, "SPAWNINGPOOL"), (62, "EXTRACTOR"), (225, "HATCHERY")],
                         [("ZERGLING", 6)], 99, 99, gas=3, queens=3),
    "terran_expand": Rush("Terran", 40, [(14, "SUPPLYDEPOT"), (40, "BARRACKS"), (46, "REFINERY"), (100, "COMMANDCENTER"),
                                         (130, "FACTORY")], [("MARINE", 6)], 99, 99, gas=3),
    "terran_slow": Rush("Terran", 34, [(14, "SUPPLYDEPOT"), (40, "BARRACKS"), (46, "REFINERY"), (95, "FACTORY"),
                                       (155, "COMMANDCENTER")], [("HELLION", 2), ("MARINE", 6)], 99, 99, gas=3),
    "protoss_expand": Rush("Protoss", 40, [(18, "PYLON"), (36, "GATEWAY"), (44, "ASSIMILATOR"), (82, "NEXUS"),
                                           (90, "CYBERNETICSCORE"), (100, "ASSIMILATOR"), (150, "GATEWAY")],
                           [("STALKER", 4), ("ZEALOT", 2)], 99, 99, gas=3),
    # Invisible units. "banshee" has yenniku's times (starport 2:31, tech lab 3:09, first banshee 4:25), "dts" is a common
    # two-base opening (dark shrine at about 2:50, first dark templar at about 4:40).
    "banshee": Rush("Terran", 34, [(14, "SUPPLYDEPOT"), (27, "REFINERY"), (40, "BARRACKS"), (102, "FACTORY"), (108, "REFINERY"),
                                   (149, "STARPORT"), (165, "COMMANDCENTER"), (185, "STARPORTTECHLAB")],
                    [("BANSHEE", 3), ("MARINE", 6)], 1, 1, gas=3, hunt_workers=True, hidden="BANSHEE"),
    "dts": Rush("Protoss", 34, [(18, "PYLON"), (36, "GATEWAY"), (44, "ASSIMILATOR"), (78, "NEXUS"), (88, "CYBERNETICSCORE"),
                                (95, "ASSIMILATOR"), (128, "TWILIGHTCOUNCIL"), (165, "DARKSHRINE"), (200, "GATEWAY")],
                [("DARKTEMPLAR", 4), ("STALKER", 2)], 1, 1, gas=3, hunt_workers=True, hidden="DARKTEMPLAR"),
    # Copies of ladder losses. Build times are from the replays.
    "pool": Rush("Zerg", 14, [(17, "SPAWNINGPOOL")], [("ZERGLING", None)], 12, 6, hunt_workers=True),                             # supavibe-random 4:41
    "pool8": Rush("Zerg", 14, [(17, "SPAWNINGPOOL")], [("ZERGLING", None)], 10, 6, hunt_workers=True, drones=8, hatch_at=65),   # the real supavibe-random 4:41
    "spines": Rush("Zerg", 16, [(40, "SPAWNINGPOOL")], [("ZERGLING", None)], 10, 6, queens=1, hatch_at=76, spines=5),    # shared online (spawningtool.com build 204312, 2026)
    "flood": Rush("Zerg", 22, [(57, "HATCHERY"), (64, "SPAWNINGPOOL"), (68, "EXTRACTOR")], [("ZERGLING", None)],
                  26, 10, gas=3, gas_until=140, upgrade="ZERGLINGMOVEMENTSPEED", queens=2),                    # Speedling-Flood 5:59
    "roach": Rush("Zerg", 20, [(46, "EXTRACTOR"), (49, "SPAWNINGPOOL"), (71, "HATCHERY"), (138, "ROACHWARREN")],
                  [("ROACH", 8), ("ZERGLING", None)], 18, 8, gas=3, queens=1),                                 # ReLLM 6:56
    "marines": Rush("Terran", 19, [(14, "SUPPLYDEPOT"), (40, "BARRACKS"), (54, "BARRACKS"), (76, "BARRACKS"), (102, "BARRACKS")],
                    [("MARINE", None)], 9, 5),                                                                 # Firo 5:44
    # Standard rushes.
    "proxygate": Rush("Protoss", 17, [(20, "PYLON"), (44, "GATEWAY"), (50, "GATEWAY"), (100, "GATEWAY")], [("ZEALOT", None)], 3, 2,
                      proxy=True),
    "proxygate4": Rush("Protoss", 18, [(20, "PYLON"), (44, "GATEWAY"), (50, "GATEWAY"), (82, "GATEWAY"), (100, "GATEWAY")],
                       [("ZEALOT", None)], 3, 2, proxy=True),                      # "proxygate" banks 1,700 by 6:30, this one spends
    "proxyrax": Rush("Terran", 18, [(14, "SUPPLYDEPOT"), (42, "BARRACKS"), (50, "BARRACKS"), (74, "BARRACKS"), (88, "BARRACKS"), (100, "BARRACKS")], [("MARINE", None)], 5, 3,
                     proxy=True),
    "scvrax": Rush("Terran", 19, [(14, "SUPPLYDEPOT"), (36, "BARRACKS"), (54, "BARRACKS"), (74, "SUPPLYDEPOT"), (75, "BARRACKS"), (101, "BARRACKS")],
                   [("MARINE", None)], 4, 2, proxy=True, at_home=1, mule=True, drones=11, drones_at=137),      # Firo 5:44, twice on the ladder
    "hellions": Rush("Terran", 24, [(14, "SUPPLYDEPOT"), (40, "BARRACKS"), (46, "REFINERY"), (86, "FACTORY"), (90, "REFINERY"),
                                    (130, "FACTORY")], [("HELLION", None), ("MARINE", 4)], 4, 4, gas=3),
    "fourgate": Rush("Protoss", 22, [(18, "PYLON"), (38, "GATEWAY"), (46, "ASSIMILATOR"), (85, "CYBERNETICSCORE"),
                                     (95, "ASSIMILATOR"), (125, "GATEWAY"), (135, "GATEWAY"), (150, "GATEWAY")],
                     [("STALKER", None), ("ZEALOT", None)], 7, 4, gas=3),
    # Common among humans, never met on the ladder so far.
    "banelings": Rush("Zerg", 22, [(57, "HATCHERY"), (64, "SPAWNINGPOOL"), (66, "EXTRACTOR"), (135, "BANELINGNEST")],
                      [("ZERGLING", None), ("BANELING", 0)], 26, 10, gas=3, upgrade="ZERGLINGMOVEMENTSPEED", queens=1, banelings=8),
    "banelings12": Rush("Zerg", 15, [(18, "SPAWNINGPOOL"), (22, "EXTRACTOR"), (68, "BANELINGNEST")],
                        [("ZERGLING", None), ("BANELING", 0)], 14, 8, gas=3, banelings=5),
    "voidrays": Rush("Protoss", 22, [(18, "PYLON"), (36, "GATEWAY"), (44, "ASSIMILATOR"), (52, "ASSIMILATOR"), (84, "CYBERNETICSCORE"),
                                     (92, "PYLON"), (121, "STARGATE"), (125, "STARGATE"), (150, "PYLON"), (155, "GATEWAY"),
                                     (165, "GATEWAY")],
                     [("VOIDRAY", None), ("ZEALOT", None)], 4, 3, proxy=True, at_home=1, gas=3),
    "oracles": Rush("Protoss", 34, [(18, "PYLON"), (36, "GATEWAY"), (44, "ASSIMILATOR"), (52, "ASSIMILATOR"), (84, "CYBERNETICSCORE"),
                                    (92, "PYLON"), (121, "STARGATE"), (150, "NEXUS")],
                    [("ORACLE", None), ("STALKER", 2)], 1, 1, proxy=True, at_home=1, gas=3, hidden="ORACLE"),
    "immortals": Rush("Protoss", 22, [(18, "PYLON"), (36, "GATEWAY"), (44, "ASSIMILATOR"), (52, "ASSIMILATOR"), (84, "CYBERNETICSCORE"),
                                      (92, "PYLON"), (121, "ROBOTICSFACILITY"), (128, "GATEWAY"), (150, "GATEWAY")],
                      [("IMMORTAL", None), ("STALKER", None), ("ZEALOT", None)], 5, 3, proxy=True, at_home=1, gas=3),
    "adepts": Rush("Protoss", 23, [(18, "PYLON"), (36, "GATEWAY"), (44, "ASSIMILATOR"), (84, "CYBERNETICSCORE"), (90, "ASSIMILATOR"),
                                   (122, "TWILIGHTCOUNCIL"), (128, "GATEWAY"), (136, "GATEWAY"), (150, "GATEWAY")],
                   [("ADEPT", None)], 8, 4, gas=3, upgrade="ADEPTPIERCINGATTACK", hunt_workers=True),
    "reapers": Rush("Terran", 20, [(14, "SUPPLYDEPOT"), (36, "BARRACKS"), (40, "REFINERY"), (52, "BARRACKS"), (62, "REFINERY"),
                                   (76, "BARRACKS")], [("REAPER", None)], 3, 2, gas=3, hunt_workers=True),
    "battlecruisers": Rush("Terran", 26, [(14, "SUPPLYDEPOT"), (40, "BARRACKS"), (44, "REFINERY"), (60, "REFINERY"), (86, "FACTORY"),
                                          (129, "STARPORT"), (166, "FUSIONCORE"), (167, "STARPORTTECHLAB")],
                           [("BATTLECRUISER", None), ("MARINE", 6)], 1, 1, gas=3, hidden="BATTLECRUISER"),
    # No rush, a drill: what do a few Banelings in a mineral line cost, twelve times in a row?
    "staged_banelings": Rush("Zerg", 14, [(40, "SPAWNINGPOOL")], [("BANELING", 0)], 1, 1, staged=4),
    "workers": Rush("Protoss", 12, [], [], 99, 99, hunt_workers=True, drones=12, drones_at=2),           # every worker attacks at once
    "workers_crafty": Rush("Terran", 22, [(14, "SUPPLYDEPOT"), (16, "BARRACKS")], [("MARINE", None)], 99, 99, drones=12, drones_at=1,
                           crafty=True),                                                                    # the same, moved by a person
    "pylon_block": Rush("Protoss", 40, [(18, "PYLON"), (36, "GATEWAY"), (44, "ASSIMILATOR"), (82, "NEXUS"), (90, "CYBERNETICSCORE"),
                                        (100, "ASSIMILATOR"), (150, "GATEWAY")], [("STALKER", 4), ("ZEALOT", 2)], 99, 99, gas=3, block=True),
    # BenBotBC (test match 5231591): his SCV waited beside our natural, the bunker was begun at 1:21, his own second base at 1:45.
    "bunker": Rush("Terran", 40, [(14, "SUPPLYDEPOT"), (33, "BARRACKS"), (105, "COMMANDCENTER"), (125, "REFINERY"), (185, "FACTORY")],
                   [("MARINE", 10)], 99, 99, gas=3, bunkers=1),
    "bunkers": Rush("Terran", 20, [(14, "SUPPLYDEPOT"), (33, "BARRACKS"), (46, "BARRACKS"), (170, "COMMANDCENTER")],
                    [("MARINE", None)], 99, 99, bunkers=3),
    "cannons": Rush("Protoss", 17, [(18, "PYLON")], [], 99, 99, cannons=True),
    # The same from a player who spends his money: five cannons from 1:10 on, a second base behind them, then immortals.
    "cannons_expand": Rush("Protoss", 38, [(18, "PYLON"), (36, "FORGE"), (118, "NEXUS"), (130, "GATEWAY"), (140, "ASSIMILATOR"),
                                           (172, "CYBERNETICSCORE"), (180, "ASSIMILATOR"), (190, "GATEWAY"), (225, "ROBOTICSFACILITY"),
                                           (235, "GATEWAY")],
                           [("IMMORTAL", 3), ("STALKER", None), ("ZEALOT", 4)], 10, 5, fast_cannons=5, gas=3),
    # sharkbot (test match 5231594): his cannons, a gateway and a robotics facility stood in our main, his second base came at 3:40.
    "cannons_inside": Rush("Protoss", 44, [(18, "PYLON"), (45, "FORGE"), (160, "GATEWAY"), (170, "ASSIMILATOR"), (206, "CYBERNETICSCORE"),
                                           (220, "NEXUS"), (230, "ASSIMILATOR"), (300, "GATEWAY"), (320, "ROBOTICSFACILITY")],
                           [("IMMORTAL", 2), ("STALKER", None), ("ZEALOT", 3)], 5, 4, inside=3, gas=3),
}


# ------------------------------------------------------------------ one game --
def play(rush_name: str, map_name: str, seed: int, limit: int, bot_dir: str, replay: str | None, hide_race: bool = False,
         bonus: float = 0.0) -> dict:
    sys.path.insert(0, bot_dir)
    from sc2 import maps
    from sc2.bot_ai import BotAI
    from sc2.data import Race
    from sc2.ids.ability_id import AbilityId
    from sc2.ids.buff_id import BuffId
    from sc2.ids.unit_typeid import UnitTypeId as U
    from sc2.ids.upgrade_id import UpgradeId
    from sc2.main import run_game
    from sc2.player import Bot
    from sc2.position import Point2

    from bot.layout import main_ground
    from bot.main import BulwarkBot

    spec = RUSHES[rush_name]
    townhalls = {"Zerg": U.HATCHERY, "Terran": U.COMMANDCENTER, "Protoss": U.NEXUS}
    supply = {"Zerg": U.OVERLORD, "Terran": U.SUPPLYDEPOT, "Protoss": U.PYLON}[spec.race]
    worker = {"Zerg": U.DRONE, "Terran": U.SCV, "Protoss": U.PROBE}[spec.race]
    army_types = {U[n] for n, _ in spec.units}
    gas_types = {"EXTRACTOR", "REFINERY", "ASSIMILATOR"}
    production = {U[name] for name in PRODUCTION}
    made_at = {U.MARINE: U.BARRACKS, U.REAPER: U.BARRACKS, U.HELLION: U.FACTORY, U.BANSHEE: U.STARPORT, U.BATTLECRUISER: U.STARPORT,
               U.ZEALOT: U.GATEWAY, U.STALKER: U.GATEWAY, U.ADEPT: U.GATEWAY, U.DARKTEMPLAR: U.GATEWAY,
               U.IMMORTAL: U.ROBOTICSFACILITY, U.VOIDRAY: U.STARGATE, U.ORACLE: U.STARGATE}
    shared = {"army": 0.0, "first_wave_at": None, "unspent": 0, "crashed": False, "halls": [], "economy": [0, 0, 0]}

    class Rusher(BotAI):
        async def on_start(self) -> None:
            self.client.game_step = 2 if spec.crafty else 4
            self.done = 0                # entries of the build list ordered
            self.ordered_at = -99.0
            self.sent: set[int] = set()
            self.closed = False                     # no way into our natural...
            self.wall = None                        # ...and the building to take down
            self.proxy_spot = None
            self.proxy_worker = None
            self.team: dict[int, int] = {}     # Terran: which SCV builds which entry of the build list
            self.fighters: set[int] = set()
            self.together = self.strike = False     # crafty workers: they have met, they have reached our mineral line
            self.hurt: set[int] = set()             # ...and these walk home
            self.hatch_worker = None
            self.hatch_done = False
            self.spines, self.spine_at = 0, 0.0
            self.cannon_ordered_at = -99.0
            self.nest: dict[int, Point2] = {}       # cannons_inside(): where the buildings of its plan stand
            self.last_spot: Point2 | None = None
            self.decoys: set[int] = set()           # ...two workers that keep our probes busy meanwhile...
            self.scared: dict[int, float] = {}      # ...and until when each of them runs
            self.next_staged, self.staged = 150.0, 0
            self.resting: set[int] = set()     # Oracles without energy or shield
            self.jumped: dict[int, float] = {}                # Battlecruiser -> when it last jumped
            self.met: set[int] = set()         # units already counted for the bonus...
            self.gifts: dict = {}              # ...free ones that are about to appear...
            self.owed = 0.0                    # ...and the part of the next one

        def send_builders(self) -> None:
            """An SCV stays with its barracks for 46 s, so each proxied one has its own, and it leaves in time."""
            if spec.race != "Terran" or not spec.proxy:
                return
            for i in range(self.done, len(spec.build)):
                if i not in self.team and spec.away(i) and self.time >= spec.build[i][0] - 28 and self.workers:
                    w = self.workers.tags_not_in(set(self.team.values()) | self.fighters).random
                    self.team[i] = w.tag
                    w.move(self.proxy_spot)

        def orbital(self) -> None:
            from sc2.ids.ability_id import AbilityId

            th = self.townhalls.first
            if not spec.mule:
                return
            if th.type_id == U.COMMANDCENTER and th.is_ready and self.structures(U.BARRACKS).ready and self.supply_workers >= spec.workers - 1:
                if self.can_afford(U.ORBITALCOMMAND):
                    th(AbilityId.UPGRADETOORBITAL_ORBITALCOMMAND)
            elif th.type_id == U.ORBITALCOMMAND and th.energy >= 50:
                th(AbilityId.CALLDOWNMULE_CALLDOWNMULE, self.mineral_field.closest_to(th))

        async def cannon_rush(self) -> None:
            nat, main = shared.get("natural"), self.enemy_start_locations[0]
            if not spec.cannons or nat is None or self.time < 22 or self.time - self.cannon_ordered_at < 2.5:
                return
            home = self.structures(U.PYLON).ready.closer_than(20, self.start_location)
            if not self.structures(U.FORGE):
                if home and self.can_afford(U.FORGE) and not self.already_pending(U.FORGE):
                    await self.build(U.FORGE, near=home.first)
                return
            w = self.units.find_by_tag(self.hatch_worker) if self.hatch_worker else None
            if w is None:
                if self.workers:
                    self.hatch_worker = self.workers.random.tag
                return
            cannons = self.structures(U.PHOTONCANNON)
            goal = nat.towards(main, 5 + 7 * min(cannons.amount // 2, 3))
            if w.distance_to(goal) > 12:
                w.move(goal)
                return
            powered = self.structures(U.PYLON).closer_than(8, goal)
            t = U.PHOTONCANNON if powered.ready and self.structures(U.FORGE).ready else U.PYLON
            if (t == U.PYLON and powered) or not self.can_afford(t):
                return
            spot = await self.find_placement(t, goal, max_distance=8, placement_step=1)
            if spot is not None:
                w.build(t, spot)
                self.cannon_ordered_at = self.time
                if t == U.PHOTONCANNON and shared["first_wave_at"] is None:
                    shared["first_wave_at"] = round(self.time)

        async def fast_cannon_rush(self) -> None:
            """The probe is at our natural before the forge is finished. The first pylon stands on the far side of the natural,
            the cannons between it and the place for our nexus, the later ones on our way down from the main."""
            nat, main = shared.get("natural"), self.enemy_start_locations[0]
            guns = self.structures(U.PHOTONCANNON)
            if not spec.fast_cannons or nat is None or self.time < 19 or guns.amount >= spec.fast_cannons:
                return
            w = self.units.find_by_tag(self.hatch_worker) if self.hatch_worker else None
            if w is None:
                if self.workers:
                    self.hatch_worker = self.workers.random.tag
                return
            goal = nat.towards(main, -7 if guns.amount < 3 else 7)
            if w.distance_to(goal) > 9:
                w.move(goal)
                return
            if self.time - self.cannon_ordered_at < 1.5:
                return
            pylon = self.structures(U.PYLON).closer_than(9, goal)
            t = U.PHOTONCANNON if pylon.ready and self.structures(U.FORGE).ready else U.PYLON
            if t == U.PYLON and pylon or not self.can_afford(t):
                chasing = self.enemy_units.filter(lambda e: not e.is_flying and e.distance_to(w) < 2.5)
                if chasing:
                    w.move(w.position.towards(chasing.closest_to(w).position, -4))
                return
            spot = await self.find_placement(t, pylon.ready.first.position.towards(nat, 3) if t == U.PHOTONCANNON else goal,
                                             max_distance=8, placement_step=1)
            if spot is not None:
                w.build(t, spot)
                self.cannon_ordered_at = self.time
                if t == U.PHOTONCANNON and shared["first_wave_at"] is None:
                    shared["first_wave_at"] = round(self.time)
                print(f"CANNONS {self.time_formatted} {t.name} at {spot}, {guns.amount} cannons, our natural {nat}", flush=True)

        async def cannons_inside(self) -> None:
            """One worker sits between his own buildings in the corner of our main that is furthest from our nexus and our ramp. A pylon at
            1:19, a cannon at 1:41 with a pylon on either side, a second cannon and a gateway behind them, then a cannon closer to us."""
            corner, main = shared.get("corner"), self.enemy_start_locations[0]
            if not spec.inside or corner is None or self.time < 44:
                return
            self.run_around()
            w = self.units.find_by_tag(self.hatch_worker) if self.hatch_worker else None
            if w is None:
                if self.time < 240:
                    self.hatch_worker = self.workers.tags_not_in(self.decoys).random.tag
                return
            if w.distance_to(corner) > 14:
                w.move(corner)
                return
            waiting = self.last_spot is not None and not self.structures.closer_than(1, self.last_spot)
            if self.time - self.cannon_ordered_at < (5 if waiting else 0.5):
                return
            ahead = Point2(((main.x - corner.x) / corner.distance_to(main), (main.y - corner.y) / corner.distance_to(main)))
            at = lambda far, side: Point2((corner.x + far * ahead.x - side * ahead.y, corner.y + far * ahead.y + side * ahead.x))
            plan = [(U.PYLON, 0, 0), (U.PHOTONCANNON, 2, 0), (U.PYLON, 1, 2), (U.PYLON, 2, -2), (U.PHOTONCANNON, 0, 4), (U.GATEWAY, 5, -3)]
            plan += [(U.PHOTONCANNON, 7 + 2 * k, 4) for k in range(spec.inside - 2)] + [(U.ROBOTICSFACILITY, 3, 7)]
            for i, (t, far, side) in enumerate(plan):
                if i in self.nest and self.structures(t).closer_than(1, self.nest[i]):
                    continue
                if t == U.ROBOTICSFACILITY and self.time < 255 or self.tech_requirement_progress(t) < 1:
                    return
                if not self.can_afford(t) or t != U.PYLON and not self.structures(U.PYLON).ready.closer_than(9, corner):
                    return
                spot = await self.find_placement(t, at(far, side), max_distance=5, placement_step=1)
                if spot is None:
                    continue
                w.build(t, spot)
                w.move(at(1.5, 1), queue=True)
                self.nest[i], self.last_spot, self.cannon_ordered_at = spot, spot, self.time
                if t == U.PHOTONCANNON and shared["first_wave_at"] is None:
                    shared["first_wave_at"] = round(self.time)
                print(f"CANNONS {self.time_formatted} {t.name} at {spot}, corner {corner}, our nexus {main}", flush=True)
                return

        def run_around(self) -> None:
            """Two workers bite the probes and the nexus at our natural, and leave over the minerals as soon as two of ours come close."""
            if not self.decoys and self.time > 50:
                self.decoys = self.workers.tags_not_in({self.hatch_worker}).take(2).tags
            nat, home = shared["natural"], self.mineral_field.closest_to(self.start_location)
            for w in self.workers.tags_in(self.decoys):
                near = self.enemy_units.filter(lambda e: not e.is_flying and e.distance_to(w) < 7)
                if near.closer_than(3.5, w).amount >= 2 or near.exclude_type({U.PROBE}):
                    self.scared[w.tag] = self.time + 1.5
                if self.time < self.scared.get(w.tag, 0.0):
                    w.gather(home)
                elif w.distance_to(nat) > 12:
                    w.move(nat)
                else:
                    prey = near or self.enemy_structures.closer_than(14, w)
                    if prey and w.order_target != prey.closest_to(w).tag:
                        w.attack(prey.closest_to(w))

        async def block_natural(self) -> None:
            """A pylon where our second nexus goes, a minute into the game."""
            nat = shared.get("natural")
            if not spec.block or self.hatch_done or nat is None or self.time < 20:
                return
            w = self.units.find_by_tag(self.hatch_worker) if self.hatch_worker else None
            if w is None:
                if self.workers and self.hatch_worker is None:
                    self.hatch_worker = self.workers.random.tag
            elif self.structures(U.PYLON).closer_than(2, nat):
                w.move(self.start_location)
                self.hatch_done = True
                print(f"BLOCKED {self.time_formatted} a pylon stands at our natural {nat}", flush=True)
            elif self.time > 50 and w.distance_to(nat) < 12 and self.can_afford(U.PYLON):
                w.build(U.PYLON, nat.rounded)
            elif w.distance_to(nat) > 6:
                w.move(nat)

        async def bunker_rush(self) -> None:
            nat, main = shared.get("natural"), self.enemy_start_locations[0]
            if not spec.bunkers or nat is None or self.time < 40:
                return
            bunkers = self.structures(U.BUNKER)
            w = self.units.find_by_tag(self.hatch_worker) if self.hatch_worker else None
            if bunkers.amount < spec.bunkers and self.time < 180:
                front = nat.towards(self.start_location, 9)
                if w is None:
                    if self.workers:
                        self.hatch_worker = self.workers.closest_to(main).tag
                elif not self.structures(U.BARRACKS).ready or not self.can_afford(U.BUNKER):
                    if w.distance_to(nat) > 9 and not w.is_constructing_scv:
                        w.move(nat.towards(main, 6))
                elif w.is_idle or not w.is_constructing_scv and self.time - self.cannon_ordered_at > 4:
                    spot = await self.find_placement(U.BUNKER, front, max_distance=9, placement_step=1)
                    if spot is not None:
                        w.build(U.BUNKER, spot)
                        self.cannon_ordered_at = self.time
                        shared["first_wave_at"] = shared["first_wave_at"] or round(self.time)
                        print(f"BUNKER {self.time_formatted} at {spot}, our natural {nat}", flush=True)
            for m in self.units(U.MARINE):
                room = bunkers.ready.filter(lambda b: b.cargo_left > 0)
                if room and m.distance_to(room.closest_to(m)) < 9:
                    m(AbilityId.SMART, room.closest_to(m))
                elif bunkers and (m.is_idle or m.distance_to(bunkers.closest_to(m)) > 9):
                    m.attack(bunkers.closest_to(m).position.towards(self.start_location, 3))

        async def place_for_proxies(self) -> Point2:
            """About PROXY_DISTANCE steps from their natural, not far off our way there, where a pylon and four buildings fit.

            Asked from the game, because the path in our own map model runs through a mineral wall on Torches: the
            builder stood there until 3:50. A fixed place on the path is often too narrow for the fourth gateway."""
            grid = self.game_info.placement_grid.data_numpy
            high, wide = grid.shape
            nat = shared["natural"]
            spots = [Point2((x, y)) for x in range(10, wide - 10, 4) for y in range(10, high - 10, 4)
                     if 16 < nat.distance_to((x, y)) < PROXY_DISTANCE + 5 and grid[y - 7:y + 8, x - 7:x + 8].sum() >= 185]
            spots = [p for p in spots if self.in_pathing_grid(p)]
            theirs = await self.client.query_pathings([[nat, p] for p in spots])
            ours = await self.client.query_pathings([[self.workers.first.position, p] for p in spots])
            whole = await self.client.query_pathing(self.workers.first.position, nat) or 150.0
            good = [(abs(t - PROXY_DISTANCE) + 0.5 * max(0.0, t + o - 1.1 * whole), p)
                    for t, o, p in zip(theirs, ours, spots) if t > 25 and o > 0]
            return min(good, key=lambda g: g[0])[1] if good else nat.towards(self.start_location, PROXY_DISTANCE)

        async def forward_hatchery(self) -> None:
            nat = shared.get("natural")
            if not spec.hatch_at or nat is None or self.time < spec.hatch_at - 30:
                return
            mine = self.townhalls.closer_than(16, nat)
            if not self.hatch_done:
                w = self.units.find_by_tag(self.hatch_worker) if self.hatch_worker else None
                if w is None:
                    if self.workers:
                        self.hatch_worker = self.workers.random.tag
                    return
                if mine:
                    self.hatch_done = True
                    print(f"HATCHERY {self.time_formatted} {mine.first.distance_to(nat):.0f} from their natural", flush=True)
                elif self.can_afford(U.HATCHERY) and w.distance_to(nat) < 15:
                    taken = self.enemy_structures.closer_than(5, nat)
                    spot = nat if not taken else await self.find_placement(U.HATCHERY, nat.towards(self.start_location, 9), max_distance=9, placement_step=1)
                    if spot is not None:
                        w.build(U.HATCHERY, spot)
                elif w.distance_to(nat) > 6:
                    w.move(nat)
                return
            if spec.spines > 1 and mine and self.spines < spec.spines:
                near = self.workers.closer_than(20, mine.first)
                if mine.first.build_progress > 0.45 and near.amount < min(3, spec.spines - self.spines) and self.workers.amount > 8:
                    self.workers.tags_not_in(near.tags).closest_to(mine.first).move(mine.first.position)
            if self.spines < spec.spines and mine.ready and self.can_afford(U.SPINECRAWLER) and self.time > self.spine_at + 1:
                hall = mine.ready.first.position
                goal = self.enemy_structures.closest_to(hall).position if self.enemy_structures else self.enemy_start_locations[0]
                spot = await self.find_placement(U.SPINECRAWLER, hall.towards(goal, 6), max_distance=8, placement_step=1)
                near = self.workers.closer_than(20, hall) or (self.workers if spec.spines == 1 else None)
                if spot is not None and near:
                    near.closest_to(spot).build(U.SPINECRAWLER, spot)
                    self.spines, self.spine_at = self.spines + 1, self.time
                    print(f"SPINE {self.time_formatted} #{self.spines} at {spot}, {spot.distance_to(goal):.0f} from their closest building", flush=True)

        async def on_step(self, iteration: int) -> None:
            try:
                await self.play(iteration)
            except (AttributeError, KeyError, IndexError, TypeError, ValueError, AssertionError):
                shared["crashed"] = True       # we would "hold" that game
                raise

        async def play(self, iteration: int) -> None:
            if not self.townhalls:
                return
            if spec.proxy and self.proxy_spot is None:
                if shared.get("natural") is None or not self.workers:
                    return
                self.proxy_spot = await self.place_for_proxies()
            shared["army"] = sum(self.calculate_unit_value(u.type_id).minerals + self.calculate_unit_value(u.type_id).vespene
                                 for u in self.units.of_type(army_types) if u.type_id != U.ZERGLING) + 25 * self.units(U.ZERGLING).amount
            shared["army"] += 150 * self.structures(U.PHOTONCANNON).ready.amount
            shared["unspent"] = max(shared["unspent"], self.minerals)
            shared["economy"] = [self.workers.amount, self.townhalls.ready.amount,
                                 round(self.state.score.collected_minerals + self.state.score.collected_vespene)]
            await self.free_units()
            await self.stage()
            self.make_workers()
            self.send_builders()
            self.orbital()
            await self.follow_build()
            await self.forward_hatchery()
            await self.cannon_rush()
            await self.fast_cannon_rush()
            await self.cannons_inside()
            await self.block_natural()
            await self.bunker_rush()
            await self.make_supply()
            self.morph()
            self.make_units()
            self.upgrade()
            if iteration % 6 == 0:
                self.mine()
            if iteration % 20 == 0:
                await self.find_wall()
            self.attack_waves(iteration)
            if iteration % 56 == 0:
                if spec.proxy and self.proxy_worker:
                    b = self.units.find_by_tag(self.proxy_worker)
                    print("PROXY", self.proxy_spot, b and (b.position, b.orders), [x.position for x in self.structures(U.PYLON)], flush=True)
                print(f"RUSHER {self.time_formatted} step {self.done}/{len(spec.build)} minerals {self.minerals} supply"
                      f" {self.supply_used}/{self.supply_cap} workers {self.supply_workers} army {self.units.of_type(army_types).amount}"
                      f" buildings {[x.name for x in self.structures.of_type(production | {supply})]}", flush=True)

        def make_workers(self) -> None:
            if self.done < len(spec.build) and spec.build[self.done][0] - 8 < self.time < spec.build[self.done][0] + 15:
                cost = self.calculate_cost(U[spec.build[self.done][1]]).minerals
                if self.minerals < cost + 50 and cost >= 150:
                    return
            if self.supply_workers + self.already_pending(worker) >= spec.workers or self.supply_left < 1:
                return
            if spec.block and not self.hatch_done and 46 < self.time < 80:
                return                       # the pylon at our natural is next
            if spec.race == "Zerg":
                if self.larva and self.can_afford(U.DRONE):
                    self.larva.random.train(U.DRONE)
            else:
                for th in self.townhalls.ready.idle:
                    if self.can_afford(worker):
                        th.train(worker)

        def saving(self) -> bool:
            """The next building is due: its money is not spent on units."""
            if spec.hatch_at and not self.hatch_done and spec.hatch_at - 6 < self.time < spec.hatch_at + 25 and self.units(U.ZERGLING).amount >= 6:
                return True
            due = spec.build[self.done][0] if self.done < len(spec.build) else 9999
            if due > 30 and self.time > max(due, self.ordered_at) + 15:
                return False             # no room for it, or its builder died: units instead of saving for ever
            return self.time >= due - 3

        async def follow_build(self) -> None:
            if self.done and self.time - self.ordered_at > 15:
                names = [n for _, n in spec.build[:self.done]]
                last = U[names[-1]]
                if self.structures(last).amount < names.count(names[-1]) and last != U.HATCHERY:
                    self.done -= 1       # the builder never got there: order it again
            if self.done >= len(spec.build) or self.time < spec.build[self.done][0] - (12 if spec.proxy else 0):
                return
            t = U[spec.build[self.done][1]]
            away = spec.away(self.done)
            if away and spec.race == "Terran":
                self.proxy_worker = self.team.get(self.done)
            elif spec.proxy and self.proxy_worker is None:
                self.proxy_worker = self.workers.random.tag
            builder = self.units.find_by_tag(self.proxy_worker) if self.proxy_worker else None
            if away and builder is not None and builder.distance_to(self.proxy_spot) > 8 \
                    and self.time - self.ordered_at > 14:
                builder.move(self.proxy_spot)
            if not self.can_afford(t) or self.time < spec.build[self.done][0] or self.tech_requirement_progress(t) < 1:
                return
            home = self.start_location
            if t == U.STARPORTTECHLAB:
                port = self.structures(U.STARPORT).ready.idle
                if self.structures(t):
                    self.done, self.ordered_at = self.done + 1, self.time
                elif port:
                    port.first.build(t)
                return
            if spec.build[self.done][1] in gas_types:
                free = [g for g in self.vespene_geyser.closer_than(10, home) if not self.gas_buildings.closer_than(1, g)]
                w = self.select_build_worker(home)
                if free and w is not None:
                    w.build_gas(free[0])
                    self.done, self.ordered_at = self.done + 1, self.time
                return
            if t == townhalls[spec.race]:
                if await self.get_next_expansion() is not None:
                    await self.expand_now()
                    self.done, self.ordered_at = self.done + 1, self.time
                return
            if spec.race == "Protoss" and t != U.PYLON:
                powered = self.structures(U.PYLON).ready
                if not powered or (away and powered.closest_distance_to(self.proxy_spot) > 15):
                    return
            if t == U.PYLON:
                near = self.proxy_spot if away else home.towards(self.game_info.map_center, 7)
            elif spec.race == "Protoss":
                near = self.structures(U.PYLON).ready.closest_to(self.proxy_spot if away else home).position
            else:
                near = self.proxy_spot if away else home.towards(self.game_info.map_center, 9)
            spot = await self.room_for(t, near, max_distance=16, placement_step=2 if spec.race != "Terran" else 3,
                                       addon_place=t == U.STARPORT)
            w = builder if away and builder is not None else self.select_build_worker(spot or home)
            if spot is not None and w is not None and (not away or w.distance_to(spot) < 25):
                w.build(t, spot)
                self.done, self.ordered_at = self.done + 1, self.time

        async def room_for(self, t, near, **how):
            """A place for this building, but not where a starport needs its tech lab: once blocked, no banshee ever came."""
            labs = [p.position.offset((2.5, -0.5)) for p in self.structures(U.STARPORT)]
            for _ in range(8):
                spot = await self.find_placement(t, near, **how)
                if spot is None or all(spot.distance_to(p) > 3 for p in labs):
                    return spot
            return None

        async def make_supply(self) -> None:
            if self.supply_cap >= 200 or self.time < 25:
                return
            if spec.proxy and spec.race == "Protoss" and not self.structures(U.PYLON):
                return
            busy = self.structures.of_type(production).ready.amount + self.townhalls.ready.amount * 2
            if self.supply_left >= 2 + busy or self.already_pending(supply) >= (1 if self.time < 150 else 2) or not self.can_afford(supply):
                return
            if spec.race == "Zerg":
                if self.larva:
                    self.larva.random.train(U.OVERLORD)
            else:
                spot = await self.room_for(supply, self.start_location.towards(self.game_info.map_center, 6), max_distance=20)
                w = self.select_build_worker(spot) if spot is not None else None
                if w is not None:
                    w.build(supply, spot)

        def make_units(self) -> None:
            if spec.race == "Zerg" and self.structures(U.SPAWNINGPOOL).ready:
                if self.units(U.QUEEN).amount + self.already_pending(U.QUEEN) < spec.queens:
                    for th in self.townhalls.ready.idle:
                        if self.can_afford(U.QUEEN):
                            th.train(U.QUEEN)
                            break
                for q in self.units(U.QUEEN).idle:
                    if q.energy >= 25:
                        from sc2.ids.ability_id import AbilityId
                        q(AbilityId.EFFECT_INJECTLARVA, self.townhalls.ready.closest_to(q))
            if self.saving():
                return
            makers = list(self.larva) if spec.race == "Zerg" else list(self.structures.of_type(production).ready.idle)
            for m in makers:
                for name, cap in spec.units:
                    t = U[name]
                    if cap is not None and self.units(t).amount + self.already_pending(t) >= cap:
                        continue
                    if spec.race != "Zerg" and made_at.get(t) != m.type_id:
                        continue
                    if self.tech_requirement_progress(t) < 1 or not self.can_afford(t) or self.supply_left < 2:
                        continue
                    m.train(t)
                    break

        def morph(self) -> None:
            """Zerglings at home turn into banelings."""
            if not spec.banelings or not self.structures(U.BANELINGNEST).ready:
                return
            missing = spec.banelings - self.units(U.BANELING).amount - self.units(U.BANELINGCOCOON).amount
            for z in self.units(U.ZERGLING).tags_not_in(self.sent)[:max(0, missing)]:
                if self.minerals < 25 or self.vespene < 25:
                    break
                z(AbilityId.MORPHTOBANELING_BANELING)      # z.train(U.BANELING) does nothing in the 4.10 client
                self.minerals -= 25
                self.vespene -= 25

        async def stage(self) -> None:
            if not spec.staged or self.time < self.next_staged or not shared["halls"]:
                return
            self.next_staged += 20
            base = shared["halls"][self.staged % len(shared["halls"])]
            self.staged += 1
            line = self.mineral_field.closer_than(10, base).center
            spots = [base.towards_with_random_angle(line, -k) for k in (9, 10, 11, 8, 7) for _ in range(6)]
            spots = [p for p in spots if self.in_pathing_grid(p)]
            if spots:
                await self.client.debug_create_unit([[U.BANELING, spec.staged, spots[0], self.player_id]])

        async def free_units(self) -> None:
            """--bonus: every new unit brings a share of another one of its kind."""
            for u in self.units.of_type(army_types).tags_not_in(self.met) if bonus else ():
                self.met.add(u.tag)
                if self.gifts.get(u.type_id, 0):
                    self.gifts[u.type_id] -= 1
                    continue
                self.owed += bonus
                if self.owed >= 1:
                    self.owed -= 1
                    self.gifts[u.type_id] = self.gifts.get(u.type_id, 0) + 1
                    await self.client.debug_create_unit([[u.type_id, 1, u.position, self.player_id]])

        def upgrade(self) -> None:
            if spec.upgrade and not self.already_pending_upgrade(UpgradeId[spec.upgrade]):
                self.research(UpgradeId[spec.upgrade])

        def mine(self) -> None:
            on_gas = spec.gas if self.time < spec.gas_until else 0
            for g in self.gas_buildings.ready:
                here = self.workers.filter(lambda w: w.order_target == g.tag or (w.is_carrying_vespene and w.distance_to(g) < 9))
                if here.amount < on_gas:
                    free = self.workers.filter(lambda w: w.is_gathering and not w.is_carrying_vespene and w not in here)
                    if free:
                        free.closest_to(g).gather(g)
                elif here.amount > on_gas:
                    here.random.gather(self.mineral_field.closest_to(self.townhalls.first))
            for w in self.workers.idle:
                if w.tag == self.proxy_worker and self.done < len(spec.build) or w.tag in self.fighters | self.decoys | {self.hatch_worker} \
                        or w.tag in [tag for i, tag in self.team.items() if i >= self.done]:
                    continue
                w.gather(self.mineral_field.closest_to(self.townhalls.ready.closest_to(w) if self.townhalls.ready else w))

        def roll(self, u) -> bool:
            """A baneling goes where it hits the most probes and zealots."""
            near = self.enemy_units.filter(lambda e: not e.is_flying and e.distance_to(u) < 11)
            if not near:
                return False
            best = max(near, key=lambda e: sum(2 if x.is_light else 1 for x in near.closer_than(2.2, e)) - 0.35 * e.distance_to(u))
            if best.distance_to(u) < 1.4:
                u(AbilityId.EXPLODE_EXPLODE)
            elif best.distance_to(u) < 3:
                u.attack(best)
            else:
                u.move(best.position)
            return True

        def fly_oracle(self, u) -> None:
            """Kills probes in our main while there is energy, leaves when its shield is gone and comes back with 50 energy."""
            home, main = self.proxy_spot or self.start_location, self.enemy_start_locations[0]
            beam = u.has_buff(BuffId.ORACLEWEAPON)
            if u.shield < 5 and u.health < 0.7 * u.health_max or u.energy < (3 if beam else 25):
                self.resting.add(u.tag)
            elif u.energy >= 50 and u.shield > 0.8 * u.shield_max:
                self.resting.discard(u.tag)
            if u.tag in self.resting:
                if u.distance_to(home) > 5:
                    u.move(home)
                return
            probes = self.enemy_units.of_type({U.PROBE}).closer_than(10, u)
            line = main.towards(self.mineral_field.closer_than(10, main).center, 5)
            if not probes:
                if u.distance_to(line) > 2:
                    u.move(line)
            elif beam:
                if u.weapon_cooldown <= 0 or u.is_idle or u.is_moving:
                    u.attack(probes.closest_to(u))
            elif probes.closest_distance_to(u) < 5 and u.energy >= 28:
                u(AbilityId.BEHAVIOR_PULSARBEAMON)
            else:
                u.move(probes.closest_to(u).position)

        def jump(self, u) -> bool:
            """A battlecruiser jumps into the mineral line of our main, and home again when it is nearly dead."""
            home, main = self.start_location, self.enemy_start_locations[0]
            line = main.towards(self.mineral_field.closer_than(10, main).center, 5)
            ready = self.time - self.jumped.get(u.tag, -99.0) > 71
            to = None
            if u.health < 0.3 * u.health_max:
                if u.distance_to(home) > 30:
                    to = home
                else:
                    for w in self.workers.closest_n_units(u, 4):
                        w.repair(u)
            elif u.distance_to(line) < 25:
                return False
            elif u.health > 0.9 * u.health_max:
                to = line
            if to is not None and ready:
                u(AbilityId.EFFECT_TACTICALJUMP, to)
                self.jumped[u.tag] = self.time
            return True

        async def find_wall(self) -> None:
            """Is our natural closed completely (bot/gate.py)? Units with an attack order then stand behind the closest cliff for
            good. A human goes to the wall and takes it down: everyone on the first building of it."""
            self.wall, self.closed = None, False
            ours = self.units.of_type(army_types).filter(lambda u: u.tag in self.sent and not u.is_flying)
            base = shared.get("natural")
            if not ours or base is None or shared.get("gate") is None:
                return
            first = ours.closest_to(shared["gate"])

            def ring(center, radius: float) -> list:
                return [center + Point2((radius * math.cos(k * math.pi / 4), radius * math.sin(k * math.pi / 4))) for k in range(8)]

            self.closed = not any(await self.client.query_pathings([[first, p] for p in ring(base, 4.5)]))
            parts = self.enemy_structures.of_type({U.PYLON, U.GATEWAY, U.WARPGATE}).closer_than(10, shared["gate"])
            spots = [(b, p) for b in parts for p in ring(b.position, b.footprint_radius + 0.9)]
            if self.closed and spots:
                ways = await self.client.query_pathings([[first, p] for _, p in spots])
                self.wall = min(((d, b.tag, b) for d, (b, _) in zip(ways, spots) if d > 0), default=(0, 0, None))[2]

        def crafty_workers(self) -> None:
            """All their workers at once, the way a person does it. They meet at our natural and walk through each other onto one of our
            mineral patches. From there everybody hits the weakest probe in reach, and hurt ones walk home through the crowd."""
            main, gang = self.enemy_start_locations[0], self.workers.tags_in(self.fighters)
            meet, ours = shared.get("natural"), self.mineral_field.closer_than(10, main)
            if not gang or meet is None or not ours:
                return
            if not self.together:
                self.together = gang.closer_than(5, meet).amount >= 0.9 * gang.amount or self.time > 75
                for w in gang.further_than(2, meet):
                    w.move(meet)
                return
            patch, home = ours.closest_to(ours.center), self.mineral_field.closest_to(self.start_location)
            self.strike = self.strike or gang.closer_than(2.5, patch).amount >= 0.7 * gang.amount
            probes = self.enemy_units.filter(lambda e: not e.is_flying)
            for w in gang:
                close = probes.closer_than(3, w)
                left = w.health + w.shield
                if self.strike and left <= 10 and close:
                    self.hurt.add(w.tag)
                elif left > 0.8 * (w.health_max + w.shield_max):
                    self.hurt.discard(w.tag)
                if w.tag in self.hurt:
                    if w.order_target != home.tag and w.distance_to(home) > 12:
                        w.gather(home)
                    continue
                if not self.strike and not (close and w.distance_to(patch) < 6):
                    if w.order_target != patch.tag:
                        w.gather(patch)
                    continue
                reach = [e for e in close if w.distance_to(e) - w.radius - e.radius < 0.25]
                if reach and w.weapon_cooldown > 6:
                    continue
                targets = reach or probes.closer_than(14, w) or self.enemy_structures.closer_than(14, w)
                if not targets:
                    w.attack(main)
                    continue
                aim = min(targets, key=lambda e: e.health + e.shield if reach else e.distance_to(w))
                if w.order_target != aim.tag:
                    w.attack(aim)

        def attack_waves(self, iteration: int) -> None:
            army = self.units.of_type(army_types)
            if spec.hidden:
                army = army.of_type(U[spec.hidden])
                lab = self.structures(U.STARPORTTECHLAB).ready.idle
                if (spec.hidden == "BANSHEE" and lab and not self.already_pending_upgrade(UpgradeId.BANSHEECLOAK)
                        and self.can_afford(UpgradeId.BANSHEECLOAK)):
                    lab.first.research(UpgradeId.BANSHEECLOAK)
                for b in army.of_type(U.BANSHEE):
                    if self.enemy_units.closer_than(12, b) and b.energy >= 25 and not b.is_cloaked and self.already_pending_upgrade(UpgradeId.BANSHEECLOAK) == 1:
                        b(AbilityId.BEHAVIOR_CLOAKON_BANSHEE)
            waiting = army.tags_not_in(self.sent)
            if spec.drones_at and self.time >= spec.drones_at and not self.fighters:
                self.fighters = self.workers.take(spec.drones).tags
                shared["first_wave_at"] = round(self.time)
            need = spec.wave if self.sent else spec.first_wave
            armed = not spec.banelings or bool(self.sent) or army(U.BANELING).amount >= 0.7 * spec.banelings
            if waiting.amount >= need and armed:
                if shared["first_wave_at"] is None:
                    shared["first_wave_at"] = round(self.time)
                    if spec.drones:
                        self.fighters = {w.tag for w in self.workers.tags_not_in({self.hatch_worker}).take(spec.drones)}
                self.sent |= waiting.tags
            if spec.crafty:
                self.crafty_workers()
            if iteration % 5:
                return
            bases = self.enemy_structures.of_type({U.NEXUS})
            main = self.enemy_start_locations[0]
            for u in army.tags_in(self.sent) + ([] if spec.crafty else self.workers.tags_in(self.fighters)):
                if u.type_id == U.ORACLE:
                    self.fly_oracle(u)
                    continue
                if u.type_id == U.BATTLECRUISER and self.jump(u) or u.type_id == U.BANELING and self.roll(u):
                    continue
                if u.type_id == U.VOIDRAY and self.enemy_units.of_type({U.STALKER}).closer_than(6.5, u):
                    u(AbilityId.EFFECT_VOIDRAYPRISMATICALIGNMENT)
                if spec.hunt_workers:
                    probes = self.enemy_units.of_type({U.PROBE}).closer_than(14, u)
                    fighters = self.enemy_units.exclude_type({U.PROBE}).closer_than(2, u)
                    if fighters or probes:
                        if u.weapon_cooldown <= 0 and not u.is_attacking or u.is_idle:
                            u.attack((fighters or probes).closest_to(u))
                    elif u.distance_to(main) > 8:
                        u.move(main)
                    else:
                        u.attack(main)
                    continue
                if self.closed and not u.is_flying:
                    biting = self.enemy_units.filter(lambda e: not e.is_flying and u.target_in_range(e, 0.3))
                    aim = biting.closest_to(u) if biting else self.wall
                    if aim is None:
                        u.move(shared["gate"])
                    elif u.order_target != aim.tag:
                        u.attack(aim)
                    continue
                close = self.enemy_units.filter(lambda e: not e.is_flying and e.distance_to(u) < 9)
                if close:
                    if u.type_id == U.HELLION:
                        probes = close.of_type({U.PROBE})
                        if u.weapon_cooldown > 5:
                            u.move((probes or close).closest_to(u).position)
                        else:
                            u.attack((probes or close).closest_to(u))
                    elif u.is_idle or u.is_moving:
                        u.attack(close.closest_to(u).position)
                    continue
                target = bases.closest_to(u).position if bases else main
                if u.is_idle or iteration % 40 == 0:
                    u.attack(target if u.distance_to(target) > 4 else (self.enemy_structures.closest_to(u).position
                                                                       if self.enemy_structures else main))
            for u in waiting.idle:
                gather = self.proxy_spot or self.start_location.towards(self.game_info.map_center, 14)
                if spec.inside and u.distance_to(shared["corner"]) < 40:
                    gather = shared["corner"]
                if u.distance_to(gather) > 8 and u.tag not in self.sent:
                    u.attack(Point2(gather))

    class Reporter(BulwarkBot):
        lines: list = []
        final: dict = {}
        next_line = 120.0

        def _prepare_start(self, *args, **kwargs) -> None:
            super()._prepare_start(*args, **kwargs)
            if hide_race:
                self.enemy_race = Race.Random  # python-sc2 replaces it once it sees something of theirs

        async def on_start(self) -> None:
            await super().on_start()
            natural = self.natural or self.start_location
            shared["natural"] = natural
            gate = getattr(self, "gate", None)        # older versions have none
            shared["gate"] = Point2(gate.plan.narrow.middle) if gate is not None and gate.plan else None
            ground, ramp = main_ground(self.game_info.placement_grid.data_numpy == 1, tuple(self.start_location)), self.main_base_ramp.top_center
            roomy = [Point2(c) for c in ground if all((c[0] + dx, c[1] + dy) in ground for dx in (-3, 0, 3) for dy in (-3, 0, 3))]
            shared["corner"] = max(roomy, key=lambda p: min(p.distance_to(self.start_location), p.distance_to(ramp)), default=None)

        async def on_step(self, iteration: int) -> None:
            await super().on_step(iteration)
            army = self.army.units()
            shared["halls"] = [h.position for h in self.townhalls.ready]
            now = {"t": round(self.time), "probes": self.workers.amount, "probes_lost": self.probes_lost,
                   "army": round(self.army.value(army)), "units": army.amount, "theirs": round(shared["army"]),
                   "nexus": self.townhalls.ready.amount, "gates": round(self.macro.count(U.GATEWAY)), "bank": [self.minerals, self.vespene],
                   "their_probes_bases_income": shared["economy"],
                   "collected": round(self.state.score.collected_minerals + self.state.score.collected_vespene),
                   "read": self.scouting.read.summary()}
            Reporter.final = now
            now["step_ms"] = [round(x, 1) for x in self.step_time[1:3]] if iteration > 5 else None
            if self.time >= self.next_line:
                self.next_line += 15
                Reporter.lines.append(now)
                print("LINE", json.dumps(now), flush=True)
            if self.time >= limit or self.workers.amount <= 3:
                await leave_quietly(self.client)
            elif self.time >= self.next_fight:
                self.next_fight = self.time + 1.0
                self.log_fight(army)

        next_fight = 0.0

        def log_fight(self, army) -> None:
            """One line per second while enemies are at our bases: who is there, how healthy, how many probes fight."""
            foes = self.enemy_units.exclude_type({U.OVERLORD, U.OVERSEER, U.DRONE, U.SCV, U.PROBE})
            foes = foes.filter(lambda e: self.townhalls and self.townhalls.closest_distance_to(e) < 30)
            if not foes:
                return
            hold = self.early.middle or self.natural or self.start_location
            ours = " ".join(f"{u.type_id.name[:3]}{round(u.health + u.shield)}@{u.position.x:.0f},{u.position.y:.0f}" for u in army)
            print(f"FIGHT {self.time_formatted} foes {foes.amount} (at the gap {foes.closer_than(7, hold).amount}, main"
                  f" {foes.closer_than(14, self.start_location).amount}) probes {self.workers.amount}, fighting"
                  f" {len(self.army.worker_defenders)} | {ours}", flush=True)

    async def leave_quietly(client) -> None:
        try:
            await client.leave()
        except Exception:
            pass  # the other client closed first

    try:
        run_game(maps.get(map_name), [Bot(Race.Protoss, Reporter()), Bot(Race[spec.race], Rusher())], realtime=False,
                 random_seed=seed, game_time_limit=limit + 20, save_replay_as=replay)
    except AssertionError:
        pass  # python-sc2 sometimes misses one side's result when we leave; ours is in Reporter.final
    f = Reporter.final
    held = f["nexus"] >= 1 and f["probes"] >= 20 and f["army"] >= 0.7 * f["theirs"]
    return {"rush": rush_name, "map": map_name, "seed": seed, "held": held, "attack_at": shared["first_wave_at"],
            "no_attack": spec.attacks and shared["first_wave_at"] is None, "crashed": shared["crashed"],
            "unspent": shared["unspent"], **f,
            "errors": 0, "lines": Reporter.lines}


# -------------------------------------------------------------------- batches --
def batch(args) -> None:
    rushes = [name for name, r in RUSHES.items() if not r.staged] if args.rushes == ["all"] else args.rushes
    maps = LADDER_MAPS if args.maps == ["ladder"] else args.maps
    out = Path(args.out).resolve()
    logs = out.with_suffix("")
    logs.mkdir(parents=True, exist_ok=True)

    def one(job) -> None:
        seed, rush, map_name = job
        name = f"{rush}-{map_name}-{seed}"
        cmd = [sys.executable, str(Path(__file__).resolve()), "--one", rush, map_name, str(seed), "--bot-dir", args.bot_dir,
               "--time-limit", str(args.time_limit), "--replay", str(logs / f"{name}.SC2Replay"),
               "--bonus", str(args.bonus), *(["--hide-race"] if args.hide_race else [])]
        with open(logs / f"{name}.log", "w") as log:
            try:
                subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, env=dict(os.environ, PYTHONHASHSEED="0"), cwd=args.bot_dir, timeout=900)
            except subprocess.TimeoutExpired:
                pass
        rows = [line[7:] for line in (logs / f"{name}.log").read_text().splitlines() if line.startswith("RESULT ")]
        if not rows:
            print(f"{name}: no result, see its log", flush=True)
            return
        with open(out, "a") as f:
            f.write(rows[-1] + "\n")
        r = json.loads(rows[-1])
        how = "CRASHED" if r["crashed"] else "LOST" if not r["held"] else "NO ATTACK" if r["no_attack"] else "held"
        print(f"{how}  {name}  {r['t']}s probes {r['probes']}"
              f" (lost {r['probes_lost']}) army {r['army']} vs {r['theirs']}, they left up to {r['unspent']} unspent,"
              f" read {r['read']}", flush=True)

    with ThreadPoolExecutor(args.parallel) as pool:
        list(pool.map(one, itertools.product(args.seeds, rushes, maps)))


def summary(paths: list[str]) -> None:
    tables = [{(r["rush"], r["map"], r["seed"]): r for r in map(json.loads, Path(p).read_text().splitlines())} for p in paths]
    common = set(tables[0]).intersection(*tables[1:])
    fake = {k for k in common if any(t[k].get("no_attack") or t[k].get("crashed") for t in tables)}
    common -= fake
    print(f"{len(common)} games in all files. Held / probes lost / our army minus theirs at the end"
          + (f". Left out, because the opponent never attacked or crashed: {', '.join('-'.join(map(str, k)) for k in sorted(fake))}" if fake else ""))
    for rush in [r for r in RUSHES if any(k[0] == r for k in common)] + ["all"]:
        keys = [k for k in common if rush in (k[0], "all")]
        cells = []
        for t in tables:
            rows = [t[k] for k in keys]
            n = len(rows)
            cells.append(f"{sum(r['held'] for r in rows):>3}/{n:<3} {sum(r['probes_lost'] for r in rows) / n:>5.1f}"
                         f" {sum(r['army'] - r['theirs'] for r in rows) / n:>6.0f}")
        print(f"  {rush:<10} " + "   |   ".join(cells))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rushes", nargs="+", default=["all"], choices=["all", *RUSHES])
    ap.add_argument("--maps", nargs="+", default=["ladder"], help="map names, or 'ladder' for the season's 7")
    ap.add_argument("--seeds", nargs="+", type=int, default=[1])
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--time-limit", type=int, default=390)
    ap.add_argument("--bot-dir", default=str(ROOT), help="folder with the Bulwark version to test")
    ap.add_argument("--hide-race", action="store_true", help="their race is unknown at the start, as against a Random player")
    ap.add_argument("--bonus", type=float, default=0.0, help="free units for every one the attacker makes")
    ap.add_argument("--out", default="replays/rush.jsonl")
    ap.add_argument("--summary", nargs="+", metavar="FILE")
    ap.add_argument("--one", nargs=3, metavar=("RUSH", "MAP", "SEED"), help="play a single game in this process")
    ap.add_argument("--replay")
    args = ap.parse_args()
    if args.summary:
        summary(args.summary)
    elif args.one:
        import logging
        logging.basicConfig(level=logging.INFO, format="%(message)s")
        print("RESULT " + json.dumps(play(args.one[0], args.one[1], int(args.one[2]), args.time_limit, args.bot_dir, args.replay,
                                          args.hide_race, args.bonus)))
    else:
        batch(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
