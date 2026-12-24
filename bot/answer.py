"""Who goes where when our bases are attacked: the army meets their army, a few units meet each raid.

The whole army used to walk at one enemy, the one closest to the middle of our bases. A single zergling in the
natural was enough: every stalker without a target in range turned its back on the real fight and ran for it.
We saw that in at least five lost ladder games (research/fight-choices.md). In staged fights the same army
killed 2.4 for every 1 it lost with the enemy army as its target, and 0.7 with a target behind it.

Every step:

1. Enemies that stand together are one group (`split_groups`).
2. The army goes to the biggest one. It keeps that choice until another group is clearly bigger, and it does not
   turn round for a raid when the big group steps out of sight for a moment.
3. Every smaller group gets the nearest units, worth `ANSWER_SQUAD` times as much as the group, as long as the
   army can spare them.
4. A few in front of our army, while we don't know where theirs is, may be its front, and a few behind the big group belong to it
   (`Answer._front`): nobody is sent there as long as they don't get at anything of ours.

Before 6:30 the same holds as soon as we have ANSWER_EARLY_UNITS units (`Answer.early`).

The functions at the top are plain numbers, so they are unit tested. bot/army.py (`step`) and bot/posts.py (one half
of the army) call `Answer.send`, which gives the squads their orders and returns the rest with its target.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence, Set
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config, locusts
from bot.combat import strength_ratio
from bot.drops import TRANSPORTS
from bot.flak import SHOOTERS

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)

EARLY = -2          # the key under which Answer.front remembers its choice
# Never sent after a raid: they can't shoot, or are too slow or too valuable to be on their own.
STAY = {U.SENTRY, U.HIGHTEMPLAR, U.OBSERVER, U.WARPPRISM, U.WARPPRISMPHASING, U.COLOSSUS, U.DISRUPTOR}


def split_groups(points: Sequence[tuple[float, float]], link: float) -> list[list[int]]:
    """Indices of the points that stand together: each is within `link` of another one of its group."""
    if not points:
        return []
    p = np.asarray(points, dtype=float)
    near = np.hypot(p[:, None, 0] - p[None, :, 0], p[:, None, 1] - p[None, :, 1]) < link
    left = np.ones(len(p), dtype=bool)
    groups = []
    for i in range(len(p)):
        if not left[i]:
            continue
        inside = np.zeros(len(p), dtype=bool)
        inside[i] = True
        while True:
            grown = near[inside].any(axis=0)
            if (grown == inside).all():
                break
            inside = grown
        left &= ~inside
        groups.append([int(k) for k in np.nonzero(inside)[0]])
    return groups


def pick_main(values: Sequence[float], was_main: int | None, touching: Sequence[float]) -> int:
    """Index of the group the army goes for: the most valuable one.

    was_main: the group it went for a moment ago, if it is still there. touching: share of our army that already
    fights each group. Both count in a group's favour, so the army doesn't turn round for a small difference.
    """
    def weight(i: int) -> float:
        w = values[i] * (1.0 + config.ANSWER_TOUCHING * touching[i])
        return w * config.ANSWER_KEEP if i == was_main else w

    return max(range(len(values)), key=weight)


def squad_budget(ours: float, main: float) -> float:
    """How much of our army (in resources) may leave for the raids while the biggest group is still there.

    Only what goes beyond a comfortable win over it. A small share used to be free to go in any case: in an even fight of
    19 against 23, one to three units left 13 times in 46 seconds for a single Stalker, right past their army. Probes run
    from a raid by themselves (bot/probe_safety.py).
    """
    return max(0.0, ours - config.ANSWER_RESERVE * main)


def touching_share(ours: np.ndarray, group: np.ndarray, distance: float) -> float:
    """Share of our units that stand within `distance` of someone in the group."""
    if not len(ours) or not len(group):
        return 0.0
    gap = np.hypot(ours[:, None, 0] - group[None, :, 0], ours[:, None, 1] - group[None, :, 1])
    return float((gap.min(axis=1) < distance).mean())


def xy(units: Sequence[Unit]) -> np.ndarray:
    return np.array([(u.position.x, u.position.y) for u in units], dtype=float).reshape(-1, 2)


def squad_size(worth: Sequence[float], group: float, budget: float) -> int:
    """How many of our units go to a small group. worth: what each is worth, the first to go first. 0: leave it for now.

    Enough for a cheap win if we can spare them, at least enough to win. Fewer would only be fed to it one by one,
    then it is better to win the big fight first.
    """
    total, enough, rich = 0.0, 0, 0
    for n, w in enumerate(worth, start=1):
        if total >= budget:
            break
        total += w
        if not enough and total >= config.ANSWER_SQUAD * group:
            enough = n
        if total >= config.ANSWER_SQUAD_RICH * group:
            rich = n
            break
    return rich or enough


@dataclass
class Answered:
    """What is left of the army after the squads went, and where it should go."""
    rest: Units
    spot: Point2 | None      # the enemy closest to home in the group the army deals with; None: only raids, stay in position
    target: Point2 | None    # the one of that group closest to the army
    group: Units | None = None      # that group


@dataclass
class _Memory:
    """What we decided a moment ago, for the whole army or for one half of it."""
    main: set[int] = field(default_factory=set)               # tags of the group the army went for
    main_value: float = 0.0
    main_seen: float = -99.0
    squads: list[tuple[set[int], set[int], int]] = field(default_factory=list)   # (enemy tags, our tags, number)


class Answer:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self.enabled = config.ANSWER
        self._memory: dict[int, _Memory] = {}
        self.squads_sent = 0

    @property
    def on(self) -> bool:
        return self.enabled and self.bot.time >= config.ANSWER_FROM

    def early(self, ours: Units) -> bool:
        """Before ANSWER_FROM, once we are more than a handful: does `send` decide for these already?

        One zergling that ran past our third base and our natural into our main had all 13 stalkers behind it (5:47 to 6:03 against
        Atlas), while three zealots stood in front alone against 14 others. In that game the whole army followed one to four zerglings
        for 58 of the 70 seconds with enemies near our bases."""
        return (self.enabled and not self.on and 0 < config.ANSWER_EARLY_UNITS <= len(ours)
                and not self.bot.macro.two_gates.above)        # then everybody waits on top of our ramp

    def send(self, ours: Units, threats: Units | list[Unit], home: Point2, rally: Point2, key: int = -1) -> Answered:
        """Send squads after the small groups, and say where everybody else goes.

        key: which half of the army this is, -1 for all of it.
        """
        army, now = self.army, self.bot.time
        mem = self._memory.setdefault(key, _Memory())
        foes = list(threats)
        groups = [[foes[i] for i in g] for g in split_groups([e.position for e in foes], config.ANSWER_LINK)]
        values = self._worth(groups)
        tags = [{e.tag for e in g} for g in groups]
        shared = [len(t & mem.main) for t in tags]
        was_main = shared.index(max(shared)) if max(shared) > 0 else None
        here = xy(ours)
        touching = [touching_share(here, xy(g), config.ANSWER_CONTACT) for g in groups]
        main: int | None = pick_main(values, was_main, touching)
        ours_value = army.value(ours)
        drop = config.ANSWER_SQUAD * values[main] <= config.DROP_RAID * ours_value and (
            army.drops.is_drop(groups[main]) or locusts.only_locusts(groups[main]))
        if drop or config.ANSWER_SQUAD_RICH * values[main] <= (config.ANSWER_RAID if self.on else config.ANSWER_EARLY_RAID) * ours_value:
            # Only raids. If their army was here a moment ago and just stepped out of sight, keep facing it.
            waiting = now - mem.main_seen < config.ANSWER_REMEMBER and values[main] < 0.5 * mem.main_value
            rest = self._squads(mem, ours, groups, values, tags, None, mem.main_value if waiting else 0.0, rally)
            if waiting and rest and not army._waits():
                return Answered(rest, rest.center, rest.center)
            return Answered(rest, None, None)
        mem.main, mem.main_value, mem.main_seen = tags[main], values[main], now
        rest = self._squads(mem, ours, groups, values, tags, main, values[main], rally)
        group = Units(groups[main], self.bot)
        landing = army.drops.goal(groups[main])
        if config.FLAK and all(e.is_flying for e in group):
            # Nobody walks under what he can't hit: 8 Zealots stood below a Banshee for 25 seconds.
            others = rest.filter(lambda u: u.type_id not in SHOOTERS)
            if others:
                army.stay(others, rally, group=key)
                rest = rest.tags_not_in(others.tags)
            if not rest:
                return Answered(rest, None, None)
        if landing is not None:
            return Answered(rest, landing, landing, group)
        return Answered(rest, group.closest_to(home).position, group.closest_to(rest.center if rest else rally).position, group)

    def front(self, ours: Units, threats: Units) -> Units:
        """Before ANSWER_FROM everybody goes for one group, against Terran the biggest: the one closest to the middle of our bases was
        a Banshee over our main, while two Cyclones shot the new stalkers in front of the natural one by one."""
        groups = split_groups([e.position for e in threats], config.ANSWER_LINK)
        if len(groups) < 2 or not ours:
            return threats
        mem = self._memory.setdefault(EARLY, _Memory())
        foes = [[threats[i] for i in g] for g in groups]
        shared = [len({e.tag for e in g} & mem.main) for g in foes]
        here = xy(ours)
        main = pick_main([self.army.value(g) for g in foes], shared.index(max(shared)) if max(shared) else None,
                         [touching_share(here, xy(g), config.ANSWER_CONTACT) for g in foes])
        mem.main = {e.tag for e in foes[main]}
        return Units(foes[main], self.bot)

    def _wins(self, squad: list[Unit], group: list[Unit]) -> bool:
        """By what they cost three stalkers beat eight zerglings 2.6 times. In a fight they are about as strong."""
        return strength_ratio(self.army._side(squad, group), self.army._side(group, squad)) >= config.ANSWER_EARLY_WINS

    def _same_army(self, ours: Sequence[Unit], main: list[Unit] | None, group: list[Unit], worth: float) -> bool:
        """Not a raid but a part of their army: most of it is out of sight, it stands beside the big group, or the way
        there leads past that. 4 of 19 units were once sent round the army that was beating us, to one Stalker behind it, and
        13 of 35 to one unit in front of an army of 49 (main is None: there is no big group in sight)."""
        if self._strength(group) < config.ANSWER_IN_SIGHT * worth:
            return True
        if main is None:
            return False
        a, b = xy(main), xy(group)
        gap = float(np.hypot(a[:, None, 0] - b[None, :, 0], a[:, None, 1] - b[None, :, 1]).min())
        if gap < config.ANSWER_BESIDE:
            return True
        if not ours:
            return False
        us, them, spot = (Point2.center([u.position for u in side]) for side in (ours, main, group))
        return spot.distance_to(them) < config.ANSWER_PAST and us.distance_to(spot) > us.distance_to(them)

    def _front(self, group: list[Unit], place: Point2, ours_value: float, facing: bool) -> bool:
        """These may be the first few of their whole army, coming at the place where ours stands, or the last few of it, while we face the
        others (facing): nobody is sent there, we wait for all of them.

        By then we have seen three units, and nothing of the other 56 for half a minute. In 180 practice games 143 of 558 squads went for a
        few that had an army behind them, and were alone with it. And as a push of 60 arrived, 11 of our 26 left for two groups that walked
        after it, 28 cells behind it, and met the push on their way."""
        army, bot = self.army, self.bot
        if not config.ANSWER_FRONTS or not self.on or not army._waits():
            return False
        if all(e.is_flying and e.type_id not in TRANSPORTS for e in group) or locusts.only_locusts(group) or army.drops.is_drop(group):
            return False
        first = min(group, key=lambda e: e.position.distance_to(place)).position
        if not facing and first.distance_to(place) > config.ANSWER_FRONT_NEAR:
            return False
        halls, ours = bot.townhalls, bot.structures
        if any(halls and halls.closest_distance_to(e.position) < config.ANSWER_FRONT_HALL
               or ours and ours.closest_distance_to(e.position) <= config.ANSWER_FRONT_BUILDING for e in group):
            return False        # they are after our probes, or already shoot at something of ours
        return army.judge.may_be_here(first) >= config.ANSWER_FRONT_SHARE * ours_value

    def _strength(self, group: list[Unit]) -> float:
        """What a group cost, with what is still inside its transports, and what its locusts count."""
        return self.army.value(group) + self.army.drops.inside(group) + locusts.worth(group)

    def total(self, foes: list[Unit], fought: Set[int] = frozenset()) -> float:
        """What these are worth together, with those we saw near them a moment ago, except for the ones being fought.

        Without locusts: whoever comes home from an attack for them finds nobody."""
        foes = [e for e in foes if e.type_id not in locusts.LOCUSTS]
        if not foes:
            return 0.0
        return sum(self._worth([[foes[i] for i in g] for g in split_groups([e.position for e in foes], config.ANSWER_LINK)],
                               fought))

    def _worth(self, groups: list[list[Unit]], fought: Set[int] = frozenset()) -> list[float]:
        """What each group is worth, with those we saw near it a moment ago: the first unit of an army looks like a raid.

        138 of 482 small groups near our bases were the front of an army 10 seconds later (63 ladder games). Counting who
        was seen within 30 of them in the last 20 seconds shows it for 85 of these, and takes 18 of the 344 raids for one.
        Before, with 15 and 12 seconds, it was 40 and 2: ten stalkers went to meet a whole army.
        """
        now, shown, prey = self.bot.time, {e.tag for g in groups for e in g}, self.army.prey()
        centers = [Point2.center([e.position for e in g]) for g in groups]
        members = [list(g) for g in groups]
        for tag, (u, at) in self.army._seen.items():
            gone = now - at > config.ANSWER_BEHIND and tag not in self.bot.buried.spots     # a buried lurker is still there
            if tag in shown or tag in fought or tag in prey or gone or u.type_id in locusts.LOCUSTS:
                continue
            away = [u.distance_to(c) for c in centers]
            if min(away) < config.ANSWER_NEAR:
                members[away.index(min(away))].append(u)      # with the closest group only
        return [max(self._strength(m), self.army.posts.behind(g)) for m, g in zip(members, groups)]

    def _squads(self, mem: _Memory, ours: Units, groups: list[list[Unit]], values: list[float], tags: list[set[int]],
                main: int | None, main_value: float, rally: Point2) -> Units:
        army = self.army
        rest = {u.tag: u for u in ours}
        busy: set[int] = set()
        if main is not None:
            foes, here = xy(groups[main]), xy(ours)
            gap = np.hypot(here[:, None, 0] - foes[None, :, 0], here[:, None, 1] - foes[None, :, 1]).min(axis=1)
            busy = {u.tag for u, d in zip(ours, gap) if d < config.ANSWER_CONTACT}
        ours_value = army.value(ours)
        budget = squad_budget(ours_value, main_value)
        early = not self.on
        before, mem.squads = mem.squads, []

        def first(i: int) -> float:
            """The most valuable one first, and of equal ones the one that already has a squad. With 4 Banshees at our bases and
            units for two squads, these got another target several times a second."""
            return values[i] * (config.ANSWER_KEEP if any(theirs & tags[i] for theirs, _, _ in before) else 1.0)

        for i in sorted(range(len(groups)), key=first, reverse=True):
            if (i == main or locusts.last_few(groups[i])
                    or self._same_army(ours, None if main is None else groups[main], groups[i], values[i])
                    or self._front(groups[i], rally, ours_value, main is not None)):
                continue
            center = Units(groups[i], self.bot).center
            air = all(e.is_flying for e in groups[i])
            known = [(mine, number) for theirs, mine, number in before if theirs & tags[i]]
            sent = {t for mine, _ in known for t in mine}
            free = [u for u in rest.values() if u.type_id not in STAY and (u.can_attack_air if air else u.can_attack_ground)]
            landing = army.drops.goal(groups[i])        # a drop flies on to the next base: then others may be closer
            keep = 100.0 if landing is None else config.DROP_KEEP
            free.sort(key=lambda u: (u.distance_to(center) if landing is None else army.drops.walk(u, landing))
                      + (config.ANSWER_BUSY if u.tag in busy else 0.0) + (config.ANSWER_SLOW if early and u.type_id is U.ZEALOT else 0.0)
                      - (keep if u.tag in sent else 0.0))
            worth = [army.value([u]) for u in free]
            count = squad_size(worth, values[i], budget)
            if not count:
                continue
            while early and count < len(free) and sum(worth[:count + 1]) <= budget and not self._wins(free[:count], groups[i]):
                count += 1
            squad = free[:count]
            budget -= sum(worth[:count])
            for u in squad:
                del rest[u.tag]
            if not known:
                self.squads_sent += 1
            number = known[0][1] if known else self.squads_sent
            mem.squads.append((tags[i], {u.tag for u in squad}, number))
            if not known:
                log.info("[%s] %d units go to a group of %d (%.0f) at (%.0f, %.0f), %d stay %s",
                         self.bot.time_formatted, count, len(groups[i]), values[i], center.x, center.y, len(rest),
                         "in position" if main is None else "on the big one")
            mine = Units(squad, self.bot)
            target = landing or min(groups[i], key=lambda e: e.distance_to(mine.center)).position
            army._micro(mine, target, rally, name=f"squad {number}")
        return Units(list(rest.values()), self.bot)
