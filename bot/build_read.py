"""Turn what our scouts have seen into a read of the opponent's plan.

Pure logic (no game connection), so it is unit tested. Inputs come from
bot/scouting.py, which fills an EnemySnapshot from the probe scout,
hallucinated phoenixes and anything else that has seen enemy units.

The rules are deliberately simple and readable. Each signal carries a reason
string so a replay review can tell *why* the bot reacted.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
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
    LING_FLOOD = "ling_flood"          # every larva becomes a zergling: 20-30 of them from about 3:35
    CANNONS = "cannon_rush"            # a Protoss forge before anything else, or a cannon next to us
    BUNKER = "bunker"                  # a Bunker next to us, but their barracks stands at home: our second base goes on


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
if config.EARLY_DETECTION:
    # Banshees come from it: on the ladder the first one was out 75 to 86 s later. A robotics facility and an observer
    # take 67 s, so waiting for the banshee itself is too late.
    CLOAK_TECH.add(U.STARPORTTECHLAB)
CLOAK_UNITS = {
    U.DARKTEMPLAR, U.LURKERMP, U.LURKERMPBURROWED, U.BANSHEE,
    U.WIDOWMINE, U.WIDOWMINEBURROWED, U.GHOST, U.OBSERVER,
}
STARPORT_BUILD_TIME = 35
ROACH_AFTER_WARREN = 58                        # seconds from the start of a warren to the first roach
WORKERS = {U.PROBE, U.SCV, U.DRONE}
GAS = {U.REFINERY, U.REFINERYRICH, U.ASSIMILATOR, U.ASSIMILATORRICH, U.EXTRACTOR, U.EXTRACTORRICH}


@dataclass
class EnemySnapshot:
    race: str                                  # "Zerg", "Terran", "Protoss" or "Unknown"
    time: float                                # game seconds
    structures: Counter = field(default_factory=Counter)   # known, still alive
    units: Counter = field(default_factory=Counter)        # seen recently
    first_seen: dict = field(default_factory=dict)         # type -> first time seen
    started: dict = field(default_factory=dict)            # building type -> latest time it can have been started
    starts: list = field(default_factory=list)             # (building type, latest time it can have been started), one per building
    bases: int = 0
    seen_main: bool = False                    # have we had eyes on their main yet
    natural_seen_at: float = -1.0              # last time we had eyes on their natural
    structures_near_us: Counter = field(default_factory=Counter)  # and production hidden anywhere away from their bases
    workers_near_us: int = 0
    workers_away: int = 0                      # enemy workers seen just now, together and far from their own bases
    main_share_since: Callable[[float], float] = lambda t: 0.0  # share of their main's ground in view at time t or later
    lings_away: int = 0                        # zerglings seen in the last seconds, far from their own bases
    searched_our_half: bool = False            # a probe walked the ground near our natural and found no hidden buildings
    pool_excused: bool = False                 # harmless_pool() was true since the last time we saw zerglings coming
    pool_over: bool = False                    # the zerglings of their early pool are beaten (bot/rush.py)
    flood_until: float = -1.0                  # a flood from three bases was read a moment ago: it counts until then
    remembered: set = field(default_factory=set)  # signals read earlier in the game that still apply


@dataclass
class Response:
    """What the rest of the bot should change because of the read."""
    extra_cannons_natural: int = 0
    extra_batteries_natural: int = 0
    extra_cannons_per_base: int = 0
    need_detection: bool = False
    hold_expansion: bool = False               # don't take the next base yet
    hold_natural: bool = False                 # not even the first one
    drop_natural: bool = False                 # cancel it if it has just been started: 300 minerals back
    expand_earlier: bool = False
    extra_gateways: int = 0
    gates_first: bool = False                  # two early gateways and no second base: ours waits (bot/two_gates.py)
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


def flood_size(time: float, warren: bool = False, sizes: tuple = config.FLOOD_SIZES) -> int:
    """This many zerglings at this time are a flood. A normal game has 2 to 6 by 3:15 (research/early-scouting.md).

    With a roach warren the larvae after them become roaches, and zealots are the wrong answer to those.
    """
    for until, count in sizes:
        if time < until:
            return max(count, config.FLOOD_SIZE_WITH_WARREN) if warren else count
    return 999


def flood_from_three(s: EnemySnapshot) -> str | None:
    """Why we think that a Zerg with three or more bases floods us with zerglings right now, or None.

    No bot on the ladder does that, people do (research/human-zergs.md). Eight of them on their way say nothing here: in 25 recorded
    games they ran around between 3:15 and 5:00, and a flood followed in 6."""
    if not config.FLOOD_THIRD or s.race != "Zerg" or s.bases < 3 or s.time < config.FLOOD_THIRD_FROM:
        return None
    warren = U.ROACHWARREN in s.structures
    lings = s.units.get(U.ZERGLING, 0)
    if lings >= flood_size(s.time, warren, config.FLOOD_SIZES_THIRD):
        return f"{lings} zerglings at {s.time:.0f}s from {s.bases} bases"
    return None


def production_at_home(s: EnemySnapshot) -> int:
    """Production buildings known at their own bases. Hidden ones must not make their main look normal."""
    return _count(s.structures, PRODUCTION) - _count(s.structures_near_us, PRODUCTION)


def looks_empty(s: EnemySnapshot) -> bool:
    """One production building at most, no gas and no second base: the money we don't see went somewhere."""
    return (s.race != "Zerg" and s.bases <= 1 and production_at_home(s) <= 1
            and _count(s.structures, GAS) == 0)


