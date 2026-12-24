"""One Bunker beside our natural: see it while it is built, kill its builder, and keep our second nexus.

Why this exists (2026-12-24): BenBotBC, one of the ten best bots of the ladder, let an SCV wait beside our natural in a test match.
It began a Bunker there at 1:21, six seconds after our nexus, and nobody saw it. At 1:36 "their main is too empty" was read as
hidden barracks and the nexus was cancelled. The next one stood at 5:42 instead of 2:26. In practice games one Marine in such a
Bunker kept us on one base until after 4:15, with 24 probes.

- **The read** (bot/build_read.py, Signal.BUNKER). A Bunker beside us and a barracks at their home: no hidden army. The nexus is
  neither held back nor cancelled.
- **The look** (here). The probe that placed our nexus stays there while an SCV waits beside it, or while a Terran's main looks
  empty: one barracks, no gas, no second base. A nexus that warps in sees hardly anything. That is one probe for half a minute.
- **The builder** (bot/rush.py `building_jobs`). A Bunker takes 29 s and the way from our main 10 s, so four probes have time to
  kill the SCV. Without one the Bunker is never finished.
- **A finished one** (bot/rush.py `clear_out`). One barracks fills it with one Marine every 18 s. The first four units kill it.
  We used to wait for seven, until 3:47.
"""

from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING

from sc2.position import Point2
from sc2.unit import Unit

from bot import config
from bot.build_read import WORKERS, looks_empty

if TYPE_CHECKING:
    from bot.rush import RushDefense

log = logging.getLogger(__name__)

STOP_SECONDS = 4.0
SIDES = (-1.2, 0.0, 1.2, 0.0)             # radians from the side of the nexus that has no minerals


def bunker_crew(time: float, barracks: int) -> float:
    """How many Marines can be in a Bunker beside us by now, if those barracks stand at their home."""
    return min(4.0, max(1.0, 1 + barracks * (time - config.BUNKER_FIRST_MARINE) / config.BUNKER_NEXT_MARINE))


def stops_around(natural: Point2, minerals: Point2) -> list[Point2]:
    """In front of the nexus from one side to the other and back. Nobody builds a Bunker behind the minerals."""
    front = math.atan2(natural.y - minerals.y, natural.x - minerals.x)
    return [Point2((natural.x + config.BUNKER_LOOK_RING * math.cos(front + a), natural.y + config.BUNKER_LOOK_RING * math.sin(front + a)))
            for a in SIDES]


class BunkerWatch:
    def __init__(self, rush: RushDefense) -> None:
        self.rush = rush
        self.bot = rush.bot
        self.tag: int | None = None                     # our probe that stays
        self._scv: tuple[Point2, float] | None = None   # where a worker of theirs was beside our natural, and when
        self._stops: list[Point2] = []
        self._stop, self._stop_since = 0, 0.0

    def step(self) -> None:
        bot = self.bot
        goal = self._goal() if config.BUNKER_WATCH and bot.natural is not None and bot.time < config.BUNKER_FOLLOW_UNTIL else None
        if goal is None:
            self._let_go()
            return
        probe = bot.workers.find_by_tag(self.tag) if self.tag is not None else None
        if probe is None:
            probe = self._who()
            if probe is None:
                return
            self.tag = probe.tag
            bot.reserved_workers.add(probe.tag)
            log.info("[%s] a probe stays at our natural: %s", bot.time_formatted,
                     "a worker of theirs is there" if self._scv is not None else "their main looks empty")
        if probe.distance_to(goal) > 1.0:
            probe.move(goal)

    def _goal(self) -> Point2 | None:
        """Where our probe should be, or None when there is nothing to watch, or enough to do for the probes who fight."""
        bot = self.bot
        if self.rush.building_jobs():
            return None                                 # it is the closest one, so it goes for the builder first
        race = bot.scouting.snapshot().race
        if race not in ("Terran", "Unknown"):
            return None
        there = [w.position for w in bot.enemy_units.of_type(WORKERS) if w.position.distance_to(bot.natural) < config.BUNKER_NEAR]
        if there:
            self._scv = min(there, key=bot.natural.distance_to), bot.time
        elif self._scv is not None and bot.time - self._scv[1] > config.BUNKER_SCV_MEMORY:
            self._scv = None
        if self._scv is not None:
            where = self._scv[0]
            return where.towards(bot.natural, min(2.5, where.distance_to(bot.natural)))
        if (race == "Terran" and bot.time < config.BUNKER_LOOK_UNTIL and bot.townhalls.closer_than(3, bot.natural)
                and bot.scouting.seen_main and looks_empty(bot.scouting.snapshot())):
            return self._next_stop()
        return None

    def _next_stop(self) -> Point2 | None:
        bot = self.bot
        if not self._stops:
            fields = bot.mineral_field.closer_than(10, bot.natural)
            if not fields:
                return None
            self._stops = [p for p in stops_around(bot.natural, fields.center) if bot.in_pathing_grid(p)]
            if not self._stops:
                return None
        probe = bot.workers.find_by_tag(self.tag) if self.tag is not None else None
        if probe is not None and probe.distance_to(self._stops[self._stop]) < 1.5 or bot.time - self._stop_since > STOP_SECONDS:
            self._stop, self._stop_since = (self._stop + 1) % len(self._stops), bot.time
        return self._stops[self._stop]

    def _who(self) -> Unit | None:
        """Only one that is there anyway, as a rule the one that has just placed our nexus."""
        from bot.rush import on_its_way_to_build

        bot = self.bot
        there = [w for w in bot.workers if w.tag not in bot.reserved_workers and not on_its_way_to_build(w)
                 and w.distance_to(bot.natural) < config.BUNKER_OURS]
        return min(there, key=lambda w: w.distance_to(bot.natural)) if there else None

    def _let_go(self) -> None:
        if self.tag is None:
            return
        self.bot.reserved_workers.discard(self.tag)
        probe = self.bot.workers.find_by_tag(self.tag)
        if probe is not None:
            probe.stop()                                # back to mining in the next step
        self.tag = None
