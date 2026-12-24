"""Banshees over our mineral lines: an Observer and two Stalkers stay at each of them, and nobody runs after one.

Phobos beat us twice with two of them (matches 5231601 and 5231614, research/against-terran.md). They fly along the edge of the map to
the mineral line without Stalkers, hover 9 to 12 cells away from those that come, never go home, not even with 10 hit points, and start
again as soon as we leave. 41 probes died to them in the second match. Our only Observer flew after them from one base to the other, 2.6
cells a second against their 3.9, and every visit called Stalkers away from the front, where the hurt ones that stayed were shot.

So nobody runs. As long as he has one:

- Every mineral line has an Observer of its own, over the middle of it: it sees 11 cells far, a Banshee shoots 6 (`eyes`).
- Two Stalkers stand at every line, four where two Banshees are, a single one where the Banshee is nearly dead (`pairs`). They shoot at
  whatever comes near it, Reapers and Cyclones too, and don't follow it any further. Two are a match for one Banshee, and a real one
  doesn't even come near them. Sentries fill the gaps: against a Banshee one shoots as well as a Stalker, with half the hit points.
- Everybody else takes no notice of the Banshees.
- If the ground army at our bases would beat those who are left, the pairs of the lines without a Banshee near them fight there.

The functions at the top are plain numbers, so they are unit tested.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Sequence
from typing import TYPE_CHECKING

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.per_step import per_step

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)

ROLE = "linewatch"          # in Army.detached
PREY = U.BANSHEE
BANSHEE_HEALTH = 140.0
LOOSE = 2.0                 # waiting: this close to the place is good enough


# ------------------------------------------------------------------ pure --
def pairs(guards: int, near: Sequence[float]) -> list[int]:
    """How many of ours belong to each mineral line. near: whole Banshees at each of them, by their hit points.

    Two for a line, two for each Banshee if that is more, first where they are, then in the order given. One is enough for a Banshee that is
    nearly dead, and where none is. Against a healthy one it would only be shot."""
    out = [0] * len(near)
    for i in sorted(range(len(near)), key=lambda i: -near[i]):
        need = math.ceil(config.LINE_GUARDS * near[i]) or config.LINE_GUARDS
        if guards >= need or guards and near[i] * config.LINE_GUARDS <= 1 or guards >= config.LINE_GUARDS:
            out[i] = min(guards, need)
            guards -= out[i]
    return out


# ------------------------------------------------------------------- bot --
class LineWatch:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self.on = config.LINEWATCH
        self.prey: frozenset[int] = frozenset()     # the Banshees nobody else has to care about
        self.formed = 0
        self._at: dict[int, int] = {}               # our Stalker -> tag of the nexus whose line it guards
        self._eyes: dict[int, int] = {}             # our Observer -> the same
        self._health: dict[int, float] = {}         # of each Banshee when we last saw it. The game says 0 while it is invisible
        self.short = False                          # a line has nobody, or only one

    # ------------------------------------------------- what we need --
    @per_step
    def known(self) -> int:
        """Banshees we have seen lately and not seen die."""
        if not self.on:
            return 0
        now = self.bot.time
        return sum(s.type_id is PREY and now - s.last_seen < config.LINE_MEMORY for s in self.bot.scouting.army_book.values())

    @per_step
    def lines(self) -> list[Unit]:
        """The nexuses whose probes need looking after, the most probes first. Those who fled from a line still belong to it: in the first
        version the pair and the Observer left with them, and the Banshee had our main for a minute."""
        bot, workers, known = self.bot, self.bot.workers, self.bot.safety.lines
        crew = {h.tag: known[h.tag].crew if h.tag in known else workers.closer_than(10, h).amount for h in bot.townhalls.ready}
        halls = [h for h in bot.townhalls.ready if crew[h.tag] >= config.LINE_PROBES and self.army.airwatch.mined(h)]
        return sorted(halls, key=lambda h: -crew[h.tag])

    def eyes_wanted(self) -> int:
        """Observers: one for each line while he has a Banshee."""
        return min(len(self.lines()), config.LINE_EYES) if self.known() else 0

    def place(self, hall: Unit) -> Point2:
        return self.army.airwatch.line(hall)

    def at(self, hall: Unit) -> int:
        """How many of ours guard this line."""
        return sum(h == hall.tag for h in self._at.values())

    # ------------------------------------------------------ the watch --
    def step(self, threats: Units) -> Units:
        """Orders for the pairs. Returns the threats that are left for everybody else."""
        self.prey, self.short = frozenset(), False
        lines = self.lines() if self.known() else []
        if not lines:
            self._dismiss()
            return threats
        banshees = [e for e in self.bot.enemy_units.of_type(PREY) if not e.is_hallucination]
        self._health.update({e.tag: e.health for e in banshees if e.health > 0})
        near = [sum(self._health.get(e.tag, BANSHEE_HEALTH) / BANSHEE_HEALTH for e in banshees if e.distance_to(self.place(h)) < config.LINE_NEAR)
                for h in lines]
        self._choose(lines, near, threats)
        for hall in lines:
            pair = [u for u in self._watch() if self._at.get(u.tag) == hall.tag]
            self._guard(pair, self.place(hall), threats)
        guarded = [self.place(h) for h in lines if self.at(h)]
        self.short = any(self.at(h) < config.LINE_GUARDS for h in lines)
        self.prey = frozenset(e.tag for e in banshees if guarded and (e.position.closest(guarded)).distance_to(e) < config.LINE_OURS)
        return threats.tags_not_in(self.prey)

    def _watch(self) -> Units:
        return self.army.units().filter(lambda u: self.army.detached.get(u.tag) == ROLE)

    def _dismiss(self) -> None:
        for tag in [t for t, r in self.army.detached.items() if r == ROLE]:
            del self.army.detached[tag]
        self._at = {}

    def _choose(self, lines: list[Unit], near: list[float], threats: Units) -> None:
        """Who guards which line: whoever does already, then the closest ones that are fit. Sentries only where Stalkers are missing."""
        army, bot = self.army, self.bot
        free = {u.tag: u for u in army.units() if u.type_id in (U.STALKER, U.SENTRY) and army.detached.get(u.tag) in (None, "guard", ROLE)
                and u.health + u.shield >= (config.LINE_UNFIT if u.tag in self._at else config.LINE_FIT)}
        wanted = pairs(len(free), near)
        if self._front_in_need(threats, sum(wanted) * army.value(list(free.values())) / max(len(free), 1)):
            wanted = [n if there else 0 for n, there in zip(wanted, near)]
        before, self._at = self._at, {}
        for i in sorted(range(len(lines)), key=lambda i: -near[i]):
            spot, tag = self.place(lines[i]), lines[i].tag
            for u in sorted(free.values(), key=lambda u: u.distance_to(spot) + (config.LINE_SENTRY if u.type_id is U.SENTRY else 0.0)
                            - (config.LINE_KEEP if before.get(u.tag) == tag else 0.0))[:wanted[i]]:
                if u.distance_to(spot) < config.LINE_CALL:
                    self._at[u.tag] = tag
                    del free[u.tag]
        for tag in [t for t, r in army.detached.items() if r == ROLE and t not in self._at]:
            del army.detached[tag]
        bot.early.guards -= set(self._at)
        for tag in self._at:
            army.detached[tag] = ROLE
        if self._at and not before:
            self.formed += 1
            log.info("[%s] line watch: he has %d banshees, %s of ours at our mineral lines", bot.time_formatted, self.known(),
                     "+".join(str(self.at(h)) for h in lines))

    def _front_in_need(self, threats: Units, pairs: float) -> bool:
        """Those who are left without the pairs, which are worth so much, would lose against the ground army at our bases."""
        army = self.army
        front = army.airwatch.front([e for e in threats if not e.is_flying])
        home = army.value([u for u in army.units() if army.detached.get(u.tag) in (None, "homeguard", "guard", ROLE)])
        return front > config.LINE_FRONT * (home - pairs)

    def _guard(self, pair: list[Unit], spot: Point2, threats: Units) -> None:
        """They shoot at what comes near the line, and don't leave it. While nobody can see a Banshee they keep out of its range."""
        army = self.army
        foes = [e for e in threats if e.distance_to(spot) < (config.LINE_REACH if e.is_flying else config.LINE_REACH_GROUND)]
        open_ones = Units([e for e in foes if e.can_be_attacked], self.bot)
        hidden = [e for e in foes if not e.can_be_attacked]

        def control(u: Unit) -> None:
            unseen = min(hidden, key=u.distance_to, default=None)
            if unseen is not None and u.distance_to(unseen) < config.LINE_HIDE:
                u.move(army._way_out(u, hidden, 4.0) or u.position.towards(unseen.position, -4))
            elif open_ones and u.type_id is U.SENTRY:
                u.attack(open_ones.closest_to(u))
            elif open_ones:
                army.guard_attack(u, open_ones, spot)
            elif u.distance_to(spot) > LOOSE and unseen is None:
                u.move(spot)

        army._each(pair, control, spot)

    # ------------------------------------------------------- the eyes --
    def eyes(self, observers: Units) -> Units:
        """Sends an Observer to each line. Returns the others. Nothing while there are fewer than lines: then the one we have flies to
        where a Banshee is (Army.blind_spots)."""
        lines = self.lines() if self.known() else []
        if not lines or observers.amount < min(len(lines), config.LINE_EYES):
            self._eyes = {}
            return observers
        before, self._eyes = self._eyes, {}
        for hall in lines[:config.LINE_EYES]:
            spot = self.place(hall)
            o = min(observers, key=lambda o: o.distance_to(spot) - (config.LINE_KEEP if before.get(o.tag) == hall.tag else 0.0))
            self._eyes[o.tag] = hall.tag
            observers = observers.tags_not_in({o.tag})
            if o.distance_to(spot) > 1.0:
                o.move(spot)
        return observers
