"""Army preservation: judge a fight before taking it, and keep the army together.

Why this exists: in three ladder losses on 2026-12-22, 96% of our army units died out of reach of a charged
shield battery, 61% with three or fewer friends nearby, and 58% within 45 s of being made. The army met a
bigger one at an outer base, half of it walked away while the other half fought, and every new unit then ran
in alone. See research/army-losses.md.

Everything here is plain numbers (no game connection), so it is unit tested. bot/army.py feeds it.

- `strength_ratio`: how many times bigger our side is, in "army size" terms. 1.0 is an even fight,
  1.4 means we fight like an army 1.4 times theirs.
- `decide`: one answer for the whole army: fight, hold at a strongpoint, or fall back to it.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from enum import Enum

from bot import config


@dataclass(frozen=True)
class Side:
    """One side of a fight: total damage per second it can deal to the other side, and total hp to chew through."""
    dps: float = 0.0
    hp: float = 0.0

    def plus(self, dps: float = 0.0, hp: float = 0.0) -> Side:
        return Side(self.dps + dps, self.hp + hp)


def strength_ratio(ours: Side, theirs: Side) -> float:
    """Lanchester's square law: fighting strength is dps x hp, and grows with the square of army size.

    The square root turns that back into army sizes, so twice the units gives 2.0, not 4.0.
    """
    enemy = theirs.dps * theirs.hp
    if enemy <= 0:
        return 99.0
    return min(99.0, math.sqrt(ours.dps * ours.hp / enemy))


def battery_hp(energies: list[float]) -> float:
    """Extra hp our side gets from shield batteries: 3 shields per energy, capped by how long a fight lasts."""
    return sum(min(e * config.BATTERY_SHIELDS_PER_ENERGY, config.BATTERY_MAX_SHIELDS) for e in energies)


class Beating:
    """Are we being beaten right now? What we lost and killed in the last seconds, against the army that is left.

    Tried on paper on the 23 ladder games of 2026-12-23: it rings in 5 of 14 wins, for 20 s a game on average, and in
    all 9 losses, for 166 s. A look at both armies' value rings too late: 45 zerglings cost less than our army and beat it.
    """

    def __init__(self) -> None:
        self._totals: deque[tuple[float, float, float]] = deque()   # time, army value lost and killed so far
        self.at = -999.0                                            # last time it rang
        self.share = 0.0                                            # of the army died in this time, whoever is winning

    def update(self, now: float, army: float, lost: float, killed: float) -> None:
        self._totals.append((now, lost, killed))
        while now - self._totals[0][0] > config.BEATEN_WINDOW:
            self._totals.popleft()
        lost, killed = lost - self._totals[0][1], killed - self._totals[0][2]
        self.share = lost / max(1.0, army + lost)
        if lost >= config.BEATEN_MIN_LOSS and lost >= config.BEATEN_SHARE * (army + lost) and lost > killed:
            self.at = now

    def on(self, now: float, army: float, enemy_army: float) -> bool:
        """For a moment after it rang, and longer while the enemy army we remember is bigger than ours."""
        since = now - self.at
        return since < config.BEATEN_SECONDS or (since < config.BEATEN_SECONDS_WEAKER and army < enemy_army)


class Stance(Enum):
    FIGHT = "fight"          # go for the enemy
    HOLD = "hold"            # stand together at the strongpoint and let them come
    FALL_BACK = "fall_back"  # go to the strongpoint together, without stopping to shoot


def choose_point(ratios: list[float], enemy_distance: list[float], current: int | None = None) -> int:
    """Which strongpoint to defend from: index into the lists.

    ratios: our strength with that point's batteries and cannons; enemy_distance: how far the enemy is from it.
    - The most forward one that holds, so we give up as few bases as possible. Keep the current one while it holds.
    - None holds comfortably: the best one, if it still gives a real fight.
    - Hopeless everywhere: the one furthest from the enemy, to buy time for new units to join.
    """
    everywhere = range(len(ratios))
    holds = [i for i in everywhere if ratios[i] >= config.HOME_FIGHT_RATIO]
    if current in holds:
        return current
    if holds:
        return min(holds, key=lambda i: enemy_distance[i])
    # Without batteries every point is equal: then further back, where new units join sooner.
    best = max(everywhere, key=lambda i: (round(ratios[i], 1), enemy_distance[i]))
    if ratios[best] >= config.HOME_STAY_RATIO:
        return best
    return max(everywhere, key=lambda i: enemy_distance[i])


def decide(previous: Stance, open_ratio: float, in_reach: bool, at_point: bool, contact: bool = False) -> Stance:
    """What the whole army does about an attack on our bases, given the strongpoint picked by `choose_point`.

    open_ratio: our strength against theirs without batteries and cannons.
    in_reach:   the enemy is close enough to the strongpoint for its batteries and cannons to take part.
    at_point:   the army already stands there.
    contact:    the armies are already shooting at each other.

    The bar for starting a fight is higher than for staying in one. Without that gap the army turns around
    every second and gets shot in the back.
    """
    if in_reach or (at_point and contact):
        return Stance.FIGHT    # nowhere better to go: backing off a few steps only gives away free shots
    # Once shooting has started, turning around costs more than a slightly worse fight: only leave a clearly lost one.
    committed = contact or previous is Stance.FIGHT
    if open_ratio >= (config.OPEN_STAY_RATIO if committed else config.OPEN_FIGHT_RATIO):
        return Stance.FIGHT
    return Stance.HOLD if at_point else Stance.FALL_BACK


def sentry_cap(scheduled: int, fighters: int, under_threat: bool, maximum: int) -> int:
    """How many sentries we may own. They scout and shield an army; they are not an army.

    After a wipe the old rule bought the next 3 units as sentries every time: 30% of what we lost in those
    three games were sentries.
    """
    per_army = fighters // config.FIGHTERS_PER_SENTRY
    if under_threat:
        return min(maximum, per_army)
    return min(maximum, max(min(scheduled, 1 + per_army), per_army))


def probes_needed(army: Side, probe: Side, enemy: Side, available: int, fighting: bool) -> int:
    """Probes to pull next to `army` for a clear win over melee units, 0 when none should come.

    None are needed if the army wins alone, and none are sent into a fight that even all of them lose badly.
    Once they are fighting that second bar is lower: turning around gives zerglings free hits.
    """
    if strength_ratio(army, enemy) >= config.PROBE_FIGHT_RATIO:
        return 0
    for n in range(1, available + 1):
        if strength_ratio(army.plus(n * probe.dps, n * probe.hp), enemy) >= config.PROBE_FIGHT_RATIO:
            return n
    best = strength_ratio(army.plus(available * probe.dps, available * probe.hp), enemy)
    return available if best >= (config.PROBE_STAY_RATIO if fighting else config.PROBE_PULL_RATIO) else 0
