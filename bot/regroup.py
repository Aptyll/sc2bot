"""Regroup: when our army would join a fight at home in parts, it meets first and goes in together.

Why this exists: in several ladder losses of 2026-12-23 the army fought in pieces. Against yenniku (9:57) 11 units at home
fought 35 alone while 18 were on their way back, then the 18 came and lost as well; together we had more than they did.
After a lost fight the same happens with every round of new units.

Waiting is not free: they take our bases meanwhile, about 25 resources per second in 30 ladder moments. And units that
join one by one still kill nearly half of what they cost there. Earlier versions of this file waited whenever we were
behind, and did worse than feeding. So this compares the two in a small model of the fight (`fight`), about twice a second:

- Go now: everyone arrives when they arrive, new units round after round.
- Wait some seconds at one base out of their reach, then go together. Those already fighting stay in the fight.

It waits as long as that promises clearly more, and no longer than it first said unless more units do join. If the
enemy comes to the meeting place, everyone there fights at once, unless that is hopeless and another base is out of
reach.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable
from dataclasses import dataclass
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
SPEED = 4.13 / 1.25           # a Stalker, cells per second as the crow flies: paths are about a quarter longer
WAITS = (4, 8, 12, 16, 20, 25, 30, 40, 50, 60, 75)


# ---------------------------------------------------------------- decisions --
@dataclass(frozen=True)
class Part:
    """Some of our units. strength: compared with their whole group, which is 1."""
    strength: float
    to_fight: float        # seconds until they could join the fight directly
    to_point: float        # seconds to the meeting place
    engaged: bool = False  # in the fight already, they stay in it


def fight(arrivals: list[tuple[float, float]], growth: float = 0.0) -> tuple[float, float]:
    """(what we lose, what they lose) if our strength arrives as (seconds, strength). Theirs is 1 at the start and
    grows by `growth` per second.

    Losses follow the other side's strength to the power REGROUP_LAW - 1. With 2, the square law, small groups kill
    next to nothing. Near our bases new units killed 0.45 for each 1 lost (30 ladder moments): that is 1.5."""
    todo = sorted(arrivals)
    power, speed = config.REGROUP_LAW - 1, config.REGROUP_FIGHT_SPEED
    ours, lost, theirs, killed, i = 0.0, 0.0, 1.0, 0.0, 0
    for t in range(150):
        while i < len(todo) and todo[i][0] <= t:
            ours += todo[i][1]
            i += 1
        if ours > 0:
            hit, back = min(ours, speed * theirs ** power), min(theirs, speed * ours ** power)
            ours, lost, theirs, killed = ours - hit, lost + hit, theirs - back, killed + back
        if theirs <= 0.01 or ours <= 0 and i == len(todo):
            break
        theirs += growth
    return lost, killed


def side_by_side(arrivals: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Units that get there within a few seconds of each other are one group. Counted one by one, those in front of a
    crowd look like small groups that die alone, and four more seconds "to arrive together" always look like a gain: in
    one test game 23 units stood at the meeting point for 37 seconds, waiting for nobody, and a base died."""
    out: list[tuple[float, float]] = []
    for at, strength in sorted(arrivals):
        if out and at - out[-1][0] <= config.REGROUP_TOGETHER:
            out[-1] = (out[-1][0], out[-1][1] + strength)
        else:
            out.append((at, strength))
    return out


def best_wait(parts: list[Part], new: list[tuple[float, float]], back: float, their_value: float,
              our_value: float) -> tuple[float, float]:
    """(seconds until the group leaves the meeting place, what that gains over going now in resources).

    new: rounds of new units as (seconds, strength). back: seconds from the meeting place to the fight.
    our_value: what one unit of our strength costs."""
    def result(wait: float) -> float:
        arrivals = [(0.0 if p.engaged else p.to_fight if wait == 0 else max(wait, p.to_point) + back, p.strength) for p in parts]
        arrivals += [(max(wait, at) + back if wait else at + min(back, 5.0), strength) for at, strength in new]
        # A lone reaper is not followed by 20 resources a second. Counted like that, "wait until more of them are here to be killed"
        # looked like a gain of 1,064, and 23 units left the base it stood in to meet at another one.
        lost, killed = fight(side_by_side(arrivals), config.REGROUP_THEIR_GROWTH / max(their_value, config.REGROUP_ARMY))
        return killed * their_value - lost * our_value - config.REGROUP_BASE_COST * wait

    now = result(0)
    wait = max(WAITS, key=result)
    gain = result(wait) - now
    walking = sorted((p.to_point, p.strength) for p in parts if not p.engaged)
    there, most = 0.0, config.REGROUP_MOST * sum(strength for _, strength in walking)
    for at, strength in walking:
        there += strength
        if there >= most:
            return max(float(wait), at), gain       # not before most of them are at the meeting place
    return float(wait), gain


