"""Regroup: after a lost fight, wait for the next rounds of units and come back with a group that wins.

Why this exists: in several ladder losses of 2026-12-23 one big fight was lost with the economy still level, and then
every new unit walked into the winning army as it arrived. Against Blinkstep that went on for three minutes: 12 gateways
and 9,600 banked minerals fed 128 stalkers, never more than 24 at a time, to an army of about 45.

Waiting is not free: they take our bases meanwhile. Two earlier versions of this file waited whenever we were behind,
and did worse than feeding: near our bases, units that join one by one still kill about half of what they cost, which
is what a single fight at 0.8 to their 1 gives as well (square law). So this waits only when it changes the outcome:

- We can't win now (the whole army together is under REGROUP_BELOW of their main group), but with the units our
  gateways, money and supply allow we will be ahead (REGROUP_GO) within REGROUP_HORIZON seconds. Of 30 moments after a
  lost fight in 18 ladder games that was so in 6; see research/army-losses.md.
- Then everyone not yet fighting goes to one base out of their reach. New units warp in there.
- They go back together as soon as they are strong enough, or when waiting longer doesn't help any more.
- If the enemy comes to them they all fight at once, unless that is hopeless and another base is out of reach.
"""

from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.build_read import WORKERS
from bot.combat import Side, strength_ratio

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)
Pos = tuple[float, float]
GATE_COOLDOWN = 23.0          # seconds between two Stalkers of a warpgate
STALKER = Side(11.0, 160.0)   # dps (between unarmored and armored targets) and hit points with shields


# ---------------------------------------------------------------- decisions --
def reinforcements(seconds: float, gates: int, minerals: float, gas: float, income_m: float, income_g: float,
                   supply_left: float) -> int:
    """How many Stalkers we can add in this time: as many as gateways, money and supply allow. Incomes are per minute."""
    by_gates = gates * (1 + seconds / GATE_COOLDOWN) if seconds > 0 else 0
    by_money = min((minerals + income_m * seconds / 60) / 125, (gas + income_g * seconds / 60) / 50)
    return max(0, int(min(by_gates, by_money, supply_left / 2)))


