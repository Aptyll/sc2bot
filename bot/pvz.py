"""What we build against Zerg: Blink stalkers first, then colossi between them and flyers above them.

Why (17 ladder games of ours and 121 of the best Protoss bots, looked at on 2026-12-24):

- All our mid-game losses to Zerg were to floods of zerglings and roaches at 8:00 to 9:30. Neither can shoot up,
  and three out of four Zerg bots have next to nothing that can at 7:00.
- Zealots, sentries, phoenix guards, a second forge and a warp prism took the money of eight stalkers by 7:00 and
  killed far less than they cost.

So against Zerg the first money goes into stalkers. Then two or three colossi (bot/lance.py) join, because floods of
zerglings and hydralisks beat stalkers: at the same cost, tech included, 37 stalkers lost to 170 zerglings four times out of
four, and 30 stalkers with 2 colossi won all four. Roaches alone are left to Void Rays, which they can't shoot, and an army
that flies to the stalkers. Later the gas that stays in the bank becomes Carriers (bot/airsupport.py). Flyers cost a lot of
money before they do anything, so buying them early lost to the same floods. Phoenix guards come back when mutalisks or a
spire are seen.

Pure logic (no game connection), so it is unit tested. bot/macro.py and bot/army.py act on the plan.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from sc2.ids.unit_typeid import UnitTypeId as U

from bot import config

# Enemy units that hurt our flyers, in resources. Queens mostly stay at home.
ANTI_AIR = {U.HYDRALISK: 150, U.HYDRALISKBURROWED: 150, U.MUTALISK: 200, U.CORRUPTOR: 250, U.INFESTOR: 250, U.VIPER: 300}
ANTI_AIR_BUILDINGS = {U.HYDRALISKDEN: 300, U.SPIRE: 300, U.GREATERSPIRE: 300}
ROACHES = (U.ROACH, U.ROACHBURROWED, U.RAVAGER)
GROUND_ARMY = {U.ZERGLING: 25, U.ZERGLINGBURROWED: 25, U.BANELING: 50, U.ROACH: 100, U.ROACHBURROWED: 100, U.RAVAGER: 200,
               U.LURKERMP: 300, U.LURKERMPBURROWED: 300, U.SWARMHOSTMP: 175, U.ULTRALISK: 475}
THEIR_FLYERS = {U.MUTALISK, U.CORRUPTOR, U.BROODLORD, U.SPIRE, U.GREATERSPIRE}
FLYING_ARMY = {U.MUTALISK: 200, U.CORRUPTOR: 250, U.BROODLORD: 550}
LURKERS = {U.LURKERDENMP, U.LURKERMP, U.LURKERMPBURROWED}     # without an observer nobody sees them dig in


@dataclass(frozen=True)
class Situation:
    time: float
    workers: int
    ground_supply: float          # our army without flyers
    calm: bool                    # no all-in read, not out-armied at home
    gas: float = 0.0              # in the bank
    roach_share: float = 0.0      # roaches and ravagers in the army we know of, by cost
    anti_air: float = 0.0         # the most we have seen of it, in resources
    their_flyers: bool = False
    stargates: int = 0            # finished ones
    beacon: bool = False          # a finished Fleet Beacon
    void_rays: int = 0
    carriers: int = 0
    air_share: float = 0.0        # flyers in the army we know of, by cost
    bay: bool = False             # a Robotics Bay, also one being built
    colossi: int = 0              # also those being built
    den: bool = False             # a Hydralisk Den was seen: lurkers may follow


@dataclass(frozen=True)
class ZergPlan:
    stargates: int = 0            # how many to have by now
    beacon: bool = False
    void_rays: int = 0            # keep building Void Rays up to this many
    carriers: int = 0
    guards: int = 0               # phoenixes for our mineral lines
    air_weapons: bool = False     # flyer weapons at the Cybernetics Core
    robos: int = 0                # robotics facilities for colossi
    bay: bool = False             # Robotics Bay
    colossi: int = 0              # keep up to this many

    def next_flyer(self, phoenixes: int, void_rays: int, carriers: int, beacon: bool) -> U | None:
        """What an idle stargate builds. Counts include units on the way."""
        if phoenixes < self.guards:
            return U.PHOENIX
        if beacon and carriers < self.carriers:
            return U.CARRIER
        if void_rays < self.void_rays:
            return U.VOIDRAY
        return None


class ZergWatch:
    """The most of each anti-air unit we have known about at one time. Scouting forgets units after a minute."""

    def __init__(self) -> None:
        self.peak: Counter = Counter()

    def update(self, units: Counter) -> None:
        for t in ANTI_AIR:
            self.peak[t] = max(self.peak[t], units.get(t, 0))

    def anti_air(self, structures: Counter) -> float:
        return (sum(v * self.peak[t] for t, v in ANTI_AIR.items())
                + max((v for t, v in ANTI_AIR_BUILDINGS.items() if structures.get(t, 0)), default=0))


def roach_share(units: Counter) -> float:
    """How much of their army is armored and can't shoot up. What Void Rays are for."""
    army = sum(v * units.get(t, 0) for t, v in GROUND_ARMY.items()) + sum(v * units.get(t, 0) for t, v in ANTI_AIR.items())
    return sum(GROUND_ARMY[t] * units.get(t, 0) for t in ROACHES) / army if army else 0.0