def reinforcements(seconds: float, gates: int, minerals: float, gas: float, income_m: float, income_g: float,
                   supply_left: float) -> int:
    """How many Stalkers we can add in this time: as many as gateways, money and supply allow. Incomes are per minute."""
    by_gates = gates * (1 + seconds / GATE_COOLDOWN) if seconds > 0 else 0
    by_money = min((minerals + income_m * seconds / 60) / 125, (gas + income_g * seconds / 60) / 50)
    return max(0, int(min(by_gates, by_money, supply_left / 2)))


def passes(a: Pos, b: Pos, p: Pos) -> float:
    """How close the straight way from a to b comes to p."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = dx * dx + dy * dy
    t = 0.0 if length == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length))
    return math.dist((a[0] + t * dx, a[1] + t * dy), p)


def meeting_base(bases: list[Pos], enemy: list[Pos], ours: list[tuple[Pos, float]]) -> int | None:
    """Index of the base to gather at: out of their reach, a short way for everyone (ours: position and weight of each
    part), and nobody has to pass them. None: there is no such base."""
    middle = (sum(e[0] for e in enemy) / len(enemy), sum(e[1] for e in enemy) / len(enemy))
    total = sum(w for _, w in ours) or 1.0
    best, best_score = None, -math.inf
    for i, b in enumerate(bases):
        away = min(math.dist(b, e) for e in enemy)
        if away < config.REGROUP_DISTANCE:
            continue
        past = sum(w for p, w in ours if math.dist(p, middle) > 10 and passes(p, b, middle) < 9) / total
        score = 0.3 * min(away, config.REGROUP_FAR) - sum(w * math.dist(p, b) for p, w in ours) / total - 60 * past
        if past < 0.5 and score > best_score:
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
        self._good_since: float | None = None    # waiting looks better than going now since then
        self._focus: Point2 | None = None    # where their army was last
        self._fighting: set[int] = set()     # our units that are in the fight and stay in it
        self._stand = False                  # they came to us and there is nowhere better: everyone fights
        self._logged = -99.0
        self._plan: tuple[float, float] = (0.0, 0.0)     # (seconds to wait, gain) at the last look
        self._looked = -99.0
        self._worth_at = -99.0               # last time waiting longer promised something
        self._until = -99.0                  # what we wait for is here by then, or we go
        self._counted: set[int] = set()      # our units when that was said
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
        if not self.on or now < config.REGROUP_FROM or not army or not bot.townhalls.ready:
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
            self._fighting = {t for t, d in gap.items() if d < config.REGROUP_CONTACT}
            if now - self._looked > 0.4:
                self._looked = now
                point = self._pick(army, foes)
                self._plan = self._look(army, all_foes, point) if point is not None else (0.0, 0.0)
                # Sight jumps around: only a second of it counts.
                if point is None or self._plan[1] < config.REGROUP_GAIN + config.REGROUP_DOUBT * self._plan[0]:
                    self._good_since = None
                elif self._good_since is None:
                    self._good_since = now
                elif now - self._good_since >= 0.8:
                    self._point, self._since, self._at, self._worth_at = point, now, now, now
                    self._until, self._counted = now + self._plan[0], army.tags
                    self.times, self._stand = self.times + 1, False
                    log.info("[%s] regroup: %d units meet at (%.0f, %.0f), %d stay in the fight, about %.0f s, worth %.0f",
                             bot.time_formatted, army.amount - len(self._fighting), *point, len(self._fighting), *self._plan)
            if self._point is None:
                return army, nobody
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
            other = None if self._stand else self._pick(here or army, foes)
            if other is not None:
                self._point = other
            elif not self._stand:
                self._stop("nowhere to go")
                self._pause_until = now + config.REGROUP_PAUSE
                return army, nobody
            else:
                log.info("[%s] regroup: %d units stand and fight at (%.0f, %.0f)", bot.time_formatted, here.amount, *self._point)
        front, rest = army.tags_in(self._fighting), army.tags_not_in(self._fighting)
        ready = here.tags_not_in(self._fighting)
        if now - self._looked > 0.4:
            self._looked = now
            self._plan = self._look(army, all_foes, self._point)
        joined = army.tags_not_in(self._counted)
        if joined and self.army.value(joined) >= config.REGROUP_JOINED * self.army.value(army):
            self._until, self._counted = max(self._until, now + self._plan[0]), army.tags    # they do come: more may follow
        if self._plan[1] > 0:
            self._worth_at = now
        if now - self._logged > 5:
            self._logged = now
            log.info("[%s] regroup: %d of %d at (%.0f, %.0f), %d fighting, strength there %.2f, all %.2f, %.0f s more are worth %.0f",
                     bot.time_formatted, ready.amount, rest.amount, *self._point, front.amount,
                     self._ratio(list(ready) + list(front), all_foes), self._ratio(list(army), all_foes), *self._plan)
        over = None
        if now - self._worth_at > 1.0:
            over = "waiting longer gains nothing"
        elif now > self._until + config.REGROUP_LATE:
            over = "nobody else came"
        elif now - self._since > config.REGROUP_PATIENCE:
            over = "waited long enough"
        if over is not None:
            self._stop(f"{over}, {ready.amount} units go back together, strength {self._ratio(list(ready) + list(front), all_foes):.2f}")
            self._pause_until = now + config.REGROUP_PAUSE
            return army, nobody
        # Probes of a base we are not holding mine elsewhere until it is safe again (Army.step() checks that).
        bot.economy.unsafe_bases |= {n.tag for n in bot.townhalls.ready
                                     if n.distance_to(self._point) > 14 and min(n.distance_to(e.position) for e in foes) < config.REGROUP_EVACUATE}
        if self._stand:
            near = {u.tag for u in here}
            return army.filter(lambda u: u.tag in near or u.tag in self._fighting), rest.tags_not_in(near)
        return front, rest

    # ------------------------------------------------------------- looking ahead --
    def _look(self, army: Units, foes: list[Unit], point: Point2) -> tuple[float, float]:
        """(seconds to wait at `point`, what it gains over going now)."""
        a, bot = self.army, self.bot
        units = list(army) + (coming := self._coming_home())
        if not units or not foes:
            return 0.0, 0.0
        them = a._side(foes, units)
        if them.dps <= 0:
            return 0.0, 0.0         # nobody there can hurt us (Swarm Hosts whose locusts are out): nothing to wait for
        whole = strength_ratio(a._side(units, foes), them)
        value = a.value(units)
        near = [e for e in foes if e.distance_to(self._focus) < 16] or foes
        by_recall = config.RECALL_FULL if coming and a.recall.ready() else 0
        parts = []
        for u in units:
            seconds = [max(0.0, u.distance_to(self._focus) - 9) / SPEED, u.distance_to(point) / SPEED]
            if u.tag not in army.tags and by_recall > 0 and seconds[1] > 6:
                by_recall -= 1
                seconds = [6.0 + point.distance_to(self._focus) / SPEED, 6.0]
            parts.append(Part(whole * a.value([u]) / value, *seconds, u.tag in self._fighting))
        back = max(0.0, point.distance_to(self._focus) - 9) / SPEED
        gates = bot.structures.of_type({U.WARPGATE, U.GATEWAY}).ready.amount
        score, new, before = bot.state.score, [], 0
        stalker = strength_ratio(STALKER, them)
        for at in range(8, 90, 12):
            n = reinforcements(at, gates, bot.minerals, bot.vespene, score.collection_rate_minerals, score.collection_rate_vespene,
                               bot.supply_left)
            if n > before:
                new.append((float(at), (n - before) * stalker))
            before = n
        return best_wait(parts, new, back, a.value(near), value / whole if whole > 0 else 0.0)

    def _coming_home(self) -> list[Unit]:
        """Units of a strike on their way back: `army` doesn't have them yet."""
        strike = self.army.strike
        return list(strike.units()) if strike.going_home else []

    def _foes(self, threats: Units) -> list[Unit]:
        """Their main group at our bases, with those that stepped out of sight lately.

        The latter are units from an earlier step (`threats` may hold some too): measure distances between positions,
        never to the unit itself."""
        army = self.army
        fighters = [e for e in threats if e.type_id not in WORKERS]
        if fighters:
            self._focus = _middle(main_group(fighters, army.value))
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

    def _pick(self, units: Units, foes: list[Unit]) -> Point2 | None:
        """Where to gather, None if no base is out of their reach."""
        halls = [n.position for n in self.bot.townhalls.ready]
        free = [u for u in units if u.tag not in self._fighting] + self._coming_home()
        i = meeting_base(halls, [e.position for e in foes], [(u.position, 1.0) for u in free or units])
        if i is None:
            return None
        # Behind the nexus as seen from them, so they meet its shields before us.
        spot = halls[i].towards(_middle(foes), -3)
        return spot if self.bot.in_pathing_grid(spot) else halls[i].towards(self.bot.game_info.map_center, 4)

    def _stop(self, why: str) -> None:
        if self._point is not None:
            log.info("[%s] regroup over after %.0f s: %s", self.bot.time_formatted, self.bot.time - self._since, why)
        self._point = self._good_since = None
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

    def add(self, tags: set[int]) -> None:
        """These are out already."""
        if self._out is not None:
            self._out |= tags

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


def main_group(units: list[Unit], value: Callable[[list[Unit]], float]) -> list[Unit]:
    """The most valuable of the groups these units stand in. They may be from an earlier step: only positions count."""
    anchors = units[::max(1, len(units) // 8)]
    return max(([e for e in units if e.position.distance_to(a.position) < 13] for a in anchors), key=value, default=[])


def army_foes(army: Army, focus: Point2) -> list[Unit]:
    """Every enemy fighter seen near our side of the map lately, in sight or not. The dead are already taken out."""
    return army._enemies_around(focus, config.REGROUP_COUNT_RADIUS, memory=40.0)


def _middle(units: list[Unit]) -> Point2:
    n = len(units)
    return Point2((sum(u.position.x for u in units) / n, sum(u.position.y for u in units) / n))