def money_in_a_bunker(s: EnemySnapshot) -> bool:
    """One barracks at home, and a Bunker of theirs seen somewhere: that is where the money went, no barracks is hidden."""
    return config.BUNKER_WATCH and U.BUNKER in s.first_seen and production_at_home(s) >= 1


def lone_bunker(s: EnemySnapshot) -> bool:
    """A Bunker beside us with their barracks at home: one Marine every 18 seconds, no hidden army.

    BenBotBC built one beside our natural at 1:21 (test match of 2026-12-24). Read as hidden barracks, it cancelled our nexus, and
    the next one stood at 5:42 instead of 2:26."""
    return (money_in_a_bunker(s) and s.time < 300 and s.structures_near_us.get(U.BUNKER, 0) > 0
            and not _count(s.structures_near_us, PRODUCTION))


def money_missing(s: EnemySnapshot) -> bool:
    """Their main is too empty, and we looked at enough of it late enough to be sure.

    Every Terran and Protoss on the ladder had a barracks or gateway by 1:03. By 1:35 they had gas, a second
    base or more production, except the ones that had built it somewhere else.
    """
    if s.race == "Zerg" or s.bases > 1 or money_in_a_bunker(s):
        return False
    if production_at_home(s) == 0 and s.time >= 70 and s.main_share_since(62) >= 0.85:
        return True
    return looks_empty(s) and not s.searched_our_half and s.time >= 95 and s.main_share_since(90) >= 0.5 and s.natural_seen_at >= 80


PYLON_BESIDE_US = "a pylon beside us"


def cannon_rush(s: EnemySnapshot) -> str | None:
    """Why we think that they rush us with cannons, or None. What we do then: bot/cannon_watch.py.

    None of 22 Protoss opponents on the ladder had a forge before 2:23 or a pylon beside our bases before 5:00.
    """
    if not config.CANNON_WATCH or s.race != "Protoss" or s.time >= config.CANNON_UNTIL:
        return None
    if s.structures_near_us.get(U.PHOTONCANNON, 0):
        return "a cannon beside us"
    forge = s.started.get(U.FORGE)
    if forge is not None and forge < config.CANNON_FORGE_BY and s.time < config.CANNON_FORGE_UNTIL:
        return "forge started by %ds" % forge
    if s.structures_near_us.get(U.PYLON, 0) and not _count(s.structures_near_us, PRODUCTION) and s.time < config.CANNON_PYLON_UNTIL:
        return PYLON_BESIDE_US
    return None


def harmless_pool(s: EnemySnapshot) -> bool:
    """An early pool with a second base and hardly any zerglings is a normal opening, not a rush.

    One from 0:35 on only counts on one base. An earlier one gets the benefit of the doubt once we have looked at their
    natural at 1:55 or later: of the two on the ladder, the rush had 10 zerglings by then and we saw 4 of them, the other
    had 6 in all, stayed home, and kept us on one base until 4:00.
    """
    pool = s.started.get(U.SPAWNINGPOOL)
    if s.race != "Zerg" or pool is None or s.bases < 2 or s.units.get(U.ZERGLING, 0) >= 4:
        return False
    return pool >= 35 or s.natural_seen_at >= config.POOL_LOOK_FROM


