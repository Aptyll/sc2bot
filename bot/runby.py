"""Zealots that raid their bases while we are full and rich, but not strong enough to attack.

In 24 of our 55 ladder games of ten minutes or more we stood at full supply with 1,500 to 14,000 minerals in the bank for at least two
minutes: also in every game we lost after 18 minutes, and in the 45-minute tie. The big attack waited, because "they have more
army". At full supply the bank buys nothing, so waiting only helps them.

A Zealot costs nothing but minerals, and for every one that dies the gateways make a unit from the bank. So the Zealots walk to the base
that is furthest from their army, around that army, and kill the workers, then the townhall, then go on to the next base. They don't come
back. When their army comes for them they run to another base, and if there is none they go on hitting until they are dead.
"""

from __future__ import annotations

import logging
import math
from collections import Counter
from typing import TYPE_CHECKING

import numpy as np
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId as Up
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.build_read import LIFTED, TOWNHALLS, WORKERS
from bot.scouting import NOT_ARMY
from bot.split import gathered
from bot.strike import STATIC_GROUND, _middle

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)
Pos = tuple[float, float]

ROLE = "runby"              # in Army.detached
MINERAL_LINE = 9.0          # workers this close to the townhall are mining there
TOUCHING = 1.5              # an enemy this close to a Zealot, edge to edge, holds it up


# ------------------------------------------------------------------ pure --
def crowds(seen: list[tuple[Pos, float]], enough: float, near: float = 8.0) -> list[Pos]:
    """Where they stand in strength: every one of theirs with others around it that are worth `enough` together."""
    if not seen:
        return []
    at, worth = np.array([p for p, _ in seen], float), np.array([w for _, w in seen], float)
    close = np.hypot(*(at[:, None] - at[None]).transpose(2, 0, 1)) <= near
    return [(float(x), float(y)) for x, y in at[close @ worth >= enough]]


def base_score(reach: float | None, way: float, guards: float, static: int, inner: bool) -> float | None:
    """How good a base is for a raid, None: not at all.

    reach: how far the closest crowd of theirs is from it, None if we haven't seen one lately. way: how far we walk.
    guards: what stands next to it, in raids like this one. static: buildings there that shoot at us. inner: their main,
    behind everything else."""
    if reach is None:
        reach = config.RUNBY_REACH_UNKNOWN
    if math.isinf(way) or reach < config.RUNBY_HEAD_START:
        return None
    return min(reach, 80.0) - 0.2 * way - 15.0 * guards - 12.0 * static - (20.0 if inner else 0.0)


