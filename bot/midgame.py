"""Mid-game tech: which heavier units to add to the stalker core, decided from what scouting has seen.

Stalkers stay the core. On top of them come, each only when it answers something we saw:

- Immortals against armored units (roaches, marauders, stalkers, tanks). The robotics facility is
  already there for the observer, so they cost no extra tech.
- High Templar with Psionic Storm against clumps of small units (marines, hydras, lings, mutalisks).
  Templar that have used their energy merge into Archons. Takes the place of colossi.
- A phoenix hunting group against Medivacs, Ravens, Liberators and so on, and to lift siege tanks.

Pure logic (no game connection), so it is unit tested. bot/macro.py and bot/army.py act on the plan.
"""

from __future__ import annotations

import os
from collections import Counter
from dataclasses import dataclass

from sc2.ids.unit_typeid import UnitTypeId as U

from bot import config

# How much each enemy unit speaks for a tech, in "resources worth of target" per unit.
ARMORED = {
    U.ROACH: 100, U.STALKER: 175, U.MARAUDER: 125, U.SIEGETANK: 275, U.SIEGETANKSIEGED: 275, U.CYCLONE: 175,
    U.IMMORTAL: 375, U.COLOSSUS: 500, U.THOR: 500, U.THORAP: 500, U.ULTRALISK: 475, U.LURKERMP: 300,
    U.LURKERMPBURROWED: 300,
}
STORMABLE = {
    U.MARINE: 50, U.MARAUDER: 60, U.GHOST: 200, U.ZERGLING: 25, U.HYDRALISK: 150, U.ROACH: 40, U.BANELING: 40,
    U.MUTALISK: 200, U.QUEEN: 60, U.INFESTOR: 200, U.VIKINGFIGHTER: 80, U.SENTRY: 100, U.ZEALOT: 50, U.ADEPT: 80,
    U.HIGHTEMPLAR: 150, U.PHOENIX: 120, U.STALKER: 30, U.WIDOWMINE: 60,
}
HUNTABLE = {
    U.MEDIVAC: 200, U.RAVEN: 250, U.LIBERATOR: 275, U.LIBERATORAG: 275, U.BANSHEE: 250, U.ORACLE: 300,
    U.WARPPRISM: 250, U.WARPPRISMPHASING: 250, U.MUTALISK: 200, U.VIPER: 300,
    # Not flyers: lifted out of the fight with Graviton Beam.
    U.SIEGETANK: 140, U.SIEGETANKSIEGED: 140,
}
# Buildings that promise units before we see them.
STORM_BUILDINGS = {U.HYDRALISKDEN: 450, U.SPIRE: 500, U.BARRACKS: 60, U.BANELINGNEST: 80, U.TEMPLARARCHIVE: 150}
ARMORED_BUILDINGS = {U.ROACHWARREN: 300, U.ROBOTICSFACILITY: 250, U.FACTORY: 100, U.LURKERDENMP: 300}
HUNT_BUILDINGS = {U.STARPORT: 150, U.SPIRE: 300, U.FUSIONCORE: 0}


@dataclass
class MidgamePlan:
    immortals: int = 0        # how many immortals to keep
    templar: bool = False     # Templar Archives, storm, templar and archons
    hunters: int = 0          # phoenixes on top of the two guards
    why: str = ""


class Evidence:
    """The most of each enemy unit we have known about at one time. Scouting forgets units after a minute."""

    def __init__(self) -> None:
        self.peak: Counter = Counter()

    def update(self, units: Counter) -> None:
        for t, n in units.items():
            if n > self.peak[t]:
                self.peak[t] = n

    def score(self, weights: dict, buildings: dict, structures: Counter) -> float:
        return (sum(w * self.peak[t] for t, w in weights.items() if t in self.peak)
                + sum(w * structures[t] for t, w in buildings.items() if t in structures))


def tech_on(enemy_race: str | None) -> bool:
    """Extra tech next to the stalkers in this game? BULWARK_TECH decides if set, else the enemy's race.
    A Random opponent counts as unknown, so off, until their first unit is seen."""
    raw = os.environ.get("BULWARK_TECH", "").strip().lower()
    return raw != "none" if raw else enemy_race in config.MIDGAME_RACES


def forced_tech() -> set[str] | None:
    """BULWARK_TECH forces the extra tech, for tests and for a future learner: any of robo, templar,
    stargate joined by "+", or "none". "auto": decided by scouting. Unset: "auto" against config.MIDGAME_RACES, else none."""
    raw = os.environ.get("BULWARK_TECH", "").strip().lower()
    return set(raw.split("+")) if raw and raw != "auto" else None


def make_plan(evidence: Evidence, structures: Counter, had: MidgamePlan) -> MidgamePlan:
    """What the enemy we have seen calls for. A choice once made stays: half a tech path is wasted gas."""
    forced = forced_tech()
    if forced is not None:
        return MidgamePlan(
            immortals=config.MAX_IMMORTALS if "robo" in forced else 0,
            templar="templar" in forced,
            hunters=config.MAX_PHOENIX_HUNTERS if "stargate" in forced else 0,
            why="forced by BULWARK_TECH",
        )
    armored = evidence.score(ARMORED, ARMORED_BUILDINGS, structures)
    storm = evidence.score(STORMABLE, STORM_BUILDINGS, structures)
    hunt = evidence.score(HUNTABLE, HUNT_BUILDINGS, structures)
    immortals = min(config.MAX_IMMORTALS, 1 + int(armored // config.ARMORED_PER_IMMORTAL))
    hunters = 0
    if hunt >= config.HUNT_MIN_EVIDENCE:
        hunters = min(config.MAX_PHOENIX_HUNTERS, config.MIN_PHOENIX_HUNTERS + int((hunt - config.HUNT_MIN_EVIDENCE) // 400))
    if had.templar or storm >= config.STORM_MIN_EVIDENCE:
        # Storm eats the gas: keep the other two small, or the stalkers pay for them.
        immortals = min(immortals, config.IMMORTALS_WITH_TEMPLAR)
        hunters = min(hunters, config.MIN_PHOENIX_HUNTERS)
    return MidgamePlan(
        immortals=max(immortals, had.immortals),
        templar=had.templar or storm >= config.STORM_MIN_EVIDENCE,
        hunters=max(hunters, had.hunters),
        why=f"armored {armored:.0f}, stormable {storm:.0f}, air/tanks {hunt:.0f}",
    )
