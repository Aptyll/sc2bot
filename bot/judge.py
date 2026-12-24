"""Decide about a fight: go in with everything, or leave. Never stand halfway.

What we saw in 60 ladder replays (research/fight-choices.md): our army walks up to an enemy it outnumbers two or
three to one, stops at its own maximum range, steps back while reloading, and loses unit after unit for a minute
to the few that outrange it. So once the armies meet there are two choices, both for the whole group:

- **Charge**: the fight simulation says going in is worth it. Everyone closes in, nobody steps back.
- **Leave**: it isn't. Go out of reach and stay away from that place for a while.

`Judge.look` runs the simulation (bot/fight_sim.py) about once a second per group. bot/army.py and bot/strike.py ask.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId as Up
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.fight_sim import Fighter, Forecast, simulate

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)

# No weapon in the game data, or damage that is a spell: (damage, armored bonus, range, seconds, hits air).
SPELLS: dict[U, tuple[float, float, float, float, bool]] = {
    U.VOIDRAY: (6, 4, 6, 0.36, True), U.CARRIER: (60, 0, 9, 2.14, True), U.BATTLECRUISER: (8, 0, 6, 0.16, True),
    U.ORACLE: (15, 0, 4, 0.61, False), U.BANELING: (16, 0, 0.3, 9.0, False), U.WIDOWMINEBURROWED: (100, 0, 5, 20.0, True),
    U.DISRUPTOR: (120, 0, 8, 15.0, False), U.HIGHTEMPLAR: (25, 0, 8, 2.5, True), U.INFESTOR: (15, 0, 8, 3.0, True),
    U.SENTRY: (6, 0, 5, 0.71, True), U.BUNKER: (24, 0, 6, 0.61, True), U.SWARMHOSTMP: (20, 0, 8, 3.0, False),
}
# type -> (radius, share of the damage others in it take)
SPLASH: dict[U, tuple[float, float]] = {
    U.SIEGETANKSIEGED: (1.0, 0.5), U.COLOSSUS: (1.3, 0.7), U.ARCHON: (1.0, 0.5), U.LURKERMPBURROWED: (1.0, 0.7),
    U.ULTRALISK: (1.2, 0.33), U.HELLIONTANK: (1.3, 0.6), U.HELLION: (1.0, 0.5), U.BANELING: (2.2, 1.0),
    U.WIDOWMINEBURROWED: (1.75, 0.4), U.DISRUPTOR: (1.5, 1.0), U.HIGHTEMPLAR: (1.5, 0.8), U.INFESTOR: (2.0, 0.8),
}
ROOTED = {U.SIEGETANKSIEGED, U.WIDOWMINEBURROWED, U.LURKERMPBURROWED, U.LIBERATORAG}
# About to siege up as soon as we come close: count them as if they had.
UNPACKS = {U.SIEGETANK: U.SIEGETANKSIEGED, U.WIDOWMINE: U.WIDOWMINEBURROWED}
# Shoot from where they were built.
ARMED = {U.PHOTONCANNON, U.BUNKER, U.SPINECRAWLER, U.PLANETARYFORTRESS}
TANK = (40, 30, 13, 2.14, False)
MINE = SPELLS[U.WIDOWMINEBURROWED]


def fighter(u: Unit, foes: list[Unit], value: float, charge_zealots: bool = False) -> tuple[Fighter, tuple | None]:
    """The row for one unit, and its spell entry if the game data doesn't know its damage."""
    kind = u.type_id
    spell = SPELLS.get(kind)
    if kind in UNPACKS and u.is_enemy:
        kind = UNPACKS[kind]
        spell = TANK if kind is U.SIEGETANKSIEGED else MINE
    ground = air = -1.0
    cooldown = 1.0
    if spell is not None:
        _, _, reach, cooldown, hits_air = spell
        ground, air = reach, reach if hits_air else -1.0
    else:
        if u.can_attack_ground:
            ground = u.ground_range
        if u.can_attack_air:
            air = u.air_range
        speed = next((s for s in (u.calculate_damage_vs_target(f)[1] for f in foes) if s), 0.0)
        cooldown = speed / 1.4 if speed else 1.0       # the game data counts in "normal" speed seconds
    splash, share = SPLASH.get(kind, (0.0, 0.0))
    speed = 0.0 if kind in ROOTED or u.is_structure else 1.4 * u.movement_speed
    if kind is U.ZEALOT and charge_zealots:
        speed = 4.7
    return Fighter(
        kind=kind.name, x=u.position.x, y=u.position.y, hp=u.health + u.shield, value=value, speed=speed, radius=u.radius,
        flying=u.is_flying, range_ground=ground, range_air=air, cooldown=cooldown,
        min_range=2.0 if kind is U.SIEGETANKSIEGED else 0.0, splash=splash, splash_share=share,
        dies_on_hit=kind is U.BANELING,
    ), spell


