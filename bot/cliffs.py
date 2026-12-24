"""Meet an army that stands behind a cliff in one piece.

Some of our bases lie on a plateau with two entrances, like the 4th one on Ley Lines. An army below its cliff is about
20 cells away in a straight line and 40 on foot, whichever way round. Sent to meet it, some of our units took the left
way and the rest the right one. In a test game 11 and then 32 of ours met the same 43 Terrans like that: 7,050 lost for
2,475, with the bigger army. The ladder loss to Vesper had it too (2026-12-23, 14:22).

So while a cliff is between their army and ours, and we are defending:

- They can't walk into a base yet: the whole army holds the base they are closest to on foot. It shoots what comes in
  range, and nobody runs round after a target. This lasts CLIFF_SECONDS at most.
- We have to go there all the same, because they shell the base or are in it: everybody takes the same way round.

bot/army.py asks once per step (`look`) and gives the orders (`_micro`).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from sc2.position import Point2
from sc2.units import Units

from bot import config
from bot.build_read import WORKERS
from bot.regroup import main_group

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Plan:
    """What the army does about the group on the other side."""
    hold: bool                  # wait for them at a base; else go round
    goal: Point2                # that base, or the next point on the way
    them: Point2                # the middle of their group
    behind: frozenset[int]      # tags of the enemies a unit of ours would have to run round for


def is_behind(straight: float, on_foot: float, was: bool = False) -> bool:
    """Is a cliff in between, or only a bend in the way? was: there was one a moment ago, so a little less is enough."""
    slack = config.CLIFF_SLACK if was else 1.0
    return on_foot >= slack * config.CLIFF_LEAST and on_foot > slack * (config.CLIFF_DETOUR * straight + config.CLIFF_EXTRA)


def middle(units: list) -> Point2:
    """Where the unit in the middle of a group stands. The average of their places can lie on the other side of a cliff:
    in a test game on Ultralove that stopped 40 units on an open road (8:02)."""
    center = Point2.center([u.position for u in units])
    return min((u.position for u in units), key=center.distance_to)


class Cliffs:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self.on = config.CLIFFS
        self.plan: Plan | None = None
        self.times = 0                          # armies we waited for
        self._looked = -99.0
        self._since = self._last = -99.0        # first and last look at this army behind a cliff
        self._via: tuple[Point2, float] | None = None       # the point on the way round we are walking to, until when

    def look(self, army: Units) -> Plan | None:
        """None: no cliff in between, or nobody there. Two searches over the map (6 ms), so not at every step."""
        now = self.bot.time
        if not self.on or now < config.CLIFF_FROM:
            return None
        if now - self._looked >= config.CLIFF_EVERY:
            if now - self._looked > config.CLIFF_FORGET:
                self.plan = None
            before, self._looked = self.plan, now
            self.plan = self._look(army)
            if before is not None and before.hold and self.plan is None:
                log.info("[%s] cliff: no longer in between after %.0f s", self.bot.time_formatted, now - self._since)
        return self.plan

    def _look(self, army: Units) -> Plan | None:
        bot, now, value = self.bot, self.bot.time, self.army.value
        us = main_group(list(army), value)
        if len(us) < config.CLIFF_MIN_UNITS or not bot.townhalls:
            return None
        here = middle(us)
        near = [e for e in self.army._enemies_around(here, config.CLIFF_NEAR, memory=config.CLIFF_MEMORY)
                if not e.is_flying and e.type_id not in WORKERS]
        them = main_group(near, value)
        if not them or value(them) < config.CLIFF_MIN_VALUE:
            return None
        there = middle(them)
        ground = self.army.posts.ground
        from_them = ground.map.distance(there)
        was = self.plan is not None
        cut_off = [u for u in us if is_behind(u.position.distance_to(there), ground._at(from_them, u.position), was)]
        if value(cut_off) < config.CLIFF_SHARE * (config.CLIFF_SLACK if was else 1.0) * value(us):
            return None
        from_us = ground.map.distance(here)
        behind = frozenset(e.tag for e in near
                           if is_behind(here.distance_to(e.position), ground._at(from_us, e.position), was=True))
        base = min((n.position for n in bot.townhalls), key=lambda p: ground._at(from_them, p))
        if now - self._last > config.CLIFF_FORGET:
            self._since = now
        self._last = now
        shelled = any(e.position.distance_to(base) < e.ground_range + 3 for e in them)
        hold = (not shelled and ground._at(from_them, base) >= config.CLIFF_DOOR
                and now - self._since < config.CLIFF_SECONDS)
        if self.plan is None or self.plan.hold != hold:
            self.times += hold
            log.info("[%s] cliff: %d of theirs (%.0f) at (%.0f, %.0f) are %.0f away and %.0f on foot, %d of ours %s (%.0f, %.0f)",
                     bot.time_formatted, len(them), value(them), *there, here.distance_to(there), ground._at(from_them, here), len(us),
                     "wait at the base" if hold else "go round together from", *(base if hold else here))
        if hold:
            self._via = None
            return Plan(True, base.towards(there, config.CLIFF_BEFORE_BASE), there, behind)
        return Plan(False, self._next_point(here, there), there, behind)

    def _next_point(self, here: Point2, there: Point2) -> Point2:
        """A bit ahead on the way round, the same point for everybody. Kept until we are there: when both ways are about
        equally long, the shorter one changes with every step they take."""
        now = self.bot.time
        if self._via is None or now > self._via[1] or here.distance_to(self._via[0]) < config.CLIFF_STEP / 2:
            path = self.army.posts.ground.walk_between(here, there)
            ahead = Point2(path[min(config.CLIFF_STEP, len(path) - 1)]) if path else there
            self._via = ahead, now + config.CLIFF_VIA_SECONDS
        return self._via[0]
