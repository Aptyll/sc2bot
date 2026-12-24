"""An attack on its way: walk past what can't hurt us, don't stop where others have to pass, and arrive together.

An attack order stops at every building in reach. On a ramp that is a traffic jam: the first four Stalkers shot at a Gateway
above them (Ultralove, 12:14) while 17 units waited below for 45 seconds.

And everybody walks as fast as he can, so the longer the way, the longer the column: 13 Stalkers met a base with two tanks
(Voltron, 7:44), three Colossi came 8 seconds later, and by then 8 of the Stalkers were dead. `March.waiting` lets the front
stand still while the column is too long.

Against Protoss the slow ones who take the first shots walk in front of the others from the start, and a few lookouts of theirs don't
end the waiting (`March.army_near`). Before, the whole attack ran in at the first three Stalkers, 40 cells from their base, everybody at
his own speed, and the first ten met their army eight seconds before the last.

Nor does it run after a single enemy. A Zealot walked by, 12 cells beside our column (practice Protoss, 6:55), and everybody who
had nobody closer went after it, 13 of 37 units with four Immortals. The first 12 met 4,300 around the next corner, alone.
`March.lures` gives such an enemy to a few of ours. The others shoot when it is in range, and walk on.

Nor up a ramp after an army that leaves its base to us. 27 of ours (4,800) stood in front of a Nexus (practice Protoss, 6:48) and
followed 3,000 to the main above it, a few at a time into all of them: 1,900 lost for 500. The Nexus was never hit. 22 Stalkers
and four Immortals take one down in five seconds, and whoever wants to save it has to come to us.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units
from scipy.ndimage import binary_dilation

from bot import config
from bot.answer import xy
from bot.per_step import per_step

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

ARMED = {U.PHOTONCANNON, U.BUNKER, U.SPINECRAWLER, U.PLANETARYFORTRESS}
FRONT_ROW = {U.ZEALOT, U.IMMORTAL, U.ARCHON}                           # they take the first shots, and have to be close to shoot
FLYING_ARMY = {U.VOIDRAY, U.CARRIER, U.TEMPEST, U.ORACLE, U.MOTHERSHIP}
WALKERS = {U.STALKER, U.ZEALOT, U.IMMORTAL, U.COLOSSUS, U.ARCHON}      # the others have their own ways


def end_of_column(units: list[tuple[int, float, float]]) -> tuple[list[tuple[int, float, float]], float]:
    """The column without those who are far behind, sorted, and how far from the target its last ones are, by worth all but a tenth.
    units: (tag, walking distance to the target, worth)."""
    row = sorted((u for u in units if u[1] < math.inf), key=lambda u: u[1])
    half = sum(worth for _, _, worth in row) / 2
    last = middle = 0.0
    for _, middle, worth in row:
        half -= worth
        if half <= 0:
            break
    row = [u for u in row if u[1] <= middle + config.COLUMN_REACH]
    spare = config.COLUMN_TAIL * sum(worth for _, _, worth in row)
    for _, last, worth in reversed(row):
        spare -= worth
        if spare < 0:
            break
    return row, last


def head_of_column(units: list[tuple[int, float, float]], length: float = config.COLUMN_LENGTH, root: float = config.COLUMN_LENGTH_ROOT) -> set[int]:
    """Who is so far in front that he waits. The column may be `length` cells long, and `root` times the square root of the number of units."""
    row, last = end_of_column(units)
    longest = length + root * math.sqrt(len(row))
    return {tag for tag, at, _ in row if at < last - longest}


def hunters(group: Sequence[Unit], foes: Sequence[Unit], known: Sequence[Unit], worth: Callable[[Unit], float]) -> dict[int, set[int]]:
    """Which of `foes` are nearly alone and worth next to nothing against `group`, and who goes for each of them: the closest,
    until they are worth twice as much. known: theirs seen a moment ago, they may stand beside it."""
    ours, theirs = np.array([worth(u) for u in group]), np.array([worth(e) for e in known])
    at, others, us = xy(foes), xy(known), xy(group)
    beside = np.hypot(at[:, None, 0] - others[None, :, 0], at[:, None, 1] - others[None, :, 1]) < config.LURE_ALONE
    out: dict[int, set[int]] = {}
    for e, spot, there in zip(foes, at, beside @ theirs):
        there = max(there, worth(e))
        if there > min(config.LURE_MOST, config.LURE_SHARE * ours.sum()):
            continue
        # A slower unit never gets there: taken last.
        far = np.hypot(*(us - spot).T) + [0.0 if u.movement_speed > e.movement_speed else config.LURE_SLOW for u in group]
        out[e.tag], sent = set(), 0.0
        for i in np.argsort(far, kind="stable"):
            if sent >= config.LURE_ANSWER * there:
                break
            if group[i].can_attack_air if e.is_flying else group[i].can_attack_ground:
                out[e.tag].add(group[i].tag)
                sent += ours[i]
    return out


def minds(u: Unit, e: Unit, lures: dict[int, set[int]]) -> bool:
    """Does this enemy concern this unit?"""
    return e.tag not in lures or u.tag in lures[e.tag] or u.target_in_range(e)


def _within(units: Sequence, others: Sequence, reach: float) -> np.ndarray:
    """For each unit (or place): is one of the others closer than this?"""
    if not units or not others:
        return np.zeros(len(units), dtype=bool)
    a, b = (np.array([getattr(u, "position", u) for u in side], dtype=float) for side in (units, others))
    return (np.hypot(a[:, None, 0] - b[None, :, 0], a[:, None, 1] - b[None, :, 1]) < reach).any(axis=1)


@dataclass
class _Column:
    """One group of ours on its way."""
    at: float = -99.0                # the last look
    waited: float = 0.0              # seconds its front has been standing (in rows: without the last ones coming closer)
    last: float = math.inf           # in rows: how far the last ones had to walk when they last came closer
    go_on: float = -99.0             # nobody waits before this
    said: float = -99.0              # the last line in the log
    standing: dict[int, float] = field(default_factory=dict)      # tag -> health and shield of those who wait
    way: tuple[Point2, list[list[float]]] | None = None           # where it goes, and the walk there from every cell


class March:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self._ramps: np.ndarray | None = None      # [y][x]: on a ramp, or nearly
        self._columns: dict[str, _Column] = {}
        self._lures: dict[str, tuple[float, dict[int, set[int]]]] = {}      # group -> when, and the enemies that few go for

    @per_step
    def _armed(self) -> list[Point2]:
        return [s.position for s in self.bot.scouting.structures.values() if s.type_id in ARMED]

    def passes(self, u: Unit, target: Point2) -> bool:
        """Nobody to fight near this unit: should it walk on, instead of attacking the buildings beside the way?"""
        return (u.distance_to(target) > config.EARLY_WALK_PAST
                and not any(p.distance_to(u.position) < config.EARLY_ARMED for p in self._armed()))

    def near_ramp(self, p: Point2) -> bool:
        if self._ramps is None:
            grid = np.zeros_like(self.bot.game_info.pathing_grid.data_numpy, dtype=bool)
            for ramp in self.bot.game_info.map_ramps:
                for c in ramp.points:
                    grid[int(c[1]), int(c[0])] = True
            self._ramps = binary_dilation(grid, iterations=config.RAMP_CLEAR)
        return bool(self._ramps[int(p.y), int(p.x)])

    def waiting(self, name: str, group: Units, target: Point2) -> set[int]:
        """Tags of those at the front of `group` who stand still until the others have caught up. Nobody does in a fight."""
        now = self.bot.time
        c = self._columns.setdefault(name, _Column())
        since, c.at = now - c.at, now
        if since > 2.0:
            c.standing, c.waited, c.last = {}, 0.0, math.inf       # another attack
        c.waited = c.waited + since if c.standing else 0.0
        if any(u.health + u.shield < c.standing.get(u.tag, 0.0) - 1 for u in group):
            c.go_on = now + config.COLUMN_UNDER_FIRE
        elif c.waited > config.COLUMN_WAIT:
            c.go_on = now + config.COLUMN_GO_ON
        c.standing = {}
        if not config.MARCH_TOGETHER or now < c.go_on:
            return set()
        value = self.bot.army.value
        walkers = [u for u in group if not u.is_flying]
        walk = self._walks(c, target)
        if self.in_rows:
            # Everybody but the front row counts as a few cells closer than he is, so he waits until they are in front of him.
            row = [(u.tag, walk(u.position) - (0.0 if u.type_id in FRONT_ROW else config.FRONT_ROW_LEAD), value([u])) for u in walkers]
            front = head_of_column(row, config.FRONT_ROW_LENGTH, config.FRONT_ROW_ROOT)
            last = end_of_column(row)[1]
            if last < c.last - 1:
                c.waited = 0.0      # they are slow, not stuck: over 100 cells Stalkers wait for Immortals the whole way
            if abs(last - c.last) > 1:
                c.last = last       # further away: somebody else joined, or another target
        else:
            front = head_of_column([(u.tag, walk(u.position), value([u])) for u in walkers])
        front = [u for u in walkers if u.tag in front and u.distance_to(target) > config.COLUMN_THERE and not self.near_ramp(u.position)]
        if not front or (self.army_near(walkers) if self.past_lookouts else self._met(front, config.COLUMN_TAIL * value(walkers))):
            return set()
        c.standing = {u.tag: u.health + u.shield for u in front}
        if now - c.said > config.COLUMN_GO_ON:       # those at the edge stop and go several times a second
            c.said = now
            log.info("[%s] %s: %d of %d wait for the rest", self.bot.time_formatted, name, len(front), len(walkers))
        return set(c.standing)

    @property
    def in_rows(self) -> bool:
        return config.FRONT_ROW and self.bot.pvp is not None

    @property
    def past_lookouts(self) -> bool:
        return config.LOOKOUTS and self.bot.pvp is not None

    def stuck(self, name: str) -> float:
        """For how many seconds the front of this group has been standing without the last ones coming any closer."""
        return self._columns[name].waited if name in self._columns else 0.0

    def stand(self, u: Unit) -> None:
        """Wait here. Nobody can push somebody on hold aside, and the front row comes from behind."""
        if not self.in_rows:
            u.hold_position()
        elif not u.is_idle:
            u.stop()

    def army_near(self, group: Sequence[Unit]) -> bool:
        """Is a real part of their army close to somebody in this group, or something that shoots from where it was built? A few
        lookouts are neither."""
        if _within(group, self._armed(), config.EARLY_ARMED).any():
            return True
        now, army = self.bot.time, self.bot.army
        foes = [e for e, at in army._seen.values() if now - at < config.LOOKOUTS_SECONDS and (not e.is_flying or e.type_id in FLYING_ARMY)]
        if not foes:
            return False
        ours, worth, at = army.value(group), np.array([army.value([e]) for e in foes]), xy(foes)
        beside = np.hypot(at[:, None, 0] - at[None, :, 0], at[:, None, 1] - at[None, :, 1]) < config.LOOKOUTS_GROUP
        known = max(self.bot.scouting.army_seen(), worth.sum())
        much = max(config.LOOKOUTS_LEAST * ours, min(config.LOOKOUTS_THEIRS * known, config.LOOKOUTS_OURS * ours))
        return bool(_within(group, [e for e, there in zip(foes, beside @ worth) if there >= much], config.LOOKOUTS_NEAR).any())

    def lures(self, name: str, group: Units, enemies: Units, hall: Unit | None = None) -> dict[int, set[int]]:
        """Enemies that only the units named here go for. One answer per step, the one for whoever asks first. hall: the group
        stands in front of this town hall."""
        now, (at, before) = self.bot.time, self._lures.get(name, (-99.0, {}))
        if at == now:
            return before
        found: dict[int, set[int]] = {}
        if config.LURES and group and enemies:
            army = self.bot.army
            known = [e for e, at in army._seen.values() if now - at <= config.LURE_SECONDS]
            found = army._part("lures", hunters, group, enemies, known or list(enemies), lambda u: army.value([u]), otherwise={})
        found |= dict.fromkeys(self.up_a_ramp(hall), frozenset())
        self._lures[name] = now, found
        return found

    def up_a_ramp(self, hall: Unit | None) -> set[int]:
        """Those who have gone up (or down) from this town hall, in front of which we stand. Nobody follows them while it stands."""
        if hall is None or not config.HALL_FIRST:
            return set()
        height, now, here = self.bot.get_terrain_z_height, self.bot.time, hall.position
        return {tag for tag, (e, at) in self.bot.army._seen.items()
                if now - at <= config.HALL_SECONDS and not e.is_flying and e.position.distance_to(here) < config.HALL_ARMY
                and abs(height(e.position) - height(here)) > config.HALL_LEVEL}

    def _met(self, front: list[Unit], much: float) -> bool:
        """Is there a fight for those in front, or something that shoots from where it was built?"""
        army, now = self.bot.army, self.bot.time
        foes = [e for e, at in army._seen.values() if now - at < 3]
        close = [e for e, near in zip(foes, _within(foes, front, config.COLUMN_MET)) if near]
        return bool(close) and army.value(close) >= much or bool(_within(front, self._armed(), config.EARLY_ARMED).any())

    def _walks(self, c: _Column, target: Point2) -> Callable[[Point2], float]:
        """Walking distances to the target. One search (3 ms) per target; where nobody can stand (Colossi on a cliff) it is the
        straight line."""
        if c.way is None or c.way[0].distance_to(target) > 4:
            c.way = target, self.bot.army.posts.ground.map.distance(target)
        field = c.way[1]

        def walk(p: Point2) -> float:
            d = field[int(p.y)][int(p.x)]
            return d if d < math.inf else p.distance_to(target)

        return walk
