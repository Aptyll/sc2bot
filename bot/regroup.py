"""Regroup: after a lost fight, new units gather out of the enemy's reach and come back together.

Why this exists: in two of the ladder losses of 2026-12-23 one big fight was lost with the economy still level, and
then every new unit walked into the winning army as it arrived. Against Blinkstep that went on for three minutes:
12 gateways fed 128 stalkers, never more than 24 at a time, to an army of about 45. See research/army-losses.md.

The square law (bot/combat.py) says what that costs: five waves of a fifth of their size kill a fifth of their
strength, one wave of the same units together is an even fight.

This is narrower than the army protection in bot/combat.py (BULWARK_GATHER, off): it does nothing while the fight
can still be won, and nobody is pulled out of a fight.

- It starts when our whole army together is clearly weaker than the enemies at our bases (REGROUP_BELOW) and the
  last seconds of fighting went badly (bad_trade). Both, because against a clumsy attacker new units that join at once
  do fine whatever the numbers say, and leaving costs bases and probes.
- Everyone not yet fighting goes to one base out of their reach. New units warp in there, a strike comes home to it.
- They go back as one group once they are strong enough together. The bar drops with time, because waiting costs bases.
- If the enemy comes to them they all fight at once, unless that is hopeless and another base is out of reach.
"""

from __future__ import annotations

import logging
import math
from collections import deque
from typing import TYPE_CHECKING

from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.build_read import WORKERS
from bot.combat import strength_ratio

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)
Pos = tuple[float, float]


# ---------------------------------------------------------------- decisions --
def go_ratio(waited: float) -> float:
    """How strong the group must be to go back after `waited` seconds: from REGROUP_GO down to REGROUP_GO_LATE."""
    share = min(1.0, max(0.0, waited) / config.REGROUP_PATIENCE)
    return config.REGROUP_GO + (config.REGROUP_GO_LATE - config.REGROUP_GO) * share


def bad_trade(lost: float, killed: float) -> bool:
    """We lost a real part of the army lately and got little for it."""
    return lost >= config.REGROUP_LOST and killed < config.REGROUP_TRADE * lost