# ------------------------------------------------------------------- bot --
class Runby:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self.on = config.RUNBY
        self.times = 0
        self.goal: Point2 | None = None             # the base they go for, None: no raid at the moment
        self._way: list[Pos] = []                   # how they walk there
        self._left = False                          # on their way: from now on nobody calls them back
        self._since = 0.0
        self._waiting_since: float | None = None    # full and rich without an attack since then
        self._next = 0.0
        self._looked = 0.0
        self._along: dict[int, int] = {}                        # our unit -> how far along the way it is
        self._stood: dict[int, tuple[Point2, float]] = {}       # our unit -> where it stands, and since when
        self._near: dict[int, float] = {}                       # enemies around them -> what they cost
        self._sent = self._killed = 0.0
        self.lost = 0.0                                         # what our Zealots cost that died on a raid
        self._logged = -99.0

    def units(self) -> Units:
        tags = {t for t, r in self.army.detached.items() if r == ROLE}
        return self.army.units().tags_in(tags)

    def count_losses(self, alive: dict[int, str]) -> None:
        """alive: Army.detached without the dead. Zealots on a raid are meant to die: that is no war and no lost fight."""
        dead = sum(role == ROLE for tag, role in self.army.detached.items() if tag not in alive)
        if dead:
            self.lost += dead * self.bot.calculate_unit_value(U.ZEALOT).minerals

    def step(self, calm: bool) -> None:
        """calm: nobody attacks our bases, or nobody who matters."""
        if not self.on:
            return
        group = self.units()
        if self.goal is not None and not group:
            self._count_kills(group)
            self._over()
        if self.goal is None:
            if self._time_for_one(calm):
                self._start()
        elif not self._left:
            self._gather(group, calm)
        elif self.bot.time - self._since > config.RUNBY_SECONDS:
            self._release()
            self._over()
        else:
            self._count_kills(group)
            self._raid(group)

    # ---------------------------------------------------------------- start --
    def _time_for_one(self, calm: bool) -> bool:
        """Full and rich for a while, and all that time they had too much army for an attack of everyone. When one can leave, it
        needs the Zealots: with 6 of 41 units on a raid it turned round where it had won before."""
        from bot.army import Mode

        bot, army = self.bot, self.army
        # What the gateways leave free for other units is as good as taken.
        supply = bot.supply_used + army.held_supply() + army.immortal_supply()
        waiting = (calm and supply >= config.RUNBY_SUPPLY and bot.minerals >= config.RUNBY_BANK and army.mode is Mode.DEFEND
                   and army.strike.outnumbered and Up.CHARGE in bot.state.upgrades)
        if not waiting:
            self._waiting_since = None
            return False
        if self._waiting_since is None:
            self._waiting_since = bot.time
        wait = config.RUNBY_WAIT
        if not bot.scouting.army_located(config.RUNBY_LOCATED):
            wait += config.RUNBY_WAIT_UNSEEN        # the next scout finds them, and we walk around them
        return bot.time >= max(self._waiting_since + wait, self._next)

    def _start(self) -> None:
        bot, army = self.bot, self.army
        rally = army.rally_point()
        most = min(config.RUNBY_MOST, int(bot.minerals // config.RUNBY_BANK_EACH))
        home = army.units().of_type(U.ZEALOT).tags_not_in(army.detached).filter(lambda u: u.is_ready)
        team = sorted(home, key=lambda u: u.distance_to(rally))[:most]
        self._next = bot.time + config.RUNBY_LOOK_AGAIN
        if len(team) < config.RUNBY_MIN or not self._choose(rally, army.value(team)):
            return
        for u in team:
            army.detached[u.tag] = ROLE
        self._since, self._left = bot.time, False

    def _gather(self, group: Units, calm: bool) -> None:
        army, now = self.army, self.bot.time
        spot = army.rally_point()
        together = gathered([u.position for u in group], spot, config.RUNBY_TOGETHER, 0.8)
        if not calm or (together or now - self._since > config.RUNBY_GATHER) and not self._choose(spot, army.value(group)):
            self._release()
            self.goal = None
            return
        if not together and now - self._since <= config.RUNBY_GATHER:
            for u in group:
                u.move(spot)
            return
        self.times += 1
        self._left, self._since, self._looked = True, now, now
        self._sent, self._killed = army.value(group), 0.0
        self._near.clear()
        self._stood.clear()
        log.info("[%s] runby #%d: %d zealots walk %d cells to the base at (%.0f, %.0f), bank %d", self.bot.time_formatted, self.times,
                 group.amount, len(self._way), self.goal.x, self.goal.y, self.bot.minerals)

    def _release(self) -> None:
        for tag in [t for t, r in self.army.detached.items() if r == ROLE]:
            del self.army.detached[tag]

    def _over(self) -> None:
        now = self.bot.time
        if self._left:
            pays = self._killed >= config.RUNBY_PAYS * self._sent
            self._next = now + (config.RUNBY_PAUSE if pays else config.RUNBY_PAUSE_BAD)
            log.info("[%s] runby #%d is over after %.0f s: they killed %.0f and were worth %.0f", self.bot.time_formatted, self.times,
                     now - self._since, self._killed, self._sent)
        self.goal, self._left = None, False

    # ----------------------------------------------------------- where to --
    def _choose(self, start: Point2, worth: float) -> bool:
        """Set the base to go to and the way there, around every crowd of theirs that would stop a group worth this much."""
        sc, now = self.bot.scouting, self.bot.time
        seen = [(s.position, s.value) for s in sc.units.values()
                if s.type_id not in WORKERS and s.type_id not in NOT_ARMY and now - s.last_seen <= config.RUNBY_MEMORY]
        theirs = crowds(seen, config.RUNBY_CROWD * worth)
        halls = [s.position for s in sc.structures.values() if s.type_id in TOWNHALLS and s.type_id not in LIFTED]
        if not halls:
            return False
        # Whoever already stands next to them can't walk around them: then as far away as we are.
        ground = self.army.posts.ground.without(
            [(p, min(config.RUNBY_AVOID, math.dist(p, start) - 2.0)) for p in theirs])
        static = [s.position for s in sc.structures.values() if s.type_id in STATIC_GROUND]
        main = sc.enemy_main_guess
        best: tuple[float, Point2] | None = None
        looked = []
        for hall, way in zip(halls, ground.walks(start, halls)):
            reach = min((math.dist(p, hall) for p in theirs), default=None)
            guards = sum(value for p, value in seen if p.distance_to(hall) < config.RUNBY_GUARDS) / worth
            score = base_score(reach, way, guards, sum(p.distance_to(hall) < 10 for p in static), hall.distance_to(main) < 10)
            looked.append(f"({hall.x:.0f}, {hall.y:.0f}) {way:.0f} to walk, "
                          + ("no crowd seen" if reach is None else f"crowd {reach:.0f} away") + f", guards {guards:.1f}")
            if score is not None and hall == self.goal and start.distance_to(hall) > config.RUNBY_THERE:
                score += config.RUNBY_KEEP      # on the way there already
            if score is not None and (best is None or score > best[0]):
                best = score, hall
        if best is None and now - self._logged > 20:
            self._logged = now
            log.info("[%s] runby: no base to go to: %s", self.bot.time_formatted, "; ".join(looked))
        if best is None:
            return False
        self.goal, self._way = best[1], ground.walk_between(start, best[1])
        self._along.clear()
        return True

    # ------------------------------------------------------------ the raid --
    def _raid(self, group: Units) -> None:
        now = self.bot.time
        if now - self._looked >= config.RUNBY_LOOK_EVERY:
            self._looked = now
            self._look_around(group)
            if self.goal is None:
                return
        enemies = [e for e in self.bot.enemy_units if e.is_visible and e.can_be_attacked and not e.is_flying]
        workers = [e for e in enemies if e.type_id in WORKERS and e.distance_to(self.goal) < MINERAL_LINE]
        fighters = [e for e in enemies if e.type_id not in WORKERS and e.type_id not in NOT_ARMY]
        buildings = [s for s in self.bot.enemy_structures if not s.is_flying and s.distance_to(self.goal) < config.RUNBY_THERE]
        hunted: Counter[int] = Counter()
        busy = False
        for u in group:
            in_the_way = [e for e in fighters if u.distance_to(e) - u.radius - e.radius < TOUCHING]
            if in_the_way:
                u.attack(min(in_the_way, key=lambda e: e.health + e.shield))
                busy = True
            elif u.distance_to(self.goal) > config.RUNBY_THERE:
                self._walk(u)
                busy = True
            else:
                busy = self._hit(u, workers, buildings, hunted) or busy
        if not busy:
            self._go_on(group)

    def _hit(self, u: Unit, workers: list[Unit], buildings: list[Unit], hunted: Counter[int]) -> bool:
        """At their base: workers first, two of us for each, then the townhall, then what else stands there. False: nothing left."""
        free = [w for w in workers if hunted[w.tag] < 2]
        if free:
            prey = min(free, key=u.distance_to)
            hunted[prey.tag] += 1
        elif buildings:
            prey = min(buildings, key=lambda s: (s.type_id not in TOWNHALLS, u.distance_to(s)))
        elif u.distance_to(self.goal) > config.RUNBY_LOOK_CLOSER:
            prey = self.goal        # nothing in sight yet
        else:
            return False
        u.attack(prey)
        return True

    def _walk(self, u: Unit) -> None:
        """Along the way we planned, not the shortest one: that may lead through their army."""
        was, since = self._stood.get(u.tag, (None, 0.0))
        if was is None or u.distance_to(was) > 0.7:
            self._stood[u.tag] = u.position, self.bot.time
        elif self.bot.time - since > config.RUNBY_STUCK:
            u.attack(self.goal)         # a wall, or somebody we can't pass
            return
        if not self._way:
            u.move(self.goal)
            return
        i = self._along.get(u.tag, 0)
        i += min(range(len(self._way[i:i + 15])), key=lambda k: math.dist(self._way[i + k], u.position))
        self._along[u.tag] = i
        u.move(Point2(self._way[min(len(self._way) - 1, (i // 5 + 3) * 5)]))    # a new order every five cells

    def _look_around(self, group: Units) -> None:
        """Their army is here: run to another base, if there is one, unless the townhall is about to fall."""
        army = self.army
        middle = _middle(group)
        ours = army.value(group)
        ahead = self._in_the_way(middle, ours)
        if not ahead and army.value(army._enemies_around(middle, config.RUNBY_AVOID, memory=3.0)) <= config.RUNBY_LEAVE * ours:
            return
        hall = [s for s in self.bot.enemy_structures if s.type_id in TOWNHALLS and s.distance_to(self.goal) < 3 and s.is_visible]
        if hall and middle.distance_to(self.goal) < config.RUNBY_THERE and hall[0].health_percentage < config.RUNBY_FINISH:
            return
        before = self.goal
        if self._choose(middle, ours):
            if self.goal != before:
                log.info("[%s] runby #%d: their army is here, on to (%.0f, %.0f)", self.bot.time_formatted, self.times, self.goal.x, self.goal.y)
        elif ahead:
            log.info("[%s] runby #%d: no way around their army, back home", self.bot.time_formatted, self.times)
            self._release()
            self._over()

    def _in_the_way(self, middle: Point2, ours: float) -> bool:
        """Does an army of theirs that we saw a moment ago stand on the rest of the way, or beside it? The way was planned around them,
        but they walk too: 12 Zealots once ran into a whole Terran army that a scout had in sight, and died for 50 resources."""
        if not self._way or middle.distance_to(self.goal) < config.RUNBY_THERE:
            return False
        sc, now = self.bot.scouting, self.bot.time
        seen = [(s.position, s.value) for s in sc.units.values()
                if s.type_id not in WORKERS and s.type_id not in NOT_ARMY and now - s.last_seen <= config.RUNBY_SEEN_AHEAD]
        done = max(self._along.values(), default=0)
        ahead = self._way[done:done + config.RUNBY_AHEAD:3]
        for p in crowds(seen, config.RUNBY_LEAVE * ours):
            # Close to one already, no way keeps the full distance (see _choose): it only has to lead away.
            keep = min(config.RUNBY_AVOID - 1.0, math.dist(p, middle) - 3.0)
            if any(math.dist(p, q) < keep for q in ahead):
                return True
        return False

    def _go_on(self, group: Units) -> None:
        """Nothing left here: the next base, or any building of theirs, or wherever they started."""
        army = self.army
        middle = _middle(group)
        if self._choose(middle, army.value(group)):
            log.info("[%s] runby #%d: %d zealots go on to (%.0f, %.0f)", self.bot.time_formatted, self.times, group.amount,
                     self.goal.x, self.goal.y)
            return
        left = [s.position for s in self.bot.scouting.structures.values() if s.type_id not in LIFTED]
        self.goal, self._way = min(left, key=middle.distance_to, default=self.bot.scouting.enemy_main_guess), []

    def _count_kills(self, group: Units) -> None:
        """What died around them, for the log and for how soon the next raid leaves."""
        self._killed += sum(self._near[t] for t in self._near.keys() & self.bot.state.dead_units)
        self._near.clear()
        if not group:
            return
        bot, middle = self.bot, _middle(group)
        for e in [*bot.enemy_units, *bot.enemy_structures]:
            if e.distance_to(middle) < 12:
                cost = bot.calculate_unit_value(e.type_id)
                self._near[e.tag] = cost.minerals + cost.vespene