def air_share(units: Counter) -> float:
    """How much of their army flies. Colossi can't shoot up."""
    air = sum(v * units.get(t, 0) for t, v in FLYING_ARMY.items())
    army = (air + sum(v * units.get(t, 0) for t, v in GROUND_ARMY.items())
            + sum(v * units.get(t, 0) for t, v in ANTI_AIR.items() if t not in FLYING_ARMY))
    return air / army if army else 0.0


def make_zerg_plan(s: Situation) -> ZergPlan:
    # Enough hydralisks shoot Void Rays down faster than they kill. Carriers stay out of their reach.
    many = s.anti_air >= config.PVZ_ANTI_AIR
    voids = not many and s.roach_share >= config.PVZ_ROACH_SHARE
    grounded = s.air_share < config.PVZ_AIR_SHARE
    splash = config.PVZ_COLOSSI > 0 and grounded and (s.bay or not voids)
    robo = bay = False
    steps, beacon = min(s.stargates, 1), False      # not calm: use what stands, start nothing
    if s.calm:
        # Phoenix guards and colossi at once cost six stalkers right before the first flood: the guards come first.
        more = config.PVZ_GUARDS_FIRST if s.their_flyers else 0
        robo, bay = (splash and s.time >= t and s.ground_supply >= army + more
                     for t, army in (config.PVZ_ROBO, config.PVZ_BAY))
        steps = sum(s.time >= t and s.workers >= probes and s.ground_supply >= army and s.gas >= gas
                    for t, probes, army, gas in config.PVZ_STARGATES)
        colossi_first = splash and s.colossi < config.PVZ_COLOSSI_FIRST and s.time < config.PVZ_CARRIERS_WAIT
        if colossi_first:
            steps = min(steps, s.stargates)         # the first colossi are here sooner than Carriers, for less
        t, army = config.PVZ_VOID_FROM
        # Void Rays against roaches, phoenix guards against mutalisks. But a bay that stands is paid for: one tech after the other.
        if (voids and not (config.PVZ_EARLY and colossi_first) or s.their_flyers) and s.time >= t and s.ground_supply >= army:
            steps = max(steps, 1)
        t, probes, army = config.PVZ_BEACON
        beacon = s.stargates > 0 and s.time >= t and s.workers >= probes and s.ground_supply >= army
        t, army = config.PVZ_DEN_ROBO
        robo = robo or (config.PVZ_LURKER_EYES and s.den and s.time >= t and s.ground_supply >= army)
    return ZergPlan(
        stargates=steps,
        beacon=beacon or s.beacon,
        void_rays=config.PVZ_VOID_RAYS if voids else 0,
        carriers=config.PVZ_CARRIERS,
        guards=config.PHOENIX_GUARDS if s.their_flyers else 0,
        air_weapons=s.void_rays + s.carriers >= config.PVZ_AIR_WEAPONS_FROM,
        robos=int(robo or s.bay),
        bay=bay or s.bay,
        colossi=config.PVZ_COLOSSI if splash else 0,
    )