def passes(a: Pos, b: Pos, p: Pos) -> float:
    """How close the straight way from a to b comes to p."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = dx * dx + dy * dy
    t = 0.0 if length == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length))
    return math.dist((a[0] + t * dx, a[1] + t * dy), p)


def meeting_base(bases: list[Pos], enemy: list[Pos], ours: Pos) -> int | None:
    """Index of the base to gather at: out of their reach, not a long walk, and not past them. None: there is no such base.

    Far from them is better, because they take our bases one after the other, but beyond REGROUP_FAR it no longer matters."""
    middle = (sum(e[0] for e in enemy) / len(enemy), sum(e[1] for e in enemy) / len(enemy))
    best, best_score = None, -math.inf
    for i, b in enumerate(bases):
        away = min(math.dist(b, e) for e in enemy)
        if away < config.REGROUP_DISTANCE:
            continue
        if math.dist(ours, middle) > 10 and passes(ours, b, middle) < 10:
            continue
        score = min(away, config.REGROUP_FAR) - 0.3 * math.dist(ours, b)
        if score > best_score:
            best, best_score = i, score
    return best


# ------------------------------------------------------------------- control --
class Regroup:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self.on = config.REGROUP
        self._point: Point2 | None = None
        self.times = 0
        self.seconds = 0.0                   # spent regrouping in this game
        self._at = -99.0                     # last time split() ran
        self._since = -99.0
        self._weak_since: float | None = None
        self._focus: Point2 | None = None    # where their army was last
        self._fighting: set[int] = set()     # our units that are in the fight and stay in it
        self._stand = False                  # they came to us and there is nowhere better: everyone fights
        self._logged = -99.0
        self._scores: deque[tuple[float, float, float]] = deque()    # (time, army lost, units killed) of the last seconds

    @property
    def point(self) -> Point2 | None:
        """Where everyone gathers, None while not regrouping."""
        return self._point if self.bot.time - self._at < 1.0 else None

    @property
    def active(self) -> bool:
        return self.point is not None

    def split(self, army: Units, threats: Units) -> tuple[Units, Units]:
        """(units that fight, units that wait at `point`). Everyone fights while we are not regrouping."""
        nobody = army.filter(lambda u: False)
        bot, now = self.bot, self.bot.time
        lost, killed = self.recent_trade()
        if self._point is not None and not self.active:
            self._stop("the army does something else")
        if not self.on or now < config.REGROUP_FROM or not bot.townhalls.ready:
            return army, nobody
        foes = self._foes(threats)
        if not foes:
            self._stop("they are gone")
            return army, nobody
        gap = {u.tag: min(u.distance_to(e.position) for e in foes) for u in army}
        if self._point is None:
            if not bad_trade(lost, killed) or self._ratio(list(army), foes) >= config.REGROUP_BELOW:
                self._weak_since = None
                return army, nobody
            # Sight jumps around: only a second of it counts.
            self._weak_since = now if self._weak_since is None else self._weak_since
            if now - self._weak_since < 1.0 or not self._move_on(army, foes):
                return army, nobody
            self._since, self.times, self._stand = now, self.times + 1, False
            log.info("[%s] regroup: lost %.0f and killed %.0f in %.0f s, new units gather at (%.0f, %.0f)", bot.time_formatted,
                     lost, killed, config.REGROUP_WINDOW, *self._point)
            self._fighting = {t for t, d in gap.items() if d < config.REGROUP_LEAVE}
        else:
            self.seconds += now - self._at
        self._at = now
        self._fighting = {t for t, d in gap.items()
                          if d < (config.REGROUP_LEAVE if t in self._fighting else config.REGROUP_CONTACT)}
        here = army.closer_than(12, self._point)
        # Going back on the few we see right now walked 25 stalkers into the whole army: count everyone seen lately.
        all_foes = [e for e in army_foes(self.army, self._focus) if e.type_id not in WORKERS]
        close = min(self._point.distance_to(e.position) for e in foes)
        if self._stand:
            self._stand = close < config.REGROUP_DISTANCE
        elif close < config.REGROUP_MOVE_ON or bot.townhalls.ready.closest_distance_to(self._point) > 6:
            # They are coming for us, or the base we met at is gone.
            self._stand = self._ratio(list(here), all_foes) >= config.REGROUP_STAND or not self._move_on(here or army, foes)
            if self._stand:
                log.info("[%s] regroup: %d units stand and fight at (%.0f, %.0f)", bot.time_formatted, here.amount, *self._point)
        front = army.tags_in(self._fighting)
        rest = army.tags_not_in(self._fighting)
        ready = here.tags_not_in(self._fighting)
        ratio = self._ratio(list(ready) + list(front), all_foes)
        bar = go_ratio(now - self._since)
        if now - self._logged > 10:
            self._logged = now
            log.info("[%s] regroup: %d of %d waiting at (%.0f, %.0f), %d fighting, strength %.2f, go at %.2f", bot.time_formatted,
                     ready.amount, rest.amount, *self._point, front.amount, ratio, bar)
        if ratio >= bar and ready.amount >= 0.7 * rest.amount:
            self._stop(f"{ready.amount} units go back together, strength {ratio:.2f}")
            return army, nobody
        # Probes of a base we are not holding mine elsewhere until it is safe again (Army.step() checks that).
        bot.economy.unsafe_bases |= {n.tag for n in bot.townhalls.ready
                                     if n.distance_to(self._point) > 14 and min(n.distance_to(e.position) for e in foes) < config.REGROUP_EVACUATE}
        if self._stand:
            near = {u.tag for u in here}
            return army.filter(lambda u: u.tag in near or u.tag in self._fighting), rest.tags_not_in(near)
        return front, rest

    def recent_trade(self) -> tuple[float, float]:
        """(army value lost, value of units killed) in the last REGROUP_WINDOW seconds."""
        sc, now = self.bot.state.score, self.bot.time
        self._scores.append((now, sc.lost_minerals_army + sc.lost_vespene_army, sc.killed_minerals_army + sc.killed_vespene_army))
        while now - self._scores[0][0] > config.REGROUP_WINDOW:
            self._scores.popleft()
        first, last = self._scores[0], self._scores[-1]
        return last[1] - first[1], last[2] - first[2]

    def _foes(self, threats: Units) -> list[Unit]:
        """Their main group at our bases, with those that stepped out of sight lately.

        The latter are units from an earlier step: measure distances to their position, never to the unit itself."""
        army = self.army
        fighters = [e for e in threats if e.type_id not in WORKERS]
        if fighters:
            groups = [[e for e in fighters if e.distance_to(a) < 13] for a in fighters[::max(1, len(fighters) // 8)]]
            self._focus = _middle(max(groups, key=army.value))
        if self._focus is None:
            return []
        foes = [e for e in army._enemies_around(self._focus) if e.type_id not in WORKERS]
        if not foes:
            self._focus = None
        return foes

    def _ratio(self, ours: list[Unit], foes: list[Unit]) -> float:
        if not ours:
            return 0.0
        return strength_ratio(self.army._side(ours, foes), self.army._side(foes, ours))

    def _move_on(self, units: Units, foes: list[Unit]) -> bool:
        """Pick the base to gather at. False: none is out of their reach."""
        halls = [n.position for n in self.bot.townhalls.ready]
        ours = _middle(self.army._body(units)) if units else self.bot.start_location
        i = meeting_base(halls, [e.position for e in foes], ours)
        if i is None:
            return False
        # Behind the nexus as seen from them, so they meet its shields before us.
        self._point = halls[i].towards(_middle(foes), -3)
        if not self.bot.in_pathing_grid(self._point):
            self._point = halls[i].towards(self.bot.game_info.map_center, 4)
        return True

    def _stop(self, why: str) -> None:
        if self._point is not None:
            log.info("[%s] regroup over after %.0f s: %s", self.bot.time_formatted, self.bot.time - self._since, why)
        self._point = self._weak_since = None
        self._fighting = set()
        self._stand = False


def army_foes(army: Army, focus: Point2) -> list[Unit]:
    """Every enemy fighter seen near our side of the map lately, in sight or not. The dead are already taken out."""
    return army._enemies_around(focus, config.REGROUP_COUNT_RADIUS, memory=40.0)


def _middle(units: list[Unit]) -> Point2:
    n = len(units)
    return Point2((sum(u.position.x for u in units) / n, sum(u.position.y for u in units) / n))