def worth_waiting(now: float, later: list[float]) -> bool:
    """Weaker than them now, ahead of them soon: strength today and after the next rounds of units."""
    return now < config.REGROUP_BELOW and max(later, default=0.0) >= config.REGROUP_GO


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
        self._hope_at = -99.0                # last time the next rounds of units promised a win
        self._pause_until = -99.0            # we just stopped waiting: fight for a while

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
        if self._point is not None and not self.active:
            self._stop("the army does something else")
        if not self.on or now < config.REGROUP_FROM or not bot.townhalls.ready:
            return army, nobody
        foes = self._foes(threats)
        if not foes:
            self._stop("they are gone")
            return army, nobody
        gap = {u.tag: min(u.distance_to(e.position) for e in foes) for u in army}
        # Counting only the few in sight right now once walked 25 stalkers into the whole army: everyone seen lately counts.
        all_foes = [e for e in army_foes(self.army, self._focus) if e.type_id not in WORKERS]
        if self._point is None:
            if now < self._pause_until:
                return army, nobody
            ratio = self._ratio(list(army), all_foes)
            later = self.outlook(list(army), all_foes) if ratio < config.REGROUP_BELOW else []
            if not worth_waiting(ratio, later):
                self._weak_since = None
                return army, nobody
            # Sight jumps around: only a second of it counts.
            self._weak_since = now if self._weak_since is None else self._weak_since
            if now - self._weak_since < 1.0 or not self._move_on(army, foes):
                return army, nobody
            self._since = self._hope_at = now
            self.times, self._stand = self.times + 1, False
            log.info("[%s] regroup: strength %.2f now, %s after the next rounds, new units gather at (%.0f, %.0f)",
                     bot.time_formatted, ratio, " ".join(f"{r:.2f}" for r in later), *self._point)
            self._fighting = {t for t, d in gap.items() if d < config.REGROUP_LEAVE}
        else:
            self.seconds += now - self._at
        self._at = now
        self._fighting = {t for t, d in gap.items()
                          if d < (config.REGROUP_LEAVE if t in self._fighting else config.REGROUP_CONTACT)}
        here = army.closer_than(12, self._point)
        close = min(self._point.distance_to(e.position) for e in foes)
        if self._stand:
            self._stand = close < config.REGROUP_DISTANCE and bool(here)
        elif close < config.REGROUP_MOVE_ON or bot.townhalls.ready.closest_distance_to(self._point) > 6:
            # They are coming for us, or the base we met at is gone.
            self._stand = self._ratio(list(here), all_foes) >= config.REGROUP_STAND
            if not self._stand and not self._move_on(here or army, foes):
                self._stop("nowhere to go")
                self._pause_until = now + config.REGROUP_PAUSE
                return army, nobody
            if self._stand:
                log.info("[%s] regroup: %d units stand and fight at (%.0f, %.0f)", bot.time_formatted, here.amount, *self._point)
        front = army.tags_in(self._fighting)
        rest = army.tags_not_in(self._fighting)
        ready = here.tags_not_in(self._fighting)
        together = list(ready) + list(front)
        ratio, whole = self._ratio(together, all_foes), self._ratio(list(army), all_foes)
        later = self.outlook(list(army), all_foes)
        if max(later) >= config.REGROUP_GO:
            self._hope_at = now
        if now - self._logged > 10:
            self._logged = now
            log.info("[%s] regroup: %d of %d waiting at (%.0f, %.0f), %d fighting, strength %.2f, all %.2f, soon %.2f", bot.time_formatted,
                     ready.amount, rest.amount, *self._point, front.amount, ratio, whole, max(later))
        over = None
        if ratio >= config.REGROUP_GO and ready.amount >= 0.7 * rest.amount:
            over = f"{ready.amount} units go back together, strength {ratio:.2f}"
        elif now - self._hope_at > 3.0:
            over = f"waiting no longer helps, {army.amount} units fight now, strength {whole:.2f}"
        elif now - self._since > config.REGROUP_PATIENCE:
            over = f"waited long enough, {army.amount} units fight now, strength {whole:.2f}"
        if over is not None:
            self._stop(over)
            self._pause_until = now + config.REGROUP_PAUSE
            return army, nobody
        # Probes of a base we are not holding mine elsewhere until it is safe again (Army.step() checks that).
        bot.economy.unsafe_bases |= {n.tag for n in bot.townhalls.ready
                                     if n.distance_to(self._point) > 14 and min(n.distance_to(e.position) for e in foes) < config.REGROUP_EVACUATE}
        if self._stand:
            near = {u.tag for u in here}
            return army.filter(lambda u: u.tag in near or u.tag in self._fighting), rest.tags_not_in(near)
        return front, rest

    def outlook(self, ours: list[Unit], foes: list[Unit]) -> list[float]:
        """How strong we will be against them after the next rounds of units, if nobody dies until then."""
        bot = self.bot
        gates = bot.structures.of_type({U.WARPGATE, U.GATEWAY}).ready.amount
        score = bot.state.score
        us, them = self.army._side(ours, foes), self.army._side(foes, ours)
        if not ours:
            them = Side(sum(12.0 for _ in foes), sum(e.health + e.shield for e in foes))
        out = []
        for seconds in range(15, int(config.REGROUP_HORIZON) + 1, 15):
            n = reinforcements(seconds, gates, bot.minerals, bot.vespene, score.collection_rate_minerals,
                               score.collection_rate_vespene, bot.supply_left)
            out.append(strength_ratio(us.plus(n * STALKER.dps, n * STALKER.hp), them))
        return out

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


class Packs:
    """New units follow a whole-army attack in groups. Sent off one by one, 120 of the 571 units we lost on the enemy's
    side in 19 ladder games died with at most two friends near."""

    def __init__(self, army: Army) -> None:
        self.army = army
        self.sent = 0
        self._out: set[int] | None = None     # our units that left with the attack or followed it, None between attacks

    def end(self) -> None:
        self._out = None

    def split(self, units: Units, rally: Point2) -> tuple[Units, Units]:
        """(the attack, units that wait at home until enough of them are there)."""
        if self._out is None:
            self._out = set(units.tags)       # the attack leaves now, with everyone
        late = units.tags_not_in(self._out)
        pack = late.closer_than(12, rally)
        if pack.amount >= config.ATTACK_PACK:
            self._out |= pack.tags
            self.sent += 1
            log.info("[%s] attack: %d more units follow the %d there", self.army.bot.time_formatted, pack.amount,
                     units.amount - late.amount)
            late = late.tags_not_in(pack.tags)
        return units.tags_in(self._out), late


def army_foes(army: Army, focus: Point2) -> list[Unit]:
    """Every enemy fighter seen near our side of the map lately, in sight or not. The dead are already taken out."""
    return army._enemies_around(focus, config.REGROUP_COUNT_RADIUS, memory=40.0)


def _middle(units: list[Unit]) -> Point2:
    n = len(units)
    return Point2((sum(u.position.x for u in units) / n, sum(u.position.y for u in units) / n))