def read_build(s: EnemySnapshot) -> BuildRead:
    r = BuildRead()

    def add(sig: Signal, why: str) -> None:
        if sig not in r.signals:
            r.signals.add(sig)
            r.reasons.append(f"{sig.value}: {why}")

    # --- proxies and worker rushes -------------------------------------------------
    cannons = cannon_rush(s)
    if cannons:
        add(Signal.CANNONS, cannons)
    pylons = set() if cannons else {U.PYLON, U.PHOTONCANNON}
    bunker = lone_bunker(s)
    if bunker:
        add(Signal.BUNKER, "a bunker beside us, their barracks at home")
    bunkers = set() if bunker else {U.BUNKER}
    proxied = _count(s.structures_near_us, PRODUCTION | {U.HATCHERY} | pylons | bunkers)
    # Where the money of an empty main went. A pylon beside us alone does not say that.
    explained = cannons and cannons != PYLON_BESIDE_US
    if proxied and s.time < 300:  # later on, "near us" is more likely just their far-away base
        add(Signal.PROXY, f"{proxied} enemy structure(s) near our bases or hidden on the map")
    elif s.time <= 210 and s.race in ("Terran", "Protoss") and not explained and (
            # A second base is where the money went, and the scout may have left before their first barracks was started.
            money_missing(s) or s.seen_main and s.time >= 100 and s.bases <= 1 and production_at_home(s) == 0):
        add(Signal.PROXY, "their main is too empty at %ds: %d production, %d gas" % (
            s.time, production_at_home(s), _count(s.structures, GAS)))

    if s.workers_near_us >= 5 and s.time < 240:
        add(Signal.WORKER_RUSH, f"{s.workers_near_us} enemy workers in our base")
    elif s.workers_away >= 5 and s.time < 240:
        add(Signal.WORKER_RUSH, f"{s.workers_away} enemy workers on their way")

    # --- zerg early pool / lings -----------------------------------------------------
    # When the pool was started, not when we saw it: our scout arrives at ~1:25, after an early pool has finished.
    # A normal one starts at ~0:50 and its first zerglings are out just before 2:00.
    pool = s.started.get(U.SPAWNINGPOOL)
    lings = s.units.get(U.ZERGLING, 0)
    if s.race == "Zerg" and s.time <= config.EARLY_POOL_UNTIL and not s.pool_over:  # over by then: a normal game again
        if pool is not None and (pool < 35 or (pool < 42 and s.bases <= 1)) and not s.pool_excused:
            add(Signal.EARLY_POOL, "spawning pool started by %ds" % pool)
        if lings >= 2 and s.time < 110 and not s.pool_excused:
            add(Signal.EARLY_POOL, f"{lings} zerglings before 1:50")
        if lings >= 6 and s.time < 140:
            add(Signal.EARLY_POOL, f"{lings} zerglings before 2:20")
    warren = U.ROACHWARREN in s.structures
    # While the zerglings of an early pool are beaten (pool_over), the ones still alive are no flood.
    if s.race == "Zerg" and s.bases <= 2 and Signal.EARLY_POOL not in r.signals and not s.pool_over:
        if lings >= flood_size(s.time, warren):
            add(Signal.LING_FLOOD, f"{lings} zerglings at {s.time:.0f}s")
        elif s.lings_away >= (config.FLOOD_SIZE_WITH_WARREN if warren else config.LINGS_AWAY) and 140 <= s.time < 270:
            add(Signal.LING_FLOOD, f"{s.lings_away} zerglings on their way at {s.time:.0f}s")
    elif s.bases > 2 and s.time < s.flood_until:
        add(Signal.LING_FLOOD, flood_from_three(s) or "a flood from three bases, read a moment ago")

    # --- one base --------------------------------------------------------------------
    # Only trust "no expansion" if we looked at their natural after the usual expand time.
    # A normal one goes down between 0:50 and 1:30 with every race.
    # A main we could not get into (walled ramp) counts too: that alone is no reason to feel safe.
    if s.time >= config.ONE_BASE_FROM and s.bases <= 1 and s.natural_seen_at >= config.ONE_BASE_FROM - 10:
        # One or two production buildings and gas is a slow expansion or tech: by 4:00 those had no more army than
        # two-base players in our ladder games. The scout goes back in at 2:18 to check, so wait for that look, and
        # be careful if it did not get to see enough.
        production = _count(s.structures, PRODUCTION)
        looked = (s.main_share_since(config.ONE_BASE_FROM) >= 0.35
                  or s.time < config.ONE_BASE_WAIT_FOR_LOOK and s.main_share_since(0) >= 0.7)
        slow = s.race != "Zerg" and 1 <= production <= 2 and looked and (
            _count(s.structures, GAS) >= 1 or s.searched_our_half)
        if not slow:
            add(Signal.ONE_BASE, "still on one base at %ds, %d production buildings known" % (s.time, production))

    # --- heavy production for the economy ---------------------------------------------
    gates = s.structures.get(U.GATEWAY, 0) + s.structures.get(U.WARPGATE, 0)
    rax = s.structures.get(U.BARRACKS, 0)
    roach = s.started.get(U.ROACHWARREN)
    if U.ROACH in s.first_seen:  # then their warren is at least this old, even if we never saw it
        roach = min(roach or 999, s.first_seen[U.ROACH] - ROACH_AFTER_WARREN)
    if gates >= 4 and s.time < 330 and s.bases <= 2:
        add(Signal.TIMING_ATTACK, f"{gates} gateways before 5:30")
    if rax >= 3 and s.time < 300 and s.bases <= 2:
        add(Signal.TIMING_ATTACK, f"{rax} barracks before 5:00")
    # Dated by their start. In 63 ladder games the players with two by 1:15 had twice the army of the others at 4:00.
    fighting = sorted(t for k, t in s.starts if k in (U.GATEWAY, U.WARPGATE, U.BARRACKS))
    if len(fighting) >= 2 and fighting[1] <= config.TWO_GATES_BY and s.time < 360:
        add(Signal.TIMING_ATTACK, "second gateway or barracks started by %ds" % fighting[1])
    if len(fighting) >= 3 and fighting[2] <= config.THREE_GATES_BY and s.time < 360:
        add(Signal.TIMING_ATTACK, "third gateway or barracks started by %ds" % fighting[2])
    if roach is not None and roach < config.EARLY_ROACH_WARREN and s.bases <= 2:
        add(Signal.TIMING_ATTACK, "roach warren started by %ds" % roach)

    # --- tech ------------------------------------------------------------------------
    air = _count(s.structures, AIR_TECH) + _count(s.units, AIR_UNITS)
    if air:
        add(Signal.AIR, "air tech or units seen")
    cloak = _count(s.structures, CLOAK_TECH) + _count(s.units, CLOAK_UNITS - {U.OBSERVER})
    port = s.started.get(U.STARPORT)
    if cloak:
        add(Signal.CLOAK, "cloak tech or units seen")
    elif (config.EARLY_DETECTION and port is not None and port <= config.STARPORT_MATTERS_UNTIL and s.time < 360
          and U.STARPORTREACTOR not in s.structures
          # Finished when we first saw it: it can be much older than that.
          and (s.time >= port + config.STARPORT_TO_ROBO or s.first_seen.get(U.STARPORT, port) >= port + STARPORT_BUILD_TIME)):
        # Medivacs and Vikings can wait, a banshee opening can't, and we may not get to see its tech lab.
        add(Signal.CLOAK, "starport started by %ds" % port)
    if s.structures.get(U.BANELINGNEST, 0) or s.units.get(U.BANELING, 0):
        add(Signal.BANELINGS, "baneling nest or banelings seen")

    # --- greed -----------------------------------------------------------------------
    if s.bases >= 3 and s.time < 270:
        add(Signal.GREEDY, f"{s.bases} bases at {s.time:.0f}s")

    for sig in s.remembered:
        if sig is Signal.EARLY_POOL and (s.time > config.EARLY_POOL_UNTIL or s.pool_over):
            continue
        if sig is Signal.LING_FLOOD and (s.time > config.LING_FLOOD_UNTIL or s.bases > 2):
            continue
        add(sig, "read earlier")
    _respond(r, s.time)
    r.response.gates_first = (config.TWO_GATES and s.race == "Protoss" and s.bases <= 1 and s.time < config.TWO_GATES_ABOVE_UNTIL
                              and len(fighting) >= 2 and fighting[1] <= config.TWO_GATES_BY)
    # Our first nexus is due at 1:10, while the scout walks through their main. By 1:08 it has seen a gateway or
    # barracks in nearly every normal game. If not, the 400 minerals wait until the tour is over: with hidden
    # gateways the proxy read came 3 seconds after we had placed the nexus.
    if (config.HOLD_NATURAL and s.race != "Zerg" and 55 <= s.time < config.FIRST_LOOK_BY and production_at_home(s) == 0
            and not explained):
        r.response.hold_natural = True
    # Two or more of them with one that we have seen near us, or the money is missing at home: this is no feint.
    found = _count(s.structures_near_us, PRODUCTION) and _count(s.structures, PRODUCTION) >= 2
    if (config.HOLD_NATURAL and r.has(Signal.PROXY) and s.time < config.DROP_NATURAL_UNTIL
            and (found or money_missing(s) and not explained)):
        r.response.drop_natural = True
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
        resp.hold_expansion = resp.hold_natural = True
    if r.has(Signal.EARLY_POOL):
        resp.rushed = True
    if r.has(Signal.WORKER_RUSH):
        resp.pull_workers = True
        resp.hold_expansion = resp.hold_natural = True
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
