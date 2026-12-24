"""Which army we build against Protoss: Blink stalkers and immortals first, then charging zealots and archons.

In our seven ladder losses to Protoss (up to 2026-12-24) enemy immortals did half of all the killing, 113,000 of
225,000 resources. We met them with 40 to 46 stalkers and no more than one immortal: stalkers are armored, and an
immortal does 50 instead of 20 damage to armored units. We were ahead in probes and army value in most of those games.
Staged fights at equal supply say the same (research/pvp-army.md).

- A robotics facility goes up from 3:50 (the top Protoss bots: 3:14) and trains immortals without a break, with chrono
  boost. A second one follows at 6:30. From 7:20 on the gateways leave supply free for the next immortals, disruptors and
  archons: they used to fill all 200 by 9:00, and a full army does not change until somebody fights.
- About 20 stalkers first. From 7:20 on zealots come in front of them, with charge from about 8:15 (they are not
  armored, so immortals waste their shots on them), and archons from the gas that piles up. Of all armies for 200
  supply that we staged against six enemy armies, this mix did best on average.
- When their army is in the air, immortals and zealots can't hit it: the stalker army instead.

Pure logic (no game connection), so it is unit tested. bot/macro.py and bot/army.py act on the plan.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from sc2.ids.unit_typeid import UnitTypeId as U

from bot import config

# Resources per unit that our ground army can't reach without stalkers or archons.
SHIPS = {U.VOIDRAY: 400, U.CARRIER: 600, U.TEMPEST: 425, U.MOTHERSHIP: 800}
RAIDERS = {U.PHOENIX: 250, U.ORACLE: 300}      # after our probes; they do nothing to an army on the ground but lift a few of it
GROUND = {
    U.ZEALOT: 100, U.STALKER: 175, U.SENTRY: 150, U.ADEPT: 125, U.HIGHTEMPLAR: 200, U.DARKTEMPLAR: 250, U.ARCHON: 400,
    U.IMMORTAL: 375, U.COLOSSUS: 500, U.DISRUPTOR: 300,
}
# Buildings that promise ships before we see them.
AIR_BUILDINGS = {U.STARGATE: 250, U.FLEETBEACON: 900}
MELEE = frozenset({U.ZEALOT, U.DARKTEMPLAR})
FRONT = MELEE | {U.IMMORTAL, U.ARCHON}         # they don't step back between shots


@dataclass(frozen=True)
class PvpPlan:
    robos: int = 0                    # robotics facilities wanted by now
    immortals: int = 0                # keep this many immortals
    disruptors: int = 0               # as soon as we have a Robotics Bay, this many before the next immortal
    archons: int = 0                  # and up to this many archons, from gas nothing else needs
    mix: dict = field(default_factory=dict)      # shares of the gateway units; empty: no opinion yet, use the build read's
    air: bool = False                 # their army flies: the stalker army instead


class Memory:
    """The most of each enemy unit known at one time during the last few minutes. An older army may be dead by now."""

    def __init__(self) -> None:
        self._looks: list[tuple[float, Counter]] = []

    def update(self, time: float, units: Counter) -> None:
        if self._looks and time - self._looks[-1][0] < 5:
            for t, n in units.items():      # same slot: keep the most of each
                self._looks[-1][1][t] = max(self._looks[-1][1][t], n)
            return
        self._looks = [(at, c) for at, c in self._looks if time - at < config.PVP_MEMORY_SECONDS]
        self._looks.append((time, Counter(units)))

    def peak(self) -> Counter:
        out: Counter = Counter()
        for _, units in self._looks:
            for t, n in units.items():
                out[t] = max(out[t], n)
        return out


def air_share(units: Counter, structures: Counter) -> float:
    """How much of the Protoss army we know of fights from the air, 0 to 1. A Stargate, an Oracle and a few Phoenixes are none.

    They used to count in full: one Stargate, one Oracle and three Phoenixes (two of them fake) next to 2,600 on the ground
    turned the ladder win over LiquidP (5231058) into two immortals and no disruptor from 6:05 on.
    """
    ships = sum(v * units[t] for t, v in SHIPS.items())
    raiders = sum(v * units[t] for t, v in RAIDERS.items())
    promised = sum(v * structures[t] for t, v in AIR_BUILDINGS.items())
    air = max(ships + max(0, raiders - config.PVP_FEW_RAIDERS), promised)       # not both: the ships are what was promised
    ground = sum(v * units[t] for t, v in GROUND.items())
    return air / max(air + ground, config.PVP_AIR_MIN_EVIDENCE)


def stand(ours: Counter, theirs: Counter) -> bool:
    """A fight in the first minutes: do our stalkers stay and shoot (True) or step back from zealots between two shots?

    ours, theirs: the units in reach of each other. Staying, those behind come into range too. Stepping back, every stalker
    leaves in its own direction. But somebody has to hold their zealots, and not too many of them: see "Fights before 6:30"
    in research/pvp-army.md."""
    front, melee = sum(ours[t] for t in FRONT), sum(theirs[t] for t in MELEE)
    if not melee:
        return bool(theirs)
    share = sum(GROUND[t] * theirs[t] for t in MELEE) / sum(GROUND.get(t, 0) * n for t, n in theirs.items())
    return front >= max(2, config.PVP_STAND_FRONT * melee) and share <= config.PVP_STAND_ZEALOTS


def hold(time: float, held: bool, attack_read: bool, their_bases: int, ours: float, theirs: float, seen: bool) -> bool:
    """An attack from two bases is on its way: units, and what makes them, before everything else.

    held: what we said last; ours, theirs: what the armies are worth, theirs as far as we know; seen: we looked at it a moment ago.
    Their gateways give the attack away, or the size of their army while they still have two bases. A third base means they changed
    their mind, and only a look at their army ends the alarm: in a practice game we guessed 3,600 of the 5,900 that were coming."""
    if not config.PVP_HOLD or their_bases > 2 or not config.PVP_HOLD_FROM <= time < config.PVP_HOLD_UNTIL:
        return False
    if attack_read and time < config.PVP_HOLD_SURE:
        return True
    enough = config.PVP_HOLD_ENOUGH if attack_read else config.PVP_HOLD_EVEN
    if held:
        return not seen or ours < (enough + config.PVP_HOLD_KEEP) * theirs
    return (attack_read or time >= config.PVP_HOLD_COUNT_FROM) and ours < enough * theirs


def tech(plan: PvpPlan) -> dict[U, int]:
    """Every tech building this army needs in the end, also the ones it is too early for: they all need a place in the main."""
    return {U.ROBOTICSFACILITY: 1 if plan.air else 2, U.ROBOTICSBAY: int(config.PVP_DISRUPTORS > 0 and not plan.air),
            U.TEMPLARARCHIVE: 1, U.STARGATE: int(config.PHOENIX_GUARDS > 0)}


def plan(time: float, bases: int, units: Counter, structures: Counter, had: PvpPlan | None) -> PvpPlan:
    """units: the most of each unit we have known of at one time; structures: known buildings."""
    share = air_share(units, structures)
    # Once chosen, a plan stays until the picture clearly changes: robos and Charge are paid for.
    air = share >= (config.PVP_AIR_LEAVE if had is not None and had.air else config.PVP_AIR_SHARE)
    if air:
        return PvpPlan(robos=1, immortals=config.PVP_IMMORTALS_VS_AIR, archons=config.PVP_ARCHONS,
                       mix=dict(config.PVP_MIX_VS_AIR), air=True)
    robos = 0
    if time >= config.PVP_ROBO_TIME:
        robos = 1
    if time >= config.PVP_SECOND_ROBO_TIME and bases >= 3:
        robos = 2
    late = time >= config.PVP_LATE_FROM
    return PvpPlan(robos=robos, immortals=config.PVP_IMMORTALS, archons=config.PVP_ARCHONS if late else 0,
                   disruptors=config.PVP_DISRUPTORS if time >= config.PVP_BAY_TIME and bases >= 3 else 0,
                   mix=dict(config.PVP_MIX) if late else {})
