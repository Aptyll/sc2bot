"""Decide about a fight once the armies meet, for the whole group at once.

- **Close in**: we are clearly stronger. Everyone goes in and nobody steps back, so all of us shoot. Before, 48
  stalkers stood at the edge of their range and died one by one to two siege tanks they could have run over.
- **Fight**: about even. The usual micro: step back while reloading, keep the distance.
- **Leave**: we would lose more than we kill. Everyone goes home together, shooting on the way, and we stay away from
  that place for a while. Only out on the map: at our own base nobody runs, behind us are only probes.
- **Join**: only the head of a long column has met them and would lose, but all of us together would win. The head
  steps back to the rest, for a few seconds.

`Judge.look` plays the fight out (bot/fight_sim.py) about once a second per group. bot/army.py and bot/strike.py ask.
Where the bars come from: research/fight-choices.md.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Container
from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING

import numpy as np
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId as Up
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.buried import LURKER_RADIUS, OBSERVERS
from bot.fight_sim import Fighter, Forecast, is_open, simulate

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
    U.PLANETARYFORTRESS: (1.0, 0.5),
}
ROOTED = {U.SIEGETANKSIEGED, U.WIDOWMINEBURROWED, U.LURKERMPBURROWED, U.LIBERATORAG}
# Ladder bots get more out of these than the simulation does: they keep them behind the others (research/fight-choices.md).
HARD = {U.IMMORTAL, U.COLOSSUS, U.ARCHON, U.DISRUPTOR, U.SIEGETANK, U.SIEGETANKSIEGED, U.LURKERMP, U.LURKERMPBURROWED}
BIO = {U.MARINE, U.MARAUDER, U.MEDIVAC}
# About to siege up as soon as we come close: count them as if they had.
UNPACKS = {U.SIEGETANK: U.SIEGETANKSIEGED, U.WIDOWMINE: U.WIDOWMINEBURROWED}
# Shoot from where they were built.
FORT_HP = {U.PHOTONCANNON: 300.0, U.BUNKER: 400.0, U.SPINECRAWLER: 300.0, U.PLANETARYFORTRESS: 1500.0}
ARMED = set(FORT_HP)
BARRIER = 100.0      # what an immortal's barrier takes before its shields do. It comes up by itself at the first hit
TANK = (40, 30, 13, 2.14, False)
MINE = SPELLS[U.WIDOWMINEBURROWED]
SPINES = (20, 10, config.BURIED_REACH, 1.43, False)      # a burrowed lurker's


def hit_points(u: Unit) -> float:
    """Health and shield. The game lists a building that shoots with 0 while we only remember it: then it counts as whole."""
    return u.health + u.shield or FORT_HP.get(u.type_id, 0.0)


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
    hp = hit_points(u)
    if kind is U.IMMORTAL and u.shield_percentage == 1:
        hp += BARRIER
    return Fighter(
        kind=kind.name, x=u.position.x, y=u.position.y, hp=hp, value=value, speed=speed, radius=u.radius,
        flying=u.is_flying, range_ground=ground, range_air=air, cooldown=cooldown,
        min_range=2.0 if kind is U.SIEGETANKSIEGED else 0.0, splash=splash, splash_share=share,
        dies_on_hit=kind is U.BANELING,
    ), spell


class Way(Enum):
    CLOSE_IN = "close in"
    FIGHT = "fight"
    LEAVE = "leave"
    JOIN = "join up first"


@dataclass
class Verdict:
    way: Way
    forecast: Forecast
    at: float


@dataclass
class _Group:
    """What we decided for one group of ours (the main army, a strike)."""
    verdict: Verdict | None = None
    score: float | None = None       # of this fight, averaged over the last looks
    asked: float = -99.0             # the last step somebody asked...
    answer: Verdict | None = None    # ...and what we said
    since: float = -99.0             # when it last changed between staying and leaving
    where: Point2 | None = None      # between the two armies, at the last look
    gap: float = 99.0                # between the closest two units of both sides, at the last look
    wrong_at: float = -99.0          # last time a fight went much worse than the simulation said
    join_at: float = -99.0           # last time the head of the column stepped back to wait for the rest
    fleet: bool = False              # Carriers are a good part of what they have there
    met: float = -99.0               # when this fight began
    values: dict[int, float] = field(default_factory=dict)       # tag -> value, of everyone in it at the last look
    lost: float = 0.0
    trail: list = field(default_factory=list)                    # (time, lost so far, killed so far)
    course: list = field(default_factory=list)                   # (time, forecast), since this fight began


@dataclass
class Death:
    at: float
    place: Point2
    value: float
    mine: bool


class Judge:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self.enabled = config.JUDGE
        self.groups: dict[str, _Group] = {}
        self.hot: list[tuple[Point2, float]] = []      # places we had to leave, until when
        self._worth: dict[str, tuple[bool, float, Point2]] = {}
        self._simulated_at = -99.0
        self._full_at = -99.0       # when we last had (nearly) full supply
        self.fights = 0
        self.left = 0
        self._walkable: np.ndarray | None = None
        self._usual_hp: dict[U, float] = {}      # type -> health and shield of the best one we saw
        self._damage: dict[Point2, float] = {}   # where a building that shoots stands -> the part of its cost we shot away
        self.deaths: list[Death] = []            # fighters of both sides, the last JUDGE_CHECK_SECONDS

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

    def forecast(self, ours: list[Unit], theirs: list[Unit], seconds: float | None = None,
                 late: list[Unit] | None = None, unseen: list[Unit] | None = None,
                 hidden: list[tuple[Fighter, tuple]] | None = None) -> Forecast:
        """What a fight to the end would cost each side if both walk at each other from where they stand now.
        late: more of ours that are still far away. unseen: more of theirs that must be somewhere near. Both count as if
        they stood right behind the others. hidden: see `hidden` below."""
        self._simulated_at = self.bot.time
        late, unseen = late or [], unseen or []
        front, their_front = (Point2.center([u.position for u in side]) for side in (ours, theirs))
        back = front.towards(their_front, -1) - front     # one step away from them
        ours, theirs = ours + late, theirs + unseen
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
                if row.hp > 0:
                    self._usual_hp[u.type_id] = max(row.hp, self._usual_hp.get(u.type_id, 0.0))
                else:
                    # Shoots at us from the dark: the live client shows where it stands, but not its health.
                    row.hp = self._usual_hp.get(u.type_id, 0.8 * row.value)
                out.append(row)
                key = row.kind + ("+" if u.is_mine else "-")
                if key not in units or not units[key].is_ready:    # cloaked and undetected reads as unfinished: no damage
                    units[key] = u
                if spell is not None:
                    spells[row.kind] = spell
            rows.append(out)
        self._line_up_behind(rows[0], len(late), front, (back.x, back.y))
        self._line_up_behind(rows[1], len(unseen), their_front, (-back.x, -back.y))
        for row, spell in hidden or []:
            rows[1].append(row)
            spells[row.kind] = spell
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

    def _fresh(self, at: float) -> bool:
        """Is an answer from this time still good enough? One simulated fight per step, or five groups ask in the same one:
        a big fight takes 40 ms, and at normal speed the game goes on without us after 89."""
        age = self.bot.time - at
        return age < config.JUDGE_EVERY or (self._simulated_at == self.bot.time and age < config.JUDGE_EVERY + 0.5)

    def _line_up_behind(self, rows: list[Fighter], n: int, front: Point2, back: tuple[float, float]) -> None:
        """Put the last n of these behind the others, 8 in a line."""
        others = rows[:len(rows) - n]
        for i, row in enumerate(rows[len(others):]):
            deep, side = 5.0 + 1.3 * (i // 8), 1.3 * (i % 8 - 3.5)
            row.x, row.y = front.x + back[0] * deep - back[1] * side, front.y + back[1] * deep + back[0] * side
            if not is_open(self.walkable, row.x, row.y):
                row.x, row.y = others[i % len(others)].x, others[i % len(others)].y

    # ----------------------------------------------------------- the decision --
    def worth(self, name: str, group: Units, where: Point2, at_home: bool = False) -> bool:
        """Should `group` walk over to `where` and fight what is there? Counts the walk: who is far away arrives late.
        at_home: that is one of our own bases, so an even fight is good enough."""
        now = self.bot.time
        said, at, spot = self._worth.get(name, (False, -99.0, where))
        if self._fresh(at) and spot.distance_to(where) < 8:
            return said
        theirs = self.enemies(where)
        if not theirs or not group:
            return True
        unseen = self.unseen(where, theirs)
        no_choice = at_home or any(e.type_id in ROOTED for e in theirs)     # tanks shell us from where they stand: waiting is no better
        rest = [] if no_choice else self.behind(where, theirs + unseen)
        unseen = unseen + rest
        f = self.forecast(list(group) + self.beside(name, list(group), where), theirs, config.JUDGE_SECONDS + 10,
                          unseen=unseen, hidden=self.hidden(where))
        fresh = now - at < config.JUDGE_FORGET and spot.distance_to(where) < 20
        go, stay, hard = config.JUDGE_GO_OUT, config.JUDGE_GO, config.JUDGE_HARD * self._hard(theirs + unseen)
        if no_choice:
            go, stay, hard = config.JUDGE_GO, config.JUDGE_STAY, 0.0
        score = f.score + config.JUDGE_DISTANCE * self._short_ranged(theirs + unseen) - hard
        before, said = said, score >= (stay if said and fresh else go)
        if rest and not said and (before or not fresh):
            log.info("[%s] %s: not walking out to %d at (%.0f, %.0f), %d more may come behind them (%.0f in all), score %.1f",
                     self.bot.time_formatted, name, len(theirs), where.x, where.y, len(unseen), f.theirs, score)
        self._worth[name] = (said, now, where)
        return said

    def look(self, name: str, group: list[Unit], followers: list[Unit] | None = None) -> Verdict | None:
        """What the units in `group` do. None: no enemy fighters near, or nothing worth a decision.

        followers: more of ours, not in the group yet and only seconds away.

        One answer per step, the one for whoever asks first: that is the whole group. Army._micro asks again with only the
        units that have an enemy near, and one reinforcement that met 14 of theirs on its way used to call off a strike of
        26 that stood in their base.
        """
        if not group:
            # Everybody is walking back to meet the rest (bot/regroup.py). They still count as this group at the next look.
            return None
        g = self.groups.setdefault(name, _Group())
        if g.asked != self.bot.time:
            g.asked, g.answer = self.bot.time, self._look(name, g, group, followers or [])
        return g.answer

    def _look(self, name: str, g: _Group, group: list[Unit], followers: list[Unit]) -> Verdict | None:
        now = self.bot.time
        if g.verdict is not None and self._fresh(g.verdict.at):
            return g.verdict
        self._count(g, group)
        contact = self._contact(group)
        if contact is None:
            g.gap = 99.0
            if self._bleeding(g, group):
                # Hit by something we don't see: cloaked, burrowed, or up a cliff. Leave, whatever it is.
                where = Point2.center([u.position for u in group])
                self._say(g, name, Verdict(Way.LEAVE, Forecast(0.0, 0.0, 0.0, 0.0, 0.0, 0.5), now), where,
                          "losing units to something we can't see")
            elif g.verdict is not None and now - g.verdict.at > config.JUDGE_FORGET:
                g.verdict = g.score = None
            return g.verdict
        where, g.gap = contact
        ours = [u for u in group if u.distance_to(where) < config.JUDGE_RADIUS]
        if sum(g.values[u.tag] for u in ours) < config.JUDGE_SHARE * sum(g.values.values()):
            return None     # a few of us met them on the way: nothing to decide for the rest
        theirs = self.enemies(where)
        if not ours or not theirs:
            return g.verdict
        if g.verdict is None:
            g.met, g.course = now, []
        if (sum(self._value(e) for e in theirs) < config.JUDGE_TRIVIAL * sum(g.values[u.tag] for u in ours)
                and max(e.ground_range for e in theirs) < 7 and not any(
                    e.type_id in SPELLS or e.type_id in UNPACKS or config.FORTS and e.type_id in ARMED for e in theirs)):
            return None     # a zergling or two: no reason to run out after them, there may be more behind
        # Only buildings here: nothing says that their army is on its way. Whoever comes is judged when we see him.
        unseen = self.unseen(where, theirs) if not config.FORTS or any(not e.is_structure for e in theirs) else []
        hidden = self.hidden(where)
        others = self._others(name, where)
        beside = self.beside(name, group, where)
        ours += beside
        f = self.forecast(ours, theirs, unseen=unseen, hidden=hidden)
        # Units walk in and out of the circle, so one look says 0.9 and the next one 0.1. In 14 test games the army changed
        # from charging to stepping back 54 times, often a second after it had gone in.
        g.score = score = f.score if g.score is None else (f.score + g.score) / 2
        before = g.verdict.way if g.verdict is not None else None
        stay = config.JUDGE_GO if before in (None, Way.LEAVE) else config.JUDGE_STAY
        fleet = self._fleet(theirs + unseen)
        pays = self.bank_pays(f.lost, f, self._handicap(theirs + unseen, where))
        if pays or self.bot.supply_used >= 180 and self.bot.minerals >= config.STRIKE_RICH_BANK:
            stay -= config.JUDGE_RICH + pays      # we rebuild what we lose
        if config.JUDGE_LEAD and self._away(where):
            # With twice their army a fight that costs both the same leaves us alone in their base. At this score everybody dies:
            everybody = math.log2(max(f.theirs, 1.0) / max(f.ours, 1.0))
            stay = min(stay, everybody + config.JUDGE_LEAD_MARGIN + (stay - config.JUDGE_GO))
            if before not in (None, Way.LEAVE):
                stay = min(stay, everybody - config.JUDGE_LEAD_IN)
        # Zerglings, roaches and ultralisks pay for every step back we take while reloading, and they run down whoever
        # leaves: keeping the distance is worth more against them than the simulation knows.
        short = self._short_ranged(theirs + unseen)
        extra = config.JUDGE_DISTANCE * short - self._handicap(theirs + unseen, where)
        trend = self._trend(g, where)
        better = max(0.0, trend)
        g.course.append((now, f.score))
        extra += better
        close_in = (config.JUDGE_CLOSE_IN + config.JUDGE_CLOSE_IN_SHORT * short + config.JUDGE_CLOSE_IN_BIO * self._bio(theirs + unseen)
                    - (config.JUDGE_CLOSE_IN_KEEP if before is Way.CLOSE_IN else 0.0))
        g.fleet = fleet >= 0.5
        way = Way.LEAVE if score + extra < stay else Way.CLOSE_IN if score >= close_in or g.fleet else Way.FIGHT
        if (way is Way.CLOSE_IN and not g.fleet and now - g.met < config.JUDGE_FIRST_LOOK and not self._away(where)
                and self._bio(theirs + unseen)):
            way = Way.FIGHT     # the first few of a push: the others are a second behind them
        if way is Way.CLOSE_IN and not g.fleet and name == "army" and self.army.mode.value == "defend":
            rest = self.behind(where, theirs + unseen)
            if rest and self.forecast(ours, theirs, unseen=unseen + rest, hidden=hidden).score < close_in:
                way = Way.FIGHT     # at our bases nobody runs at them before we know where the others are
        if before is not None and (way is Way.LEAVE) != (before is Way.LEAVE) and now - g.since < config.JUDGE_MIN_SECONDS:
            way = before
        if before is Way.JOIN and not followers and (config.JUDGE_JOINED or now - g.wrong_at < config.JUDGE_LEAVE_SECONDS):
            g.wrong_at, g.trail = -99.0, g.trail[-1:]       # they are here: what the small group lost is no longer the measure
        if way is not Way.LEAVE and short < 1.0 and self._going_wrong(g, f, others):
            if not config.JUDGE_WRONG_ASKS or score + extra + min(0.0, trend) < stay:
                g.wrong_at = now
            elif config.JUDGE_JOIN and followers and self._can_join(g, group, ours, theirs, unseen, hidden, extra, followers):
                way = Way.JOIN      # we would win it like this, too, but more of ours are a few seconds away
        wrong = now - g.wrong_at < config.JUDGE_LEAVE_SECONDS
        if wrong:
            way = Way.LEAVE
        if (way is Way.LEAVE and config.JUDGE_JOIN and (followers or not wrong)
                and self._can_join(g, group, ours, theirs, unseen, hidden, extra, followers)):
            way = Way.JOIN
        self._say(g, name, Verdict(way, f, now), where,
                  f"{len(ours)} of ours ({f.ours:.0f}{f', {len(beside)} of another group' if beside else ''}) against "
                  f"{len(theirs)} and {len(unseen)} out of sight ({f.theirs:.0f}){f', {len(hidden)} hidden' if hidden else ''}, "
                  f"score {score:.1f}{f' - {better - extra:.1f}' if extra < better else ''}"
                  f"{f' + {better:.1f} for how it goes' if better else ''}")
        return g.verdict

    def bank_pays(self, lost: float, ahead: Forecast | None = None, handicap: float = 0.0) -> float:
        """How much worse a trade may be (in score) because we are full and rich and have more bases than they do: the bank and
        the gateways replace within a minute what we lose, and they can't do that.

        ahead: the fight we are about to take. Nothing pays for one after which they are stronger than what we have left and
        make in a minute: the units that warp in then die a few at a time."""
        bot, now = self.bot, self.bot.time
        if bot.supply_used >= 180:
            self._full_at = now
        if not config.BANK_PAYS or bot.minerals < config.STRIKE_RICH_BANK or now - self._full_at > config.BANK_PAYS_SECONDS:
            return 0.0
        more_bases = math.log2(max(1, bot.townhalls.ready.amount) / max(1, bot.scouting.base_count()))
        if more_bases <= 0:
            return 0.0
        bank = bot.minerals + min(bot.vespene, 0.5 * bot.minerals)      # a stalker costs 125 and 50
        rebuilt = min(bank, config.GATEWAY_VALUE_A_MINUTE * bot.structures({U.GATEWAY, U.WARPGATE}).ready.amount)
        ours, theirs = self.army.value(self.army.units()), bot.scouting.army_estimate()
        if ahead is not None:
            worse = 2 ** (handicap / 2)
            ours, theirs = ours - min(ahead.ours, ahead.lost * worse), theirs - ahead.killed / worse
        if ours + rebuilt < theirs:
            return 0.0
        return min(config.BANK_PAYS_MOST, more_bases) * min(1.0, rebuilt / max(lost, 1.0))

    def _can_join(self, g: _Group, group: list[Unit], ours: list[Unit], theirs: list[Unit], unseen: list[Unit],
                  hidden: list[tuple[Fighter, tuple]], extra: float, followers: list[Unit]) -> bool:
        """Is it only the head of our column that is too weak? Then it waits for the rest, but not for long."""
        now = self.bot.time
        if now - g.join_at >= config.JUDGE_JOIN_SECONDS + config.JUDGE_JOIN_PAUSE:
            here = {u.tag for u in ours}
            late = [u for u in group if u.tag not in here] + followers
            coming = sum(self._value(u) for u in followers)
            if (sum(g.values[u.tag] for u in late if u.tag in g.values) + coming
                    < config.JUDGE_JOIN_SHARE * (sum(g.values.values()) + coming)):
                return False
            f = self.forecast(ours, theirs, late=late, unseen=unseen, hidden=hidden)
            if f.score + extra < config.JUDGE_GO - self.bank_pays(f.lost, f, max(0.0, -extra)):
                return False
            g.join_at = now
        return now - g.join_at < config.JUDGE_JOIN_SECONDS

    def _short_ranged(self, units: list[Unit]) -> float:
        """1 when at least 40% of these (in resources) have to come closer than 5 to hurt us, less in proportion."""
        total = sum(self._value(u) for u in units)
        near = sum(self._value(u) for u in units
                   if u.type_id is U.BANELING or u.type_id not in SPELLS and 0 <= u.ground_range < 5 and not u.is_flying)
        return min(1.0, near / total / 0.4) if total else 0.0

    def _bio(self, units: list[Unit]) -> float:
        """1 when at least 70% of these (in resources) are Marines, Marauders and Medivacs, 0 below 40%."""
        total = sum(self._value(u) for u in units)
        bio = sum(self._value(u) for u in units if u.type_id in BIO)
        return min(1.0, max(0.0, bio / total - 0.4) / 0.3) if total else 0.0

    def _fleet(self, units: list[Unit]) -> float:
        """1 when at least 40% of these (in resources) are Carriers, less in proportion."""
        total = sum(self._value(u) for u in units) if config.JUDGE_FLEET else 0.0
        return min(1.0, sum(self._value(u) for u in units if u.type_id is U.CARRIER) / total / 0.4) if total else 0.0

    def _hard(self, units: list[Unit]) -> float:
        """1 when at least 30% of these (in resources) are Immortals, tanks and others of that kind, less in proportion."""
        total = sum(self._value(u) for u in units)
        return min(1.0, sum(self._value(u) for u in units if u.type_id in HARD) / total / 0.3) if total else 0.0

    def _handicap(self, theirs: list[Unit], where: Point2) -> float:
        """How much worse than its score a fight out there will go, from 205 fights in 52 ladder games. At our own bases the
        score was right. Further away we lost more than it said, and more still against Immortals, tanks and the like.
        Against Protoss there is hardly anything left of that."""
        if not self._away(where):
            return 0.0
        away, hard = config.JUDGE_AWAY, config.JUDGE_HARD
        if self.bot.pvp is not None:
            away, hard = config.PVP_JUDGE_AWAY, config.PVP_JUDGE_HARD
        return (away + hard * self._hard(theirs)) * (1.0 - self._fleet(theirs))

    def _away(self, where: Point2) -> bool:
        bases = self.bot.townhalls
        return not bases or bases.closest_distance_to(where) >= config.JUDGE_HOME

    def _say(self, g: _Group, name: str, verdict: Verdict, where: Point2, why: str) -> None:
        """Keep a verdict, and log it if it is a new one."""
        before = g.verdict.way if g.verdict is not None else None
        g.verdict, g.where = verdict, where
        if verdict.way is before:
            return
        if before is None or Way.LEAVE in (before, verdict.way):
            g.since = verdict.at
            if verdict.way is Way.LEAVE:
                self.left += 1
                self.hot.append((where, verdict.at + config.JUDGE_HOT_SECONDS))
            else:
                self.fights += 1
        log.info("[%s] %s: %s at (%.0f, %.0f), %s", self.bot.time_formatted, name, verdict.way.value, where.x, where.y, why)

    def _count(self, g: _Group, group: list[Unit]) -> None:
        """Book what this group lost and what we killed since the last look."""
        alive = self.bot.units.tags
        g.lost += sum(v for t, v in g.values.items() if t not in alive)
        g.values = {u.tag: self._value(u) for u in group}
        sc = self.bot.state.score
        now = self.bot.time
        g.trail = [x for x in g.trail if now - x[0] <= config.JUDGE_CHECK_SECONDS]
        g.trail.append((now, g.lost, sc.killed_value_units + sc.killed_value_structures + self.damage_done()))

    def on_unit_destroyed(self, tag: int) -> None:
        """Keep who died, where and when. Called before the army forgets the unit."""
        now, seen = self.bot.time, self.army._seen.get(tag)
        self.deaths = [d for d in self.deaths if now - d.at <= config.JUDGE_CHECK_SECONDS]
        if seen is not None:
            self.deaths.append(Death(now, seen[0].position, self._value(seen[0]), False))
            return
        # It can still be in the list of a strike that ended minutes ago.
        g = max((g for g in self.groups.values() if tag in g.values), key=lambda g: g.asked, default=None)
        if g is not None and g.where is not None:
            self.deaths.append(Death(now, g.where, g.values[tag], True))

    def _trend(self, g: _Group, where: Point2) -> float:
        """What the last 12 s of this fight add to its score, because they went better than we said, or take from it: the simulation
        can be wrong. In 375 moments of 77 ladder games the trade so far said as much about the next 25 s as the forecast."""
        if not config.JUDGE_TREND or not g.course:
            return 0.0
        g.course = [c for c in g.course if self.bot.time - c[0] <= config.JUDGE_CHECK_SECONDS] or g.course[-1:]
        since, said = g.course[0]
        lost, killed = (sum(d.value for d in self.deaths if d.mine is mine and d.at >= since
                            and d.place.distance_to(where) < config.JUDGE_RADIUS) for mine in (True, False))
        some = config.JUDGE_TREND_SOME
        trade = math.log2((killed + some) / (lost + some)) - config.JUDGE_TREND_EXPECTED * max(-3.0, min(3.0, said))
        enough = min(1.0, (killed + lost) / (1.5 * some))
        return min(config.JUDGE_TREND_MOST, config.JUDGE_TREND * enough * trade)

    def _going_wrong(self, g: _Group, f: Forecast, others: list[_Group] | tuple = ()) -> bool:
        """The simulation can be wrong: units we never saw, a ramp it misreads. Believe the losses then."""
        lost = sum(x.lost - x.trail[0][1] for x in (g, *others))
        killed = g.trail[-1][2] - g.trail[0][2]
        return (lost > config.JUDGE_WRONG_SHARE * (f.ours + lost)
                and lost / 2 ** self.bank_pays(lost) > config.JUDGE_WRONG_TRADE * killed)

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
        foes = [u for u, at in self._known() if self.bot.time - at <= self._memory(u)]
        foes += self.forts(group)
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

    def _known(self) -> list[tuple[Unit, float]]:
        """Their fighters, and when we last saw each. Without the invisible ones: nobody can shoot those, so they are not
        a fight. Army._keep_away and Strike._blind deal with them, and in a fight with others they count as `hidden`."""
        dug_in = {tag for tag, s in self.bot.buried.spots.items() if not s.listed} if config.HIDDEN_COUNT else set()
        return [(u, at) for u, at in self.army._seen.values() if u.can_be_attacked and u.tag not in dug_in]

    def hidden(self, where: Point2) -> list[tuple[Fighter, tuple]]:
        """What hits us near `where` and can't be shot, because nothing here detects it: rows for the forecast, with their
        damage. Killing them is no part of the fight, so they are worth nothing in it, but they cost us units until the
        others are dead."""
        near = config.HIDDEN_NEAR
        if not config.HIDDEN_COUNT or any(o.distance_to(where) < near for o in self.bot.units.of_type(OBSERVERS)):
            return []
        out: list[tuple[Fighter, tuple]] = []
        for e in self.army.hidden_enemies():
            if e.distance_to(where) < near:
                row, spell = fighter(e, [], 0.0)
                if spell is None:      # not detected reads as unfinished, and so as harmless
                    row.cooldown, spell = 1.0, (1.4 * max(e.ground_dps, e.air_dps), 0, 0, 1.0, False)
                row.hp = self._usual_hp.get(e.type_id, 0.8 * self._value(e))
                out.append((row, spell))
        splash, share = SPLASH[U.LURKERMPBURROWED]
        for s in self.bot.buried.hidden():
            if s.position.distance_to(where) < near:
                out.append((Fighter(U.LURKERMPBURROWED.name, *s.position, hp=200.0, value=0.0, speed=0.0, radius=LURKER_RADIUS,
                                    range_ground=s.reach, cooldown=SPINES[3], splash=splash, splash_share=share), SPINES))
        for row, _ in out:
            row.hidden, row.kind = True, "hidden " + row.kind
        return out

    @staticmethod
    def _memory(u: Unit) -> float:
        """Sieged units stay where they are, the rest walks around."""
        return 40.0 if u.type_id in ROOTED else 8.0

    def forts(self, group: list[Unit]) -> list[Unit]:
        """Their buildings that shoot at `group`, or will in a moment. One without units around it used to be no enemy, only
        losses to "something we can't see": a Planetary Fortress turned 35 units around, with 238 of its 1,500 health left."""
        if not config.FORTS:
            return []
        return [s for s in self.bot.enemy_structures if s.type_id in ARMED and s.is_ready
                and any(u.distance_to(s) < config.FORT_REACH + s.radius for u in group)]

    def damage_done(self) -> float:
        """What they lost of their buildings that shoot and still stand. The score of the game counts a building once it is
        gone, and a Planetary Fortress takes 10 seconds: until then only our own losses show."""
        if not config.FORTS:
            return 0.0
        standing = [s for s in self.bot.enemy_structures if s.type_id in ARMED]
        for s in standing:
            if s.health > 0:        # 0: we only remember it
                self._damage[s.position] = self._value(s) * (1 - (s.health + s.shield) / (s.health_max + s.shield_max))
        return sum(self._damage.get(s.position, 0.0) for s in standing)

    def _others(self, name: str, where: Point2) -> list[_Group]:
        """The other groups of ours in this fight: the main army beside a strike, a squad, a home guard.

        Judged one by one each of them can be too weak, and then all of them leave a fight they would win together. In 32 test
        games 26 of 90 calls to leave came with another group right there, once 3,700 and 5,025 of ours against 5,700."""
        now = self.bot.time
        return [g for other, g in self.groups.items()
                if other != name and g.where is not None and now - g.asked < 1.0 and g.gap < config.JUDGE_CONTACT
                and now - g.wrong_at >= config.JUDGE_LEAVE_SECONDS and g.where.distance_to(where) < config.JUDGE_BESIDE
                ] if config.JUDGE_TOGETHER else []

    def beside(self, name: str, group: list[Unit], where: Point2) -> list[Unit]:
        """The units of these other groups that are close enough to fight along."""
        tags = {tag for g in self._others(name, where) for tag in g.values} - {u.tag for u in group}
        return [u for u in self.bot.units if u.tag in tags and u.distance_to(where) < config.JUDGE_RADIUS] if tags else []

    def enemies(self, where: Point2) -> list[Unit]:
        now = self.bot.time
        seen = [u for u, at in self._known()
                if now - at <= self._memory(u) and u.distance_to(where) < config.JUDGE_RADIUS]
        static = [s for s in self.bot.enemy_structures if s.type_id in ARMED and s.is_ready and s.distance_to(where) < 14]
        return seen + static

    def unseen(self, where: Point2, here: list[Unit]) -> list[Unit]:
        """The rest of their army: seen in the last two minutes, not in sight now, and it had the time to walk here.

        When the armies meet we see about half of what is in the fight 12 seconds later, and these make up the rest almost
        exactly: 1,687 contacts in 63 ladder games, research/fight-choices.md. Whoever was more than 65 away mostly stayed
        there, however long ago that was."""
        now, known = self.bot.time, {u.tag for u in here}
        return [u for u, at in self._known()
                if u.tag not in known and u.type_id not in ROOTED and now - at <= config.JUDGE_REMEMBER
                and u.distance_to(where) < config.JUDGE_RADIUS + config.JUDGE_WALK * min(now - at, config.JUDGE_WALK_SECONDS)]

    def may_be_here(self, where: Point2) -> float:
        """What their army around `where` may be worth in a few seconds: our guess of all of it, without those we just saw too far away."""
        scouting = self.bot.scouting
        return config.JUDGE_GUESS * scouting.army_estimate() - scouting.elsewhere(where, config.JUDGE_ELSEWHERE, config.JUDGE_SOON)

    def behind(self, where: Point2, known: list[Unit]) -> list[Unit]:
        """The part of their army we know nothing about, which may come right behind these: units of theirs we do know, counted again.

        Not at full supply: then nobody new arrives at our bases, and a few of theirs outside must not keep all of us at home."""
        if not config.JUDGE_WHOLE_ARMY or self.bot.supply_used >= 180:
            return []
        missing = self.may_be_here(where) - sum(self._value(u) for u in known if not u.is_structure)
        fighters = [u for u, _ in self._known() if u.type_id not in ROOTED]
        out: list[Unit] = []
        while fighters and missing > 0 and len(out) < config.JUDGE_STAND_INS:
            out.append(fighters[len(out) % len(fighters)])
            missing -= self._value(out[-1])
        return out

    def closing_in(self, name: str, group: Units, near_home: bool = False) -> bool:
        """near_home: the group is defending, so it doesn't chase further than config.JUDGE_CHASE from our bases."""
        v = self.look(name, list(group))
        stay = v is not None and v.way is Way.LEAVE and near_home and self.groups[name].fleet     # nobody leaves our own bases
        if v is None or v.way is not Way.CLOSE_IN and not stay:
            return False
        where, bases = self.groups[name].where, self.bot.townhalls
        return not near_home or where is None or not bases or bases.closest_distance_to(where) < config.JUDGE_CHASE

    def staying(self, name: str, group: Units) -> bool:
        """There is a fight and it is worth it."""
        v = self.look(name, list(group))
        return v is not None and v.way is not Way.LEAVE

    def meeting_point(self, name: str, group: Units) -> Point2 | None:
        """Where the head of the column and the rest of it meet, if that is what we decided."""
        g = self.groups.get(name)
        if g is None or g.verdict is None or g.verdict.way is not Way.JOIN or g.where is None:
            return None
        far = [u.position for u in group if u.distance_to(g.where) >= config.JUDGE_RADIUS]
        near = [u.position for u in group if u.distance_to(g.where) < config.JUDGE_RADIUS]
        if not far or not near:
            return None
        head, rest = Point2.center(near), Point2.center(far)
        return head.towards(rest, min(config.JUDGE_JOIN_STEP, head.distance_to(rest) / 2))

    def leaving(self, name: str, group: Units) -> bool:
        """The last look said no. Nothing near us is not a no."""
        v = self.look(name, list(group))
        return v is not None and v.way is Way.LEAVE

    def targets(self, group: Units, without: Container[int] = ()) -> list[Point2]:
        """Where the enemies of this fight stand, sieged ones out of sight included."""
        contact = self._contact(list(group))
        return [e.position for e in self.enemies(contact[0]) if e.tag not in without] if contact is not None else []

    def in_the_fight(self, name: str, group: Units) -> Units:
        """Who of this group takes part in the fight that we stay in: everyone the forecast counted. Nobody: there is none."""
        g = self.groups.get(name)
        if not config.TO_THE_FIGHT or not self.decides(name) or g.answer.way is Way.LEAVE or g.where is None:
            return group.filter(lambda u: False)
        return group.closer_than(config.JUDGE_RADIUS, g.where)

    def foes(self, name: str, group: Units, without: Container[int] = ()) -> list[Point2]:
        """Where whoever has nobody near goes in this fight: to its enemies, not on to the base behind them."""
        return self.targets(group, without) if self.in_the_fight(name, group) else []

    def decides(self, name: str) -> bool:
        """Right now this group has enemies near that it can shoot, and we gave an answer for that fight."""
        g = self.groups.get(name)
        return g is not None and g.answer is not None and g.gap < config.JUDGE_CONTACT

    def engaged(self, name: str) -> bool:
        """The shooting has started, or will within a second."""
        g = self.groups.get(name)
        return g is not None and g.gap < config.JUDGE_ENGAGED
