"""What we build against Zerg on top of the Blink stalkers: Void Rays first, then Carriers.

Why (17 ladder games of ours and 121 of the best Protoss bots, looked at on 2026-12-24):

- All our mid-game losses to Zerg were to floods of zerglings and roaches at 8:00 to 9:30. Neither can shoot up,
  and three out of four Zerg bots have next to nothing that can at 7:00.
- Our gas went into sentries, phoenix guards and a second forge, or stayed in the bank, while zealots and sentries
  killed far less than they cost.

So the Stargate that used to make two phoenix guards now makes units that fight above the stalkers
(bot/airsupport.py), a second one joins it, and the Fleet Beacon follows. Phoenix guards come back when
mutalisks or a spire are seen.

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
THEIR_FLYERS = {U.MUTALISK, U.CORRUPTOR, U.BROODLORD, U.SPIRE, U.GREATERSPIRE}


@dataclass(frozen=True)
class Situation:
    time: float
    bases: int
    ground_supply: float          # our army without flyers
    calm: bool                    # no all-in read, not out-armied at home
    anti_air: float = 0.0         # the most we have seen of it, in resources
    their_flyers: bool = False
    stargates: int = 0            # finished ones
    beacon: bool = False          # a finished Fleet Beacon
    void_rays: int = 0
    carriers: int = 0


@dataclass(frozen=True)
class ZergPlan:
    stargates: int = 0            # how many to have by now
    beacon: bool = False
    void_rays: int = 0            # keep building Void Rays up to this many
    carriers: int = 0
    guards: int = 0               # phoenixes for our mineral lines
    air_weapons: bool = False     # flyer weapons at the Cybernetics Core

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


def make_zerg_plan(s: Situation) -> ZergPlan:
    if not s.calm:
        # Finish what was started, start nothing: gateways and stalkers first.
        steps = min(s.stargates, 1)
    else:
        steps = sum(s.time >= t and s.ground_supply >= army for t, army in config.PVZ_STARGATES)
    # Enough hydralisks shoot Void Rays down faster than they kill: go on to Carriers, which stay out of their reach.
    many = s.anti_air >= config.PVZ_ANTI_AIR
    t, army = config.PVZ_BEACON
    beacon = s.calm and s.stargates > 0 and s.ground_supply >= army and (s.time >= t or many)
    return ZergPlan(
        stargates=steps,
        beacon=beacon or s.beacon,
        void_rays=0 if many else config.PVZ_VOID_RAYS,
        carriers=config.PVZ_CARRIERS,
        guards=config.PHOENIX_GUARDS if s.their_flyers else 0,
        air_weapons=s.void_rays + s.carriers >= config.PVZ_AIR_WEAPONS_FROM,
    )
