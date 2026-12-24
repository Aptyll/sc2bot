"""Turn what our scouts have seen into a read of the opponent's plan.

Pure logic (no game connection), so it is unit tested. Inputs come from
bot/scouting.py, which fills an EnemySnapshot from the probe scout,
hallucinated phoenixes and anything else that has seen enemy units.

The rules are deliberately simple and readable. Each signal carries a reason
string so a replay review can tell *why* the bot reacted.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from enum import Enum

from sc2.ids.unit_typeid import UnitTypeId as U

from bot import config


class Signal(Enum):
    PROXY = "proxy"                    # production built near our bases / missing from their main
    EARLY_POOL = "early_pool"          # 12-pool style zergling rush
    ONE_BASE = "one_base"              # no expansion by the time one is normal: all-in likely
    TIMING_ATTACK = "timing_attack"    # heavy production for the number of bases
    AIR = "air"                        # air tech or air units
    CLOAK = "cloak"                    # dark templar, banshee, lurker, widow mines...
    BANELINGS = "banelings"
    GREEDY = "greedy"                  # fast third base: we can be greedy too
    WORKER_RUSH = "worker_rush"


PRODUCTION = {U.GATEWAY, U.WARPGATE, U.BARRACKS, U.FACTORY, U.STARPORT, U.STARGATE, U.ROBOTICSFACILITY}
TOWNHALLS = {
    U.NEXUS, U.COMMANDCENTER, U.ORBITALCOMMAND, U.PLANETARYFORTRESS, U.COMMANDCENTERFLYING,
    U.HATCHERY, U.LAIR, U.HIVE,
}
# Terran buildings in the air.
LIFTED = {U.COMMANDCENTERFLYING, U.ORBITALCOMMANDFLYING, U.BARRACKSFLYING, U.FACTORYFLYING, U.STARPORTFLYING}
AIR_TECH = {U.STARGATE, U.SPIRE, U.GREATERSPIRE, U.FLEETBEACON, U.FUSIONCORE}
AIR_UNITS = {
    U.ORACLE, U.VOIDRAY, U.PHOENIX, U.CARRIER, U.TEMPEST, U.MOTHERSHIP,
    U.MUTALISK, U.CORRUPTOR, U.BROODLORD,
    U.BANSHEE, U.BATTLECRUISER, U.LIBERATOR, U.LIBERATORAG, U.VIKINGFIGHTER,
}
CLOAK_TECH = {U.DARKSHRINE, U.LURKERDENMP, U.GHOSTACADEMY}
CLOAK_UNITS = {
    U.DARKTEMPLAR, U.LURKERMP, U.LURKERMPBURROWED, U.BANSHEE,
    U.WIDOWMINE, U.WIDOWMINEBURROWED, U.GHOST, U.OBSERVER,
}
WORKERS = {U.PROBE, U.SCV, U.DRONE}


@dataclass
class EnemySnapshot:
    race: str                                  # "Zerg", "Terran", "Protoss" or "Unknown"
    time: float                                # game seconds
    structures: Counter = field(default_factory=Counter)   # known, still alive
    units: Counter = field(default_factory=Counter)        # seen recently
    first_seen: dict = field(default_factory=dict)         # type -> first time seen
    started: dict = field(default_factory=dict)            # building type -> latest time it can have been started
    bases: int = 0
    seen_main: bool = False                    # have we had eyes on their main yet
    natural_seen_at: float = -1.0              # last time we had eyes on their natural
    structures_near_us: Counter = field(default_factory=Counter)
    workers_near_us: int = 0
    remembered: set = field(default_factory=set)  # signals read earlier in the game that still apply


@dataclass
class Response:
    """What the rest of the bot should change because of the read."""
    extra_cannons_natural: int = 0
    extra_batteries_natural: int = 0
    extra_cannons_per_base: int = 0
    need_detection: bool = False
    hold_expansion: bool = False               # don't take the next base yet
    expand_earlier: bool = False
    extra_gateways: int = 0
    pull_workers: bool = False
    rushed: bool = False                       # units are coming before our first stalker: gateways before anything else
    mix: dict = field(default_factory=lambda: dict(config.DEFAULT_MIX))


@dataclass
class BuildRead:
    signals: set = field(default_factory=set)
    reasons: list = field(default_factory=list)
    response: Response = field(default_factory=Response)

    def has(self, signal: Signal) -> bool:
        return signal in self.signals

    def summary(self) -> str:
        if not self.signals:
            return "standard"
        return ", ".join(sorted(s.value for s in self.signals))


def _first(snapshot: EnemySnapshot, kinds: set) -> float | None:
    times = [snapshot.first_seen[k] for k in kinds if k in snapshot.first_seen]
    return min(times) if times else None


def _count(counter: Counter, kinds: set) -> int:
    return sum(counter.get(k, 0) for k in kinds)


def read_build(s: EnemySnapshot) -> BuildRead:
    r = BuildRead()

    def add(sig: Signal, why: str) -> None:
        if sig not in r.signals:
            r.signals.add(sig)
            r.reasons.append(f"{sig.value}: {why}")

    # --- proxies and worker rushes -------------------------------------------------
    proxied = _count(s.structures_near_us, PRODUCTION | {U.PYLON, U.PHOTONCANNON, U.BUNKER, U.HATCHERY})
    if proxied and s.time < 300:  # later on, "near us" is more likely just their far-away base
        add(Signal.PROXY, f"{proxied} enemy structure(s) near our bases")
    elif (
        s.seen_main
        and s.race in ("Terran", "Protoss")
        and 100 <= s.time <= 210
        and _count(s.structures, PRODUCTION) == 0
    ):
        add(Signal.PROXY, "their main has no production at %ds" % s.time)

    if s.workers_near_us >= 5 and s.time < 240:
        add(Signal.WORKER_RUSH, f"{s.workers_near_us} enemy workers in our base")

    # --- zerg early pool / lings -----------------------------------------------------
    # When the pool was started, not when we saw it: our scout arrives at ~1:25, after an early pool has finished.
    # A normal one starts at ~0:50 and its first zerglings are out just before 2:00.
    pool = s.started.get(U.SPAWNINGPOOL)
    lings = s.units.get(U.ZERGLING, 0)
    if s.race == "Zerg" and s.time <= config.EARLY_POOL_UNTIL:  # over by then: a normal game again
        if pool is not None and (pool < 35 or (pool < 42 and s.bases <= 1)):
            add(Signal.EARLY_POOL, "spawning pool started by %ds" % pool)
        if lings >= 2 and s.time < 110:
            add(Signal.EARLY_POOL, f"{lings} zerglings before 1:50")
        if lings >= 6 and s.time < 180:
            add(Signal.EARLY_POOL, f"{lings} zerglings before 3:00")

    # --- one base --------------------------------------------------------------------
    # Only trust "no expansion" if we looked at their natural after the usual expand time.
    # A normal one goes down between 0:50 and 1:30 with every race.
    if s.seen_main and s.time >= config.ONE_BASE_FROM and s.bases <= 1 and s.natural_seen_at >= config.ONE_BASE_FROM - 10:
        add(Signal.ONE_BASE, "still on one base at %ds" % s.time)

    # --- heavy production for the economy ---------------------------------------------
    gates = s.structures.get(U.GATEWAY, 0) + s.structures.get(U.WARPGATE, 0)
    rax = s.structures.get(U.BARRACKS, 0)
    roach = s.first_seen.get(U.ROACHWARREN)
    if gates >= 4 and s.time < 330 and s.bases <= 2:
        add(Signal.TIMING_ATTACK, f"{gates} gateways before 5:30")
    if rax >= 3 and s.time < 300 and s.bases <= 2:
        add(Signal.TIMING_ATTACK, f"{rax} barracks before 5:00")
    if roach is not None and roach < 240 and s.bases <= 2:
        add(Signal.TIMING_ATTACK, "roach warren at %ds" % roach)

    # --- tech ------------------------------------------------------------------------
    air = _count(s.structures, AIR_TECH) + _count(s.units, AIR_UNITS)
    if air:
        add(Signal.AIR, "air tech or units seen")
    cloak = _count(s.structures, CLOAK_TECH) + _count(s.units, CLOAK_UNITS - {U.OBSERVER})
    if cloak:
        add(Signal.CLOAK, "cloak tech or units seen")
    if s.structures.get(U.BANELINGNEST, 0) or s.units.get(U.BANELING, 0):
        add(Signal.BANELINGS, "baneling nest or banelings seen")

    # --- greed -----------------------------------------------------------------------
    if s.bases >= 3 and s.time < 270:
        add(Signal.GREEDY, f"{s.bases} bases at {s.time:.0f}s")

    for sig in s.remembered:
        if sig is Signal.EARLY_POOL and s.time > config.EARLY_POOL_UNTIL:
            continue
        add(sig, "read earlier")
    _respond(r, s.time)
    return r


def _respond(r: BuildRead, time: float) -> None:
    resp = r.response
    mix = resp.mix
    danger_early = r.has(Signal.PROXY) or r.has(Signal.EARLY_POOL) or r.has(Signal.ONE_BASE)

    if danger_early:
        resp.extra_batteries_natural += 1
        resp.extra_cannons_natural += 1
        resp.extra_gateways += 1
    # Only a rush that can kill a fresh nexus delays the natural; a one-base read just adds defense.
    if r.has(Signal.PROXY) or r.has(Signal.EARLY_POOL):
        resp.hold_expansion = True
    if r.has(Signal.EARLY_POOL):
        resp.rushed = True
    if r.has(Signal.WORKER_RUSH):
        resp.pull_workers = True
        resp.hold_expansion = True
    if r.has(Signal.TIMING_ATTACK):
        resp.extra_batteries_natural += 2
        resp.extra_cannons_natural += 1
        resp.extra_gateways += 2
    if r.has(Signal.EARLY_POOL) and time < 300:  # the read is remembered all game, the lings are not
        # Zealots behind batteries hold lings better than stalkers.
        mix.update({"zealot": 0.55, "stalker": 0.35, "sentry": 0.10})
    if r.has(Signal.BANELINGS):
        mix.update({"zealot": 0.10, "stalker": 0.82, "sentry": 0.08})
    if r.has(Signal.AIR):
        mix.update({"stalker": 0.85, "zealot": 0.05, "sentry": 0.10})
        resp.extra_cannons_per_base += 1
    if r.has(Signal.CLOAK):
        resp.need_detection = True
        resp.extra_cannons_per_base = max(resp.extra_cannons_per_base, 1)
    if r.has(Signal.GREEDY) and not danger_early:
        resp.expand_earlier = True

    total = sum(mix.values())
    for k in mix:
        mix[k] = mix[k] / total