@dataclass
class Verdict:
    charge: bool
    forecast: Forecast
    at: float


@dataclass
class _Group:
    """What we decided for one group of ours (the main army, a strike)."""
    verdict: Verdict | None = None
    charging_since: float = -99.0
    where: Point2 | None = None      # between the two armies, at the last look
    gap: float = 99.0                # between the closest two units of both sides, at the last look
    wrong_at: float = -99.0          # last time a charge went much worse than the simulation said
    values: dict[int, float] = field(default_factory=dict)       # tag -> value, of everyone in it at the last look
    lost: float = 0.0
    trail: list = field(default_factory=list)                    # (time, lost so far, killed so far)


class Judge:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self.enabled = config.JUDGE
        self.groups: dict[str, _Group] = {}
        self.hot: list[tuple[Point2, float]] = []      # places we had to leave, until when
        self._worth: dict[str, tuple[bool, float, Point2]] = {}
        self.charges = 0
        self.left = 0
        self._walkable: np.ndarray | None = None

    @property
    def on(self) -> bool:
        """Not in the opening: a few units, probes in the fight and nowhere to leave to is another problem."""
        return self.enabled and self.bot.time >= config.JUDGE_FROM

    # ------------------------------------------------------------ the numbers --
    @property
    def walkable(self) -> np.ndarray:
        if self._walkable is None:
            self._walkable = self.bot.game_info.pathing_grid.data_numpy > 0
        return self._walkable

    def _value(self, u: Unit) -> float:
        cost = self.bot.calculate_unit_value(u.type_id)
        return cost.minerals + cost.vespene

    def forecast(self, ours: list[Unit], theirs: list[Unit], seconds: float | None = None) -> Forecast:
        """What a fight to the end would cost each side if both walk at each other from where they stand now."""
        sample = {u.type_id: u for u in ours + theirs}
        charge = Up.CHARGE in self.bot.state.upgrades
        spells: dict[str, tuple] = {}
        units: dict[str, Unit] = {}
        rows: list[list[Fighter]] = []
        for side, foes in ((ours, theirs), (theirs, ours)):
            faces = [sample[t] for t in {f.type_id for f in foes}]
            out = []
            for u in side:
                row, spell = fighter(u, faces, self._value(u), charge)
                out.append(row)
                key = row.kind + ("+" if u.is_mine else "-")
                if key not in units or not units[key].is_ready:    # cloaked and undetected reads as unfinished: no damage
                    units[key] = u
                if spell is not None:
                    spells[row.kind] = spell
            rows.append(out)
        mine = {id(r) for r in rows[0]}

        def damage(a: Fighter, b: Fighter) -> float:
            target = units[b.kind + ("+" if id(b) in mine else "-")]
            if (a.range_air if b.flying else a.range_ground) < 0:
                return 0.0
            spell = spells.get(a.kind)
            if spell is not None:
                return max(0.5, spell[0] + (spell[1] if target.is_armored else 0) - target.armor)
            return units[a.kind + ("+" if id(a) in mine else "-")].calculate_damage_vs_target(target)[0]

        return simulate(rows[0], rows[1], damage, self.walkable, seconds or config.JUDGE_SECONDS)

    # ----------------------------------------------------------- the decision --
    def worth(self, name: str, group: Units, where: Point2) -> bool:
        """Should `group` walk over to `where` and fight what is there? Counts the walk: who is far away arrives late."""
        now = self.bot.time
        said, at, spot = self._worth.get(name, (False, -99.0, where))
        if now - at < config.JUDGE_EVERY and spot.distance_to(where) < 8:
            return said
        theirs = self.enemies(where)
        if not theirs or not group:
            return True
        f = self.forecast(list(group), theirs, config.JUDGE_SECONDS + 10)
        fresh = now - at < config.JUDGE_FORGET and spot.distance_to(where) < 20
        said = f.score >= (config.JUDGE_STAY if said and fresh else config.JUDGE_GO)
        self._worth[name] = (said, now, where)
        return said

    def look(self, name: str, group: list[Unit]) -> Verdict | None:
        """Charge or leave, for the units in `group`. None: no enemy fighters near, nothing to decide."""
        g = self.groups.setdefault(name, _Group())
        now = self.bot.time
        if g.verdict is not None and now - g.verdict.at < config.JUDGE_EVERY:
            return g.verdict
        self._count(g, group)
        contact = self._contact(group)
        if contact is None and self._bleeding(g, group):
            # Hit by something we don't see: cloaked, burrowed, or up a cliff. Leave, whatever it is.
            middle = Point2.center([u.position for u in group])
            if g.verdict is None or g.verdict.charge:
                self.left += 1
                self.hot.append((middle, now + config.JUDGE_HOT_SECONDS))
                log.info("[%s] %s: leave (%.0f, %.0f), losing units to something we can't see",
                         self.bot.time_formatted, name, middle.x, middle.y)
            g.where = middle
            g.verdict = Verdict(False, Forecast(0.0, 0.0, 0.0, 0.0, 0.0, 0.5), now)
            return g.verdict
        if contact is None:
            g.gap = 99.0
            if g.verdict is not None and now - g.verdict.at > config.JUDGE_FORGET:
                g.verdict = None
            return g.verdict
        where, g.gap = contact
        ours = [u for u in group if u.distance_to(where) < config.JUDGE_RADIUS]
        if sum(g.values[u.tag] for u in ours) < config.JUDGE_SHARE * sum(g.values.values()):
            return None     # a few of us met them on the way: nothing to decide for the rest
        g.where = where
        theirs = self.enemies(where)
        if not ours or not theirs:
            return g.verdict
        f = self.forecast(ours, theirs)
        before = g.verdict
        charging = before is not None and before.charge
        bar = config.JUDGE_STAY if charging else config.JUDGE_GO
        if self.bot.supply_used >= 180 and self.bot.minerals >= config.STRIKE_RICH_BANK:
            bar -= config.JUDGE_RICH      # we rebuild what we lose
        charge = f.score >= bar
        if before is not None and charge != charging and now - g.charging_since < config.JUDGE_MIN_SECONDS:
            charge = charging
        if charge and self._going_wrong(g, f):
            g.wrong_at = now
        if now - g.wrong_at < config.JUDGE_LEAVE_SECONDS:
            charge = False
        if before is None or charge != charging:
            g.charging_since = now
            if charge:
                self.charges += 1
            else:
                self.left += 1
                self.hot.append((where, now + config.JUDGE_HOT_SECONDS))
            log.info("[%s] %s: %s at (%.0f, %.0f), %d of ours (%.0f) against %d (%.0f): would lose %.0f, kill %.0f",
                     self.bot.time_formatted, name, "charge" if charge else "leave", where.x, where.y,
                     len(ours), f.ours, len(theirs), f.theirs, f.lost, f.killed)
        g.verdict = Verdict(charge, f, now)
        return g.verdict

    def _count(self, g: _Group, group: list[Unit]) -> None:
        """Book what this group lost and what we killed since the last look."""
        alive = self.bot.units.tags
        g.lost += sum(v for t, v in g.values.items() if t not in alive)
        g.values = {u.tag: self._value(u) for u in group}
        sc = self.bot.state.score
        now = self.bot.time
        g.trail = [x for x in g.trail if now - x[0] <= config.JUDGE_CHECK_SECONDS]
        g.trail.append((now, g.lost, sc.killed_value_units + sc.killed_value_structures))

    def _going_wrong(self, g: _Group, f: Forecast) -> bool:
        """The simulation can be wrong: units we never saw, a ramp it misreads. Believe the losses then."""
        _, lost, killed = g.trail[0]
        lost, killed = g.lost - lost, g.trail[-1][2] - killed
        return lost > config.JUDGE_WRONG_SHARE * (f.ours + lost) and lost > config.JUDGE_WRONG_TRADE * killed

    def _bleeding(self, g: _Group, group: list[Unit]) -> bool:
        _, lost, killed = g.trail[0]
        lost, killed = g.lost - lost, g.trail[-1][2] - killed
        return lost >= max(500.0, 0.08 * sum(g.values.values())) and killed < 0.5 * lost

    def avoid(self, p: Point2) -> bool:
        """We had to leave a fight here a moment ago."""
        self.hot = [h for h in self.hot if h[1] > self.bot.time]
        return any(h.distance_to(p) < config.JUDGE_HOT_RADIUS for h, _ in self.hot)

    def _contact(self, group: list[Unit]) -> tuple[Point2, float] | None:
        """(the spot between the armies, distance of the closest pair) if they are close enough to start shooting."""
        foes = [u for u, at in self.army._seen.values() if self.bot.time - at <= self._memory(u)]
        if not foes or not group:
            return None
        a = np.array([u.position_tuple for u in group])
        b = np.array([u.position_tuple for u in foes])
        d = np.hypot(a[:, None, 0] - b[None, :, 0], a[:, None, 1] - b[None, :, 1])
        gap = d.min(axis=1)
        close = np.nonzero(gap < config.JUDGE_CONTACT)[0]
        if not len(close):
            return None
        # Where most of us are, not where one straggler ran into them.
        friends = (np.hypot(a[close, None, 0] - a[None, :, 0], a[close, None, 1] - a[None, :, 1]) < 10).sum(axis=1)
        i = close[(friends - gap[close] / config.JUDGE_CONTACT).argmax()]
        j = d[i].argmin()
        # Plain floats: a Point2 of numpy numbers can't be used in an `if`.
        return Point2((float(a[i, 0] + b[j, 0]) / 2, float(a[i, 1] + b[j, 1]) / 2)), float(gap.min())

    @staticmethod
    def _memory(u: Unit) -> float:
        """Sieged units stay where they are, the rest walks around."""
        return 40.0 if u.type_id in ROOTED else 8.0

    def enemies(self, where: Point2) -> list[Unit]:
        now = self.bot.time
        seen = [u for u, at in self.army._seen.values()
                if now - at <= self._memory(u) and u.distance_to(where) < config.JUDGE_RADIUS]
        static = [s for s in self.bot.enemy_structures if s.type_id in ARMED and s.is_ready and s.distance_to(where) < 14]
        return seen + static

    def charging(self, name: str, group: Units, near_home: bool = False) -> bool:
        """near_home: the group is defending, so it doesn't chase further than config.JUDGE_CHASE from our bases."""
        v = self.look(name, list(group))
        if v is None or not v.charge:
            return False
        where, bases = self.groups[name].where, self.bot.townhalls
        return not near_home or where is None or not bases or bases.closest_distance_to(where) < config.JUDGE_CHASE

    def leaving(self, name: str, group: Units) -> bool:
        """The last look said no. Nothing near us is not a no."""
        v = self.look(name, list(group))
        return v is not None and not v.charge

    def targets(self, group: Units) -> list[Point2]:
        """Where the enemies of this fight stand, sieged ones out of sight included."""
        contact = self._contact(list(group))
        return [e.position for e in self.enemies(contact[0])] if contact is not None else []

    def engaged(self, name: str) -> bool:
        """The shooting has started, or will within a second."""
        g = self.groups.get(name)
        return g is not None and g.gap < config.JUDGE_ENGAGED
