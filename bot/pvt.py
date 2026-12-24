"""What joins the Blink stalkers against Terran: colossi and immortals, from robotics facilities that never stand idle.

Marauders and tanks beat stalkers, and marines come in numbers. In our long ladder losses to Terran (up to 2026-12-24) 35 to
45 stalkers stood at full supply next to one or two splash units: the robotics facility was idle 78% of 8:00 to 14:00, and
storm was ready between 10:20 and 12:10. Our biggest ladder fights against Terran, staged again with a part of the stalkers
swapped for other units of the same cost, went best with colossi and immortals (research/against-terran.md).

- Immortals come first, colossi as soon as the Robotics Bay stands, then by turns.
- The bay waits for about 22 stalkers and then comes before more of them, the second robotics facility for about 40.
- Storm waits for three colossi, or for gas that nothing else uses.
- Vikings hunt nothing but colossi: when they have many, only immortals. An army that flies gets stalkers.

Pure logic (no game connection), so it is unit tested. bot/macro.py acts on the plan, bot/lance.py aims the colossi.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from sc2.ids.unit_typeid import UnitTypeId as U

from bot import config

# Resources per unit that immortals and colossi can't reach and that hurts us on the ground. No Vikings: up there they only
# hunt colossi, and nearly every Terran has a few.
AIR = {U.BATTLECRUISER: 700, U.BANSHEE: 250, U.LIBERATOR: 275, U.LIBERATORAG: 275, U.RAVEN: 250}
GROUND = {
    U.MARINE: 50, U.MARAUDER: 125, U.REAPER: 100, U.GHOST: 275, U.HELLION: 100, U.HELLIONTANK: 100, U.WIDOWMINE: 100,
    U.WIDOWMINEBURROWED: 100, U.CYCLONE: 200, U.SIEGETANK: 275, U.SIEGETANKSIEGED: 275, U.THOR: 500, U.THORAP: 500,
}


@dataclass(frozen=True)
class TerranPlan:
    robos: int = 0            # robotics facilities wanted by now
    bay: bool = False         # Robotics Bay and Extended Thermal Lance
    colossi: int = 0          # keep up to this many
    immortals: int = 0
    air: bool = False         # their army flies: stalkers

    def next_unit(self, colossi: float, immortals: float, bay_ready: bool) -> U | None:
        """What a free robotics facility builds next."""
        colossus = bay_ready and colossi < self.colossi
        immortal = immortals < self.immortals
        if colossus and (colossi <= immortals or not immortal):
            return U.COLOSSUS
        return U.IMMORTAL if immortal else None


def air_share(units: Counter) -> float:
    """How much of the Terran army we know of can fly, 0 to 1. Medivacs don't count, and two flyers decide nothing."""
    air = sum(v * units[t] for t, v in AIR.items())
    ground = sum(v * units[t] for t, v in GROUND.items())
    return air / max(air + ground, config.PVT_AIR_MIN_EVIDENCE)


def plan(time: float, bases: int, army_supply: float, calm: bool, units: Counter, had: TerranPlan | None) -> TerranPlan:
    """units: the most of each unit we have known of at one time lately. calm: no early attack is on us or on its way."""
    had = had or TerranPlan()
    if air_share(units) >= (config.PVT_AIR_LEAVE if had.air else config.PVT_AIR_SHARE):
        return TerranPlan(robos=max(1, had.robos), bay=had.bay, colossi=0, immortals=config.PVT_IMMORTALS_VS_AIR, air=True)

    def due(when: tuple[float, float, int]) -> bool:
        at, army, wanted_bases = when
        return calm and time >= at and army_supply >= army and bases >= wanted_bases

    # What was started stays wanted: a lost building is replaced.
    robos = max(had.robos, 2 if due(config.PVT_SECOND_ROBO) else 1 if time >= config.PVT_ROBO_TIME else 0)
    return TerranPlan(
        robos=robos,
        bay=had.bay or due(config.PVT_BAY),
        colossi=config.PVT_COLOSSI if units[U.VIKINGFIGHTER] < config.PVT_VIKINGS else 0,
        immortals=config.PVT_IMMORTALS,
    )
