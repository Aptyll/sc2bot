"""Strike: from about 10:00 we attack instead of waiting for the enemy.

Ladder and AI games showed enemies taking the whole map with a small army while ours stood at home. So once we
have more units than home needs, a strike group leaves, hits the enemy base that is hardest for them to defend,
kills workers and the townhall, and comes home when the trade turns bad. Then it goes again.

- Step 1 (`BULWARK_STRIKE=1`): one base per trip, then home.
- Step 2 (`BULWARK_STRIKE=2`, the default): keep going from base to base, and new units walk over in packs.
- `BULWARK_STRIKE=0` turns it off, for comparing.

Strike units have the role "strike" in `Army.detached`, so the rest of the army keeps defending without them.
The decisions are plain functions at the top (unit tested); the class feeds them from the game.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING

from sc2.ids.effect_id import EffectId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId as Up
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.build_read import LIFTED, TOWNHALLS, WORKERS
from bot.combat import strength_ratio
from bot.judge import Verdict, Way
from bot.march import minds
from bot.posts import VISION_ROLES
from bot.pvz import LURKERS
from bot.regroup import main_group
from bot.scouting import NOT_ARMY

if TYPE_CHECKING:
    from bot.army import Army
    from bot.scouting import ComingArmy

log = logging.getLogger(__name__)

ROLE = "strike"
SUPPORT = {U.SENTRY, U.HIGHTEMPLAR, U.DISRUPTOR}
FLAT_LURKER_DPS = 40.0      # one burrowed Lurker, its spines hit about two of us
# Shoots at ground units: counted as part of the defence of a base.
STATIC_GROUND = {U.PHOTONCANNON, U.BUNKER, U.SPINECRAWLER, U.PLANETARYFORTRESS}
BLIND_KILLED = 0.6          # we see and kill less than this share of what we lose: something else does it
HIDDEN_RAIDERS = {U.DARKSHRINE, U.DARKTEMPLAR, U.BANSHEE}      # against these our only observer stays at home


# ---------------------------------------------------------------- decisions --
@dataclass(frozen=True)
class Base:
    """An enemy base as our scouts remember it. Distances are straight lines in map cells."""
    position: Point2
    from_their_main: float
    from_their_army: float | None      # None: we don't know where their army is
    from_us: float
    static: int                        # cannons, bunkers and spines seen around it


def exposure(b: Base) -> float:
    """How good a base is to hit: far from their main and army, close to us, no static defence."""
    army = config.STRIKE_ARMY_UNKNOWN if b.from_their_army is None else min(b.from_their_army, 60.0)
    return 0.5 * b.from_their_main + army - 0.7 * b.from_us - config.STRIKE_STATIC_COST * b.static


def pick_base(bases: list[Base]) -> Base | None:
    return max(bases, key=exposure) if bases else None


def is_greedy(their_bases: int, our_bases: int, their_army: float, our_army: float) -> bool:
    """More bases than us, or as many with a clearly smaller army: they are spending on economy, not on units."""
    return their_bases > our_bases or (their_bases >= 3 and their_bases >= our_bases and their_army < 0.6 * our_army)


def group_size(available: int, at_home: int, press: bool = False, away: int = 0) -> int:
    """How many of the `available` strikers may go, out of `at_home` army units, so that home keeps enough.

    away: units already out there. Home keeps a share of everything we have: a share of what the last pack left behind
    ended at 4 to 6 units, most of them sentries, with 46 out on the map."""
    least, share = ((config.PRESS_HOME_MIN, config.PRESS_HOME_SHARE) if press
                    else (config.STRIKE_HOME_MIN, config.STRIKE_HOME_SHARE))
    keep = max(least, round(share * (at_home + away)))
    return max(0, min(available, at_home - keep))


def pack_size(available: int, fighters_home: int, fighters_out: int) -> int:
    """How many of the `available` strikers may follow a strike that is out. The home share counts from everyone who
    fights, home and away: taken from those at home alone, every pack left with three quarters of what was still there,
    down to six Sentries (4 to 6 units at home while 46 were out, 2026-12-24)."""
    keep = max(config.STRIKE_HOME_MIN, round(config.STRIKE_HOME_SHARE * (fighters_home + fighters_out)))
    return max(0, min(available, fighters_home - keep))


def lead_needed(minerals: float, fleet: bool = False, protoss: bool = False) -> float:
    """How many times our guess of their army ours must be before everyone goes. A bank that rebuilds ours lowers it.

    fleet: Carriers and the like. A Carrier takes 64 s and 600 resources, our gateways make that much every 10 s.
    protoss: nobody is sent instead when we stay below it (Strike._not_enough), so it is lower."""
    if fleet and minerals >= config.PRESS_FLEET_BANK:
        return config.PRESS_FLEET_LEAD
    lead = config.PVP_PRESS_LEAD if protoss and config.PVP_EVERYONE else config.PRESS_LEAD
    if minerals < config.PRESS_BANK:
        return lead
    huge = min(1.0, (minerals - config.PRESS_BANK) / (config.PRESS_BANK_HUGE - config.PRESS_BANK))
    return min(lead, config.PRESS_BANK_LEAD - huge * (config.PRESS_BANK_LEAD - config.PRESS_BANK_HUGE_LEAD))


def should_press(ours: float, theirs: float, supply: float, minerals: float, fleet: bool = False, protoss: bool = False) -> bool:
    """(Nearly) full with a clearly bigger army than theirs, or full with a bank that rebuilds ours. Waiting only helps
    them: they keep growing and we can't."""
    return supply >= config.PRESS_SUPPLY and ours >= lead_needed(minerals, fleet, protoss) * theirs


def early_lead(group: float, theirs: float, protoss: bool = False) -> bool:
    """Is the group we would send enough for their whole army when it gets there? Before 8:30 we are often far ahead."""
    return group >= (config.PVP_EARLY_RATIO if protoss else config.EARLY_LEAD_RATIO) * theirs


def too_far_ahead(distance: dict[int, float], spread: float) -> set[int]:
    """Units more than `spread` closer to the target than the last quarter of the group: they wait."""
    if not distance:
        return set()
    order = sorted(distance.values())
    slow = order[int(0.75 * (len(order) - 1))]
    return {tag for tag, d in distance.items() if d < slow - spread}


def bad_trade(lost: float, killed: float, start_value: float, pays: float = 0.0) -> bool:
    """We are paying more than they are, and it is no longer small change. pays: Judge.bank_pays, 1.0 for twice as much."""
    return lost > config.STRIKE_LOSS_SHARE * start_value and lost / 2 ** pays > killed


class Phase(Enum):
    IDLE = "idle"
    GATHER = "gather"
    ATTACK = "attack"
    RETREAT = "retreat"


# ------------------------------------------------------------------- control --
class Strike:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self.level = int(os.environ.get("BULWARK_STRIKE", str(config.STRIKE_LEVEL)))
        self.phase = Phase.IDLE
        self.target: Point2 | None = None
        self.next_at = 0.0
        self._any_building = False      # the target is some building, not a townhall
        self._since = 0.0
        self._start_value = 0.0
        self._killed_at_start = 0.0
        self._lost = 0.0
        self._unit_value: dict[int, float] = {}
        self._joining: set[int] = set()        # reinforcements still on the way
        self._joining_since = 0.0
        self._raid = 0.0                       # value of the enemies at our bases
        self._raid_at: Point2 | None = None    # where most of them are
        self._trouble: tuple[Point2, float] | None = None    # an army on its way to our bases: where and how much
        self._next_reinforce = 0.0
        self._bases_hit = 0
        self._logged = -99.0
        self._looked = -99.0
        self._enough = True             # could everyone together beat what they probably have?
        self._ended = -999.0
        self._waited = 0.0        # seconds the leaders have been waiting for the rest
        self._stepped = 0.0
        self.pressing = False     # nearly everyone goes, and home gets by on what warps in
        self._fell: list[tuple[float, float]] = []     # when we lost a unit, and its value
        self._kills: list[tuple[float, float]] = []    # over the last seconds: the value of their army we killed so far
        self.needs_eyes = False   # hidden enemies beat us before: the next strikes take an observer...
        self._eyes_until = -99.0  # ...and wait for one until then
        self._blind_since = 0.0   # we know of lurkers and have had no observer since
        self._no_eyes = False     # so no attack leaves for now
        self.early = False        # before the usual time, because their army is far smaller than ours
        self.outnumbered = False  # it could leave now, but they have too much army for what we can send
        self.history: list[dict] = []

    # --------------------------------------------------------------- queries --
    def units(self) -> Units:
        tags = {t for t, r in self.army.detached.items() if r == ROLE}
        return self.army.units().tags_in(tags).filter(lambda u: not self.bot.templar.busy(u))

    @property
    def going_home(self) -> bool:
        return self.phase is Phase.RETREAT

    @property
    def raid_value(self) -> float:
        """What the enemies at our bases are worth while a strike is out."""
        return self._raid if self.phase is not Phase.IDLE else 0.0

    def join(self, new: list[Unit]) -> None:
        """These arrived right behind the attack, in the field of the warp prism (bot/front_prism.py)."""
        for u in new:
            self.army.detached[u.tag] = ROLE
            self._joining.add(u.tag)
        self._joining_since = self.bot.time
        self._start_value += self.army.value(new)

    @property
    def attacking(self) -> bool:
        return self.phase in (Phase.GATHER, Phase.ATTACK)

    @property
    def takes_everyone(self) -> bool:
        """An early attack is out: nobody stands around the map as a lookout, they are in it."""
        return self.early and self.attacking and config.EARLY_EVERYONE

    def _striker_types(self) -> set[U]:
        if self.pressing or (self.early and config.EARLY_LEAD_ALL):
            # Everyone, also the slow and the short-ranged ones: they soak up shots and cast shields.
            return {u.type_id for u in self.army.units()}
        types = {U.STALKER, U.IMMORTAL, U.COLOSSUS}
        if Up.CHARGE in self.bot.state.upgrades:
            types.add(U.ZEALOT)     # without Charge they never reach anything
        if self.bot.pvp is not None:
            types |= {U.ARCHON, U.DISRUPTOR}     # against Protoss archons are the front line
        return types

    def _killed(self) -> float:
        sc = self.bot.state.score
        return sc.killed_value_units + sc.killed_value_structures + self.army.judge.damage_done()

    def _bases(self) -> list[Base]:
        bot = self.bot
        sc = bot.scouting
        main = sc.enemy_main_guess
        front = self.army.rally_point()
        cluster = sc.enemy_army_cluster(max_age=30.0)
        static = [s.position for s in sc.structures.values() if s.type_id in STATIC_GROUND]
        return [
            Base(s.position, s.position.distance_to(main),
                 cluster[0].distance_to(s.position) if cluster else None,
                 s.position.distance_to(front), sum(1 for p in static if p.distance_to(s.position) < 12))
            for s in sc.structures.values() if s.type_id in TOWNHALLS and s.type_id is not U.COMMANDCENTERFLYING
        ]

    def _next_target(self, bases: list[Base], middle: Point2 | None = None) -> Base | None:
        """The best base to hit, but not where we just had to leave a fight. When none is left, any building.

        middle: where the group stands, if it is out already. Then the way there counts from here, on foot, and a group that
        finishes the game takes the closest one. It used to be the one closest to our own bases: the group went back and
        forth four times to take six bases."""
        judge = self.army.judge
        bases = [b for b in bases if not self._others_at(b.position)]
        self._any_building = config.LEAD and not bases
        if self._any_building:
            return self._last_building(middle)
        bases = [b for b in bases if not (judge.on and judge.avoid(b.position))]
        if middle is not None and config.FINISH_TOGETHER and bases:
            walk = self.army.posts.ground.walks(middle, [b.position for b in bases])
            bases = [replace(b, from_us=w) for b, w in zip(bases, walk)]
            if self._finishing():
                return min(bases, key=lambda b: b.from_us)
        return pick_base(bases)

    def _others_at(self, where: Point2) -> bool:
        """Does the rest of the army take this place at the moment?"""
        army = self.army
        return army.second_front and army.attacking() and where.distance_to(army.attack_spot) <= config.SAME_TARGET

    def _finishing(self) -> bool:
        return config.FINISH_TOGETHER and (self.pressing or self.army.closing_out())

    def _last_building(self, middle: Point2 | None = None) -> Base | None:
        """No base of theirs known any more: any building we remember will do, the closest one first."""
        front = middle if middle is not None and config.FINISH_TOGETHER else self.army.rally_point()
        left = [s for s in self.bot.scouting.structures.values()
                if s.type_id not in LIFTED and s.type_id not in TOWNHALLS and not self._others_at(s.position)
                and self.bot.in_pathing_grid(s.position.towards(front, 4))]
        if not left:
            return None
        s = min(left, key=lambda s: s.position.distance_to(front))
        return Base(s.position, 0.0, None, s.position.distance_to(front), 0)

    def _seen_weak(self, ours: float) -> bool:
        """Before the usual time only a look at their army counts: many bases with an army on its way to us is not greed.
        On the ladder 13 of 20 first strikes left at 8:30 like that, and three of them lost the game at home."""
        sc = self.bot.scouting
        return sc.army_info_fresh() and sc.army_located() and sc.army_estimate() < config.GREEDY_ARMY_SHARE * ours

    def on_unit_destroyed(self, tag: int) -> None:
        self._joining.discard(tag)
        if self.army.detached.get(tag) == ROLE:
            value = self._unit_value.pop(tag, 0.0)
            self._lost += value
            self._fell.append((self.bot.time, value))

    # ------------------------------------------------------------------ step --
    def step(self, threats: Units) -> None:
        from bot.army import Mode

        if self.level <= 0:
            return
        self._no_eyes = self._wait_for_eyes()
        group = self.units()
        if self.phase is Phase.IDLE:
            if self.army.mode is Mode.DEFEND:
                self._maybe_launch(threats)
            return
        if self.army.mode is Mode.ATTACK and not self.army.second_front or not group:
            self._finish("joined the main attack" if group else "group lost")
            return
        for u in group:
            cost = self.bot.calculate_unit_value(u.type_id)
            self._unit_value[u.tag] = cost.minerals + cost.vespene
        self._joining &= group.tags
        raid = [e for e in threats if e.type_id not in WORKERS]
        self._raid = self.army.value(raid)
        self._raid_at = _middle(main_group(raid, self.army.value)) if raid else None
        if self.early and self.bot.time >= config.STRIKE_FROM:
            # From here on the usual rules say when to leave. Who is out is still nearly everyone, so new units follow too.
            self.early, self.pressing = False, config.ALL_OR_NOBODY
        if self.phase is not Phase.RETREAT:
            reason = self._home_in_trouble(threats)
            if reason:
                self._go_home(reason)
        if self.phase is Phase.GATHER:
            self._gather(group)
        elif self.phase is Phase.ATTACK:
            self._attack(group)
        elif self.phase is Phase.RETREAT:
            self._retreat(group)

    # ---------------------------------------------------------------- launch --
    def _maybe_launch(self, threats: Units) -> None:
        bot, army = self.bot, self.army
        self.outnumbered = False
        ours = army.value(army.units())
        self.pressing = army.has_lead(ours) or self._ahead_late()
        first, pause_over = config.STRIKE_FROM_GREEDY, self.next_at
        if self.pressing:
            first, pause_over = config.PRESS_FROM, min(self.next_at, self._ended + config.PRESS_PAUSE)
        self.early = not self.pressing and self._ahead_early()
        if self.early:
            first = config.EARLY_LEAD_FROM
        if bot.time < max(first, pause_over):
            return
        bases = self._bases()
        their_army = sum(s.value for s in bot.scouting.units.values()
                         if s.type_id not in WORKERS and s.type_id not in NOT_ARMY)
        greedy = is_greedy(len(bases), bot.townhalls.ready.amount, their_army, ours)
        if config.LEAD and bot.time < config.STRIKE_FROM:
            greedy = greedy and self._seen_weak(ours)
        if bot.time < config.STRIKE_FROM and not greedy and not self.pressing and not self.early:
            self.outnumbered = True
            return
        coming = bot.scouting.incoming_army()
        group = self._spare(self._fewest())
        target = self._next_target(bases)
        # Their army unseen is no reason to stay: the group judges what it meets and can leave.
        wait = None
        small = self._recall_value() if self.early else config.STRIKE_RECALL_VALUE
        if army.value([e for e in threats if e.type_id not in WORKERS]) >= small:
            wait = "our bases are under attack"
        elif army.worms.here():
            wait = "a nydus worm stands at our bases"
        elif coming and coming.value > config.STRIKE_INCOMING_SHARE * ours:
            wait = "their army is coming"      # meet it at home, then hit back
        elif coming and self._too_big_for_home(coming.value, ours - army.value(group)):
            wait = "their army is close, home would be too weak"
        elif self._no_eyes:
            wait = "no observer to find their hidden units"
        elif target is None:
            wait = "no enemy base known"
        elif not group:
            wait = "not enough units to spare"
        elif self._not_enough():
            wait, self.outnumbered = f"everyone goes or nobody, and they have about {bot.scouting.army_estimate():.0f}", True
        elif not self.pressing and army.value(group) < config.STRIKE_ARMY_RATIO * their_army:
            wait, self.outnumbered = f"they have more army ({their_army:.0f} seen, {army.value(group):.0f} to send)", True
        if wait:
            if bot.time - self._logged > 20:
                self._logged = bot.time
                log.info("[%s] strike waits: %s", bot.time_formatted, wait)
            return
        self.phase, self._since, self.target = Phase.GATHER, bot.time, target.position
        self._start_value, self._lost, self._bases_hit = army.value(group), 0.0, 0
        self._killed_at_start = self._killed()
        self._waited, self._stepped = 0.0, bot.time
        self._unit_value.clear()
        self._joining.clear()
        for u in group:
            army.detached[u.tag] = ROLE
        log.info("[%s] strike #%d: %d units (value %.0f, seen of theirs %.0f) at base (%.0f, %.0f), they have %d bases%s%s",
                 bot.time_formatted, len(self.history) + 1, len(group), self._start_value, their_army,
                 target.position.x, target.position.y, len(bases), ", greedy" if greedy else "",
                 f", {'early' if self.early else 'pressing our lead'} (about {bot.scouting.army_estimate():.0f} in all)"
                 if self.pressing or self.early else "")

    def _ahead_early(self) -> bool:
        """Before STRIKE_FROM: far ahead?

        Not while a Protoss attack from two bases is on its way (Macro.holding): in a practice game 20 units left at 5:26, when only the
        first five of theirs were in sight, and the rest met the attack alone."""
        if (not config.EARLY_LEAD or not config.EARLY_LEAD_FROM <= self.bot.time < config.STRIKE_FROM
                or self.army.rush.unfinished or self.bot.macro.holding()):
            return False
        self.early = True       # decides who may go
        ahead = self._ahead()
        if ahead and config.GATE_LET_OUT and self.bot.gate.shut:
            self.bot.gate.asked_at = self.bot.time      # first the way out
            return False
        return ahead

    def _ahead_late(self) -> bool:
        """The same from STRIKE_FROM on, also when we are not full: right after a fight we won, for example."""
        if not config.ALL_OR_NOBODY or self.bot.time < config.STRIKE_FROM:
            return False
        self.early, self.pressing = False, True
        return self._ahead()

    def _not_enough(self) -> bool:
        """All we could send is too little for what they probably have, and we can still grow: then a part stays home as well.
        Against Protoss also when we can't."""
        full = self.bot.supply_used >= config.PRESS_SUPPLY and not (config.PVP_EVERYONE and self.bot.pvp is not None)
        return config.ALL_OR_NOBODY and not self.pressing and not self.early and not full and not self._enough

    def _ahead(self) -> bool:
        """Is what we could send now far more than their whole army, and have we just seen it?"""
        sc, now = self.bot.scouting, self.bot.time
        group = self.army.value(self._spare(self._fewest()))
        theirs, known = sc.army_estimate(), sc.army_info_fresh() and sc.army_located()
        there = theirs + config.ARMY_GROWTH * config.EARLY_LEAD_WALK / 60
        if now - self._looked > 15:
            self._looked = now
            log.info("[%s] %s lead? %.0f could go, they have about %.0f, %.0f when we get there%s", self.bot.time_formatted,
                     "early" if self.early else "clear", group, theirs, there,
                     "" if known else ", but we have not seen enough of it lately")
        self._enough = group > 0 and early_lead(group, there, self.bot.pvp is not None)
        return known and self._enough

    def _fewest(self) -> int:
        return config.EARLY_LEAD_UNITS if self.early else config.STRIKE_MIN_UNITS

    def _spare(self, minimum: int, from_one_post: bool = False) -> list[Unit]:
        """Units we can send without leaving home too weak, closest to the rally point first. Empty if fewer than `minimum`.

        from_one_post: while the army stands split at two bases, take them all from the half that has more to give."""
        away, keep = self.army.detached, config.EARLY_LEAD_KEEP
        if self.early and config.EARLY_EVERYONE:
            keep = max(0, keep - sum(role == "guard" for role in away.values()))    # those stay at home already
            if not self.attacking:      # once it is out, a lookout comes home first and follows with the next pack
                away = {tag for tag, role in away.items() if role not in VISION_ROLES | {"homeward"}}
        home = self.army.units().tags_not_in(away)
        fit = home.of_type(self._striker_types()).filter(
            lambda u: u.shield > (0.3 if self.pressing or self.early else 0.6) * u.shield_max)
        guards, along = home, []
        if config.LEAD:
            # Sentries and templar hold no base on their own: they don't count as guards, and go along on top.
            guards, along = home.exclude_type(SUPPORT), list(fit.of_type(SUPPORT))
            fit = fit.exclude_type(SUPPORT)
        n = group_size(fit.amount, guards.amount, self.pressing, self.units().amount if config.LEAD else 0)
        if self.early:
            n = min(fit.amount, home.amount - len(along) - keep)
        fit = fit.tags_not_in(self.army.flak.keep(home, home.amount - len(along) - n))
        n = min(n, fit.amount)
        posts = self.army.posts
        if from_one_post and posts.active:
            halves = [fit.filter(lambda u, g=g: posts.group.get(u.tag) == g) for g in (0, 1)]
            fit = max(halves, key=lambda h: h.amount)
            n = min(n, fit.amount)
        if n < minimum:
            return []
        rally = self.army.rally_point()
        return sorted(fit, key=lambda u: (u.type_id is U.ZEALOT, u.distance_to(rally)))[:n] + along

    # ---------------------------------------------------------------- phases --
    def _gather(self, group: Units) -> None:
        spot = self.army.rally_point()
        together = self.army.gathered(group, spot)
        if not together and self.army.judge.on:
            # Already together out on the map (an attack was just called off): don't walk home first.
            together = self.army.gathered(group, Point2.center([u.position for u in group]))
        if together and self.needs_eyes:
            together = self._observer_in_time(spot)
        if together or self.bot.time - self._since > config.STRIKE_GATHER_SECONDS:
            self.phase, self._since = Phase.ATTACK, self.bot.time
            self._stepped = self.bot.time   # gathering is no waiting for stragglers
            return
        for u in group:
            u.attack(spot)

    def _attack(self, group: Units) -> None:
        bot, army = self.bot, self.army
        if self._reinforce(group):
            group = self.units()
        core = group.tags_not_in(self._joining) or group
        body = army._body(core)
        middle = _middle(body)
        if self._waited > config.STRIKE_WAIT_MAX:
            # Some units are stuck or cut off (seen: 22 of 39 stood still for 75 s): go without them.
            self._waited = 0.0
            self._joining |= {u.tag for u in core} - {u.tag for u in body}
            core = group.tags_not_in(self._joining)
        for tag in list(self._joining):
            u = group.find_by_tag(tag)
            late = config.PACKS and bot.time - self._joining_since > config.PACK_JOIN_SECONDS    # stuck: it must not stop the next pack
            if u is None or u.distance_to(middle) < 10 or late:
                self._joining.discard(tag)

        ratio, contact = self._odds(body, middle)
        if bot.time - self._logged > 10:
            self._logged = bot.time
            log.info("[%s] strike: %d of %d together at (%.0f, %.0f), %.0f from the target, %d joining, odds %.2f",
                     bot.time_formatted, len(body), core.amount, middle.x, middle.y, middle.distance_to(self.target),
                     len(self._joining), ratio)
        # Full supply and money in the bank: we rebuild what we lose, so an even trade is good for us.
        rich = bot.supply_used >= 180 and bot.minerals >= config.STRIKE_RICH_BANK
        judge = army.judge
        early = self.early and config.JUDGE_LEAD
        late = [u for u in group if u.tag in self._joining and u.distance_to(middle) < config.EARLY_PACK_NEAR] if early else []
        # The home army is judged from 6:30 on, an early attack from its first step: the simple comparison further down gives
        # stalkers against zerglings and roaches half of what they do.
        judging = judge.on or early and judge.enabled
        verdict = judge.look("strike", list(core), late) if judging else None
        blind = self._blind(body, middle, judged=judging and config.HIDDEN_COUNT and judge.decides("strike"))
        if blind:
            if not (self.early and config.EARLY_HITS) or army.hidden_enemies():
                self._ask_for_eyes()
            self._go_home(blind)
        elif judging:
            if verdict is not None and verdict.way is Way.LEAVE:
                f = verdict.forecast
                if judge.hidden(middle):
                    self._ask_for_eyes()
                self._go_home(f"this fight would cost {f.lost:.0f} for {f.killed:.0f}")
        elif contact and ratio < (config.STRIKE_LEAVE_RATIO_RICH if rich else config.STRIKE_LEAVE_RATIO):
            self._go_home(f"their army is stronger here ({ratio:.2f})")
        if self.phase is Phase.RETREAT:
            pass
        elif bad_trade(self._lost, self._killed() - self._killed_at_start, self._start_value,
                       judge.bank_pays(self._lost) if judge.on else 0.0) and not self._winning_now(group, verdict):
            self._go_home("bad trade")
        elif core.amount < self._fewest() // 2:
            self._go_home("group too small")
        elif (self.early and not contact and middle.distance_to(self.target) > config.EARLY_LEAD_COMMIT
              and not self._still_ahead(group)):
            self._go_home(f"they have more than we thought (about {bot.scouting.army_seen():.0f})")
        if self.phase is Phase.RETREAT:
            self._retreat(group)
            return
        self._turn_to_closer_base(middle)
        if not self._target_stands():
            self._bases_hit += 1
            log.info("[%s] strike: base at (%.0f, %.0f) is gone", bot.time_formatted, self.target.x, self.target.y)
            following = self._next_target(self._bases(), middle) if self.level >= 2 else None
            if following is None and army.second_front and army.attacking():
                army.packs.add(group.tags)
                self._finish("nothing left that the others are not at")
                return
            if following is None:
                self._go_home("base destroyed")
                self._retreat(group)
                return
            self.target = following.position
        if late and verdict is not None and verdict.way is Way.JOIN:
            # Too weak alone, and the next pack is seconds away: step back to meet it, then go in together.
            there = _middle(late)
            spot = middle.towards(there, min(config.JUDGE_JOIN_STEP, middle.distance_to(there) / 2))
            army._pull_back(core, army.enemy_fighters(), spot, bot.already_pending_upgrade(Up.BLINKTECH) == 1)
            for u in late:
                u.attack(spot)
            return
        # Stay together on the way: whoever is far ahead stands still until the rest has caught up. (Walking
        # back to the middle instead made two halves chase each other for a minute.)
        ahead: set[int] = set()
        if config.MARCH_TOGETHER:
            ahead = army._part("march", army.march.waiting, "strike", core, self.target) or set()
        elif not contact and len(body) < 0.8 * core.amount and middle.distance_to(self.target) > 15:
            ahead = too_far_ahead({u.tag: u.distance_to(self.target) for u in core}, config.STRIKE_SPREAD)
        if not ahead:
            self._waited = 0.0
        elif army.march.in_rows:
            self._waited = army.march.stuck("strike")       # Immortals that come closer are slow, and nobody goes on without them
        else:
            self._waited += bot.time - self._stepped
        self._stepped = bot.time
        rally = army.rally_point()
        hall = [s for s in bot.enemy_structures if s.type_id in TOWNHALLS and s.distance_to(self.target) < 3]
        there = hall[0] if hall and not hall[0].is_snapshot and middle.distance_to(self.target) < config.HALL_NEAR else None
        fighting = self._fighting(group, there)
        walk_past = config.WALK_PAST or self.early and config.EARLY_HITS
        if verdict is not None and army.march.past_lookouts and not army._part("march", army.march.army_near, core, otherwise=True):
            fighting = self._in_range(fighting)      # only a few lookouts are here: the others keep walking in one piece
        elif verdict is not None and verdict.way is Way.CLOSE_IN and not army.march.up_a_ramp(there):
            fighting = group.tags_not_in(self._joining) or group     # everyone goes in, not only who has a target already
        elif judging and judge.in_the_fight("strike", core) and not army.march.up_a_ramp(there):
            # The same when we keep our distance. But whoever stands at their nexus and has nobody near shoots at that.
            fighting = core.filter(lambda u: u.tag in fighting.tags or there is None or u.distance_to(self.target) >= 12)
        army._micro(fighting, self.target, rally, away=True, name="strike")
        for u in group.tags_not_in(fighting.tags):
            if u.tag in self._joining:
                u.attack(middle)
            elif u.tag in ahead and not (walk_past and army.march.near_ramp(u.position)):
                army.march.stand(u)
            elif hall and not hall[0].is_snapshot and u.distance_to(self.target) < 12:
                u.attack(hall[0])
            elif walk_past and army.march.passes(u, self.target):
                # An attack order also stops at every building on the way: one pylon takes a small group 20 seconds.
                u.move(self.target)
            else:
                u.attack(self.target)

    def _turn_to_closer_base(self, middle: Point2) -> None:
        """An early group, or one that finishes the game, walks past a base we didn't know of, often one still being built:
        that one first."""
        if not (self.early and config.EARLY_HITS or self._finishing()):
            return
        there = middle.distance_to(self.target)
        found = [s.position for s in self.bot.scouting.structures.values()
                 if s.type_id in TOWNHALLS and s.type_id not in LIFTED and not self._others_at(s.position)
                 and s.position.distance_to(middle) < min(config.EARLY_BASE_ON_THE_WAY, there - 8)]
        if found:
            self.target = middle.closest(found)
            log.info("[%s] strike: a base on the way, at (%.0f, %.0f)", self.bot.time_formatted, self.target.x, self.target.y)

    def _wait_for_eyes(self) -> bool:
        """No observer yet, and hidden enemies beat us before or we know that they make lurkers. Two minutes at most.

        A den seen at 7:10, an attack at 8:00, the first observer at 8:03 to 8:47: three practice games in a row lost about
        3,000 of army to lurkers nobody could see."""
        bot, lurkers = self.bot, self._lurkers()
        self.needs_eyes = self.needs_eyes or lurkers
        eyes = not self.needs_eyes or bool(bot.units({U.OBSERVER, U.OBSERVERSIEGEMODE}))
        if eyes or not lurkers:
            self._blind_since = bot.time
        return not eyes and (bot.time < self._eyes_until or lurkers and bot.time - self._blind_since < config.STRIKE_EYES_SECONDS)

    def _lurkers(self) -> bool:
        return config.PVZ_LURKER_EYES and any(t in self.bot.scouting.first_seen for t in LURKERS)

    def eyes_first(self) -> bool:
        """Does our only observer go along? After hidden enemies beat us, against lurkers, and whenever most of the army is out:
        an attack that had killed 5,175 for 700 met three lurkers, went home blind and lost 3,150 on the way, while the
        observer hung over ten units at home. It stays there if they have something hidden that raids bases."""
        if self.needs_eyes or self._lurkers():
            return True
        raiders = any(t in self.bot.scouting.first_seen for t in HIDDEN_RAIDERS)
        return config.EYES_WITH_MOST and not raiders and 2 * self.units().amount > self.army.units().amount

    def _ask_for_eyes(self) -> None:
        """The next strikes take an observer, and wait for one for a while."""
        self.needs_eyes, self._eyes_until = True, self.bot.time + config.STRIKE_EYES_SECONDS

    def _blind(self, body: list[Unit], middle: Point2, judged: bool = False) -> str | None:
        """Why the group should leave: what hits it can't be shot, and no observer is here to change that.

        Hidden enemies read as 0 health, so the odds against them are always perfect. Staged: 14 stalkers lost 11 to
        3 burrowed Lurkers without firing at them, and 3 with an observer.

        judged: there are others here that can be shot, and bot/judge.py decides about that fight. It counts the hidden ones.
        Halfway through a fight half of our health is gone, and then a single lurker or widow mine was enough for the rule
        here: 4 of 40 test games had an attack that turned round while it was winning.
        """
        bot, army = self.bot, self.army
        score = bot.state.score
        self._kills = [(at, value) for at, value in self._kills if bot.time - at < 6]
        self._kills.append((bot.time, score.killed_minerals_army + score.killed_vespene_army))
        if any(o.distance_to(middle) < 13 for o in bot.units({U.OBSERVER, U.OBSERVERSIEGEMODE})):
            return None
        hidden = [e for e in army.hidden_enemies() if e.distance_to(middle) < 14]
        dps = sum(army._dps(e, body[0]) for e in hidden)
        # Burrowed Lurkers are not listed at all, but we see their spines.
        spines = [e for e in bot.state.effects if e.id is EffectId.LURKERMP and any(p.distance_to(middle) < 14 for p in e.positions)]
        dps += len(spines) * FLAT_LURKER_DPS
        if not judged and dps * self._seconds_left(body, middle) > config.STRIKE_BLIND_SHARE * sum(u.health + u.shield for u in body):
            kinds = {e.type_id.name for e in hidden} | ({"LURKER"} if spines else set())
            return f"{len(hidden) + len(spines)} hidden enemies and no observer ({', '.join(sorted(kinds))})"
        self._fell = [(at, value) for at, value in self._fell if bot.time - at < 6]
        fell = sum(value for _, value in self._fell)
        # One stalker is 15% of an early group, and shots from high ground are no lurkers: it turned back from a won fight.
        if fell > (config.EARLY_BLIND_SHARE if self.early and config.EARLY_HITS else 0.15) * self._start_value:
            seen = [e for e in army.enemy_fighters() if e.can_be_attacked and e.distance_to(middle) < 16]
            # From the closest of us: the middle of a column in front of a Planetary Fortress is more than 14 away.
            static = (army.judge.forts(body) if config.FORTS
                      else bot.enemy_structures.of_type(STATIC_GROUND).closer_than(14, middle))
            # Those who did it may be dead by now. In 5 of 110 test games an attack that had just won its fight went home
            # because of the few that were left: 4,900 killed for 1,050 lost, and 4 enemies still in sight.
            # And not only when we lose a bit more than we kill: at the end of a won fight those fall that were hurt before.
            # In those seconds we killed 0.7 to 0.8 times what we lost (6 of 10 staged attacks were called off then, with
            # 4,100 to 4,800 killed for 2,650 to 4,200), and 0.05 to 0.55 times where Dark Templar and tanks did it.
            killed = self._kills[-1][1] - self._kills[0][1] if config.HIDDEN_COUNT else 0.0
            if not static and army.value(seen) + killed < (BLIND_KILLED if config.HIDDEN_COUNT else 1.0) * fell:
                return f"we lose units ({fell:.0f}) to something we can't see"
        return None

    def _seconds_left(self, body: list[Unit], middle: Point2) -> float:
        """How long the group has to stay to bring the base down, 30 stalkers need 6 seconds for a hatchery. No longer than
        config.STRIKE_BLIND_SECONDS, whatever comes after that is another decision."""
        most = config.STRIKE_BLIND_SECONDS
        halls = [s for s in self.bot.enemy_structures if s.distance_to(self.target) < 3] if self.target is not None else []
        if not halls or not config.HIDDEN_COUNT:
            return most
        hall = max(halls, key=lambda s: s.radius)
        health = hall.health + hall.shield or hall.health_max + hall.shield_max
        dps = sum(self.army._dps(u, hall) for u in body)
        walk = max(0.0, middle.distance_to(self.target) - 8) / config.STRIKE_WALK_SPEED
        return min(most, walk + health / max(dps, 1.0))

    def _observer_in_time(self, start: Point2) -> bool:
        """Will the observer be at the base when the group is? It is slower and left when we started to gather."""
        eyes = self.bot.units(U.OBSERVER)
        if not eyes:
            return True
        o = eyes.closest_to(self.target)
        return o.distance_to(self.lookout()) / o.real_speed <= start.distance_to(self.target) / config.STRIKE_WALK_SPEED

    def lookout(self) -> Point2:
        """Where an observer goes along: slower than the group, so it leaves first and waits short of the base."""
        group = self.units()
        middle = _middle(self.army._body(group)) if group else self.army.rally_point()
        if self.phase is Phase.ATTACK and middle.distance_to(self.target) < 22:
            return middle.towards(self.target, 4)
        return self.target.towards(middle, 13)

    def _winning_now(self, group: Units, verdict: Verdict | None) -> bool:
        """What we lost so far is gone, whether we stay or leave. Is what is left clearly stronger than what they have?"""
        if not config.TRADE_LOOKS_AHEAD or not self.army.judge.on:
            return False
        if verdict is not None:
            return verdict.way is Way.CLOSE_IN
        return early_lead(self.army.value(group), self.bot.scouting.army_estimate(), self.bot.pvp is not None)

    def _still_ahead(self, group: Units) -> bool:
        """On the way over: scouts may find the rest of their army. Better to hear it now than from the army itself.
        Only what somebody saw counts: the guess grows by 15 a second, and a small group turned back halfway for that alone.
        Whoever is a bit behind counts too: 4,650 of ours turned around for 2,700, because 11 of the 27 were still catching up."""
        sc = self.bot.scouting
        return self.army.value(group) >= config.EARLY_LEAD_TURN * (sc.army_seen() if config.EARLY_HITS else sc.army_estimate())

    def _fighting(self, group: Units, hall: Unit | None = None) -> Units:
        """Units with something to shoot at nearby. The army's own micro (bot/army.py) controls these. hall: we are there."""
        enemies = self.army.enemy_fighters()
        if config.HIDDEN_COUNT:      # we stay although something hidden is here (_blind): on with it, instead of stepping aside
            enemies = enemies.filter(lambda e: e.can_be_attacked)
        lures = self.army.march.lures("strike", group, enemies, hall)
        if self.early and config.EARLY_HITS:
            # Workers only once they can be hit: whoever turned to one 10 away left the group for it.
            soldiers, workers = enemies.exclude_type(WORKERS), enemies.of_type(WORKERS)
            return group.filter(lambda u: any(minds(u, e, lures) for e in soldiers.closer_than(12, u))
                                or any(u.target_in_range(w, 0.5) for w in workers))
        return group.filter(lambda u: any(minds(u, e, lures) for e in enemies.closer_than(12, u)))

    def _in_range(self, group: Units) -> Units:
        """Who can shoot at somebody from where he is."""
        enemies = self.army.enemy_fighters()
        return group.filter(lambda u: any(u.target_in_range(e) for e in enemies.closer_than(10, u)))

    def _retreat(self, group: Units) -> None:
        bot, army = self.bot, self.army
        rally = army.way_home.point("strike", group) if army.judge.on else army.rally_point()
        if group.closer_than(14, rally).amount >= 0.7 * group.amount or bot.time - self._since > 60:
            self._finish("home")
            return
        body = army._body(group)
        ratio, contact = self._odds(body, _middle(body))
        judge = army.judge
        if judge.staying("strike", group) if judge.on else contact and ratio >= config.STRIKE_TURN_RATIO:
            # Only part of their army chased us: take that trade.
            fighting = judge.in_the_fight("strike", group) or self._fighting(group)
            army._micro(fighting, _middle(list(fighting)) if fighting else rally, rally, away=True, name="strike")
            for u in group.tags_not_in(fighting.tags):
                u.move(rally)
            return
        serious = self._raid >= config.STRIKE_RECALL_VALUE
        where, theirs = (self._raid_at, self._raid) if serious else self._trouble or (rally, 0.0)
        called = serious or self._trouble is not None and bot.time - self._since < 8    # later it is over, or a raid
        need = config.RECALL_ENOUGH * theirs - army.value(army.units().tags_not_in(army.detached))
        base = bot.townhalls.closest_to(where).position if bot.townhalls else rally
        group = group.tags_not_in(army.recall.bring("strike", group, base, called, need))
        leave = army._pull_back if judge.on or config.EARLY_HITS and judge.enabled else army._fall_back
        leave(group, army.enemy_fighters(), rally, bot.already_pending_upgrade(Up.BLINKTECH) == 1)

    def _reinforce(self, group: Units) -> bool:
        """Keep the pressure up: new units walk over together, never one by one. True when a pack has left."""
        bot, army = self.bot, self.army
        if self.level < 2 or self._joining or bot.time < self._next_reinforce or army.second_front and army.attacking():
            return False    # with a second group out nobody is left at home to follow
        self._next_reinforce = bot.time + 5
        if config.PACKS and self._raid > config.PACK_MAX_RAID:
            return False    # their raid is worth an answer first
        everyone = self.pressing or self.early and config.EARLY_HITS    # _spare keeps a few home
        pack = self._spare(config.EARLY_PACK if self.early and config.EARLY_HITS else config.STRIKE_PACK, from_one_post=True)
        if config.PACKS and pack and not everyone:
            fighters = army.units().of_type(self._striker_types())
            n = pack_size(len(pack), fighters.tags_not_in(army.detached).amount, group.amount)
            pack = pack[:n] if n >= config.STRIKE_PACK else []
        if not pack:
            return False
        for u in pack:
            army.detached[u.tag] = ROLE
            self._joining.add(u.tag)
        self._joining_since = bot.time
        self._start_value += army.value(pack)
        log.info("[%s] strike: %d more units on the way to the %d there", bot.time_formatted, len(pack), group.amount)
        return config.PACKS

    # --------------------------------------------------------------- judging --
    def _odds(self, body: list[Unit], middle: Point2) -> tuple[float, bool]:
        """(our strength against what is around us, are we in or near a fight)."""
        army = self.army
        enemies = [e for e in army._enemies_around(middle, 18.0) if e.type_id not in WORKERS]
        enemies += [s for s in self.bot.enemy_structures.of_type(STATIC_GROUND)
                    if s.is_ready and s.distance_to(middle) < 13]
        if not enemies or not body:
            return 99.0, False
        return strength_ratio(army._side(body, enemies), army._side(enemies, body)), True

    def _target_stands(self) -> bool:
        near = [s for s in self.bot.scouting.structures.values() if s.position.distance_to(self.target) < 3]
        return any(s.type_id in TOWNHALLS for s in near) or (self._any_building and bool(near))

    @staticmethod
    def _too_big_for_home(their_value: float, home_value: float) -> bool:
        return their_value > max(config.STRIKE_RECALL_VALUE, config.STRIKE_INCOMING_RECALL * home_value)

    def _recall_value(self) -> float:
        """Attacks on our bases worth less than this never call the strike back. Pressing, home is nearly empty on
        purpose: only a good part of their army is worth turning everyone around for."""
        if self.early:      # both armies are small: so is an attack that can end the game
            army = self.army
            return max(config.EARLY_LEAD_RECALL, config.EARLY_LEAD_RECALL_SHARE * army.value(army.units()))
        if not self.pressing:
            return config.STRIKE_RECALL_VALUE
        return max(config.STRIKE_RECALL_VALUE, config.PRESS_RECALL_SHARE * self.bot.scouting.army_estimate())

    def _home_in_trouble(self, threats: Units) -> str | None:
        army = self.army
        least = self._recall_value()
        self._trouble = None
        attackers = [e for e in threats if e.type_id not in WORKERS]
        coming = self.bot.scouting.incoming_army()
        if coming and army.guarded:
            # The home guard deals with these. 34 units used to turn around with it, for six Mutalisks.
            where, worth = army.guarded
            if coming.center.distance_to(where) < config.GUARDED_NEAR and coming.value <= config.GUARDED_VALUE * worth:
                coming = None
        if coming and self._meets(coming):
            coming = None
        if not attackers and coming and self.bot.time - coming.last_seen <= 8.0:
            # Their army walks to our bases and slipped past the strike: go back before it arrives, not after.
            home_value = army.value(army.units().tags_not_in(army.detached))
            if coming.value >= least and self._too_big_for_home(coming.value, home_value):
                self._trouble = coming.base, coming.value
                return f"their army is heading for us ({coming.value:.0f} against {home_value:.0f} at home)"
        if not attackers or army.value(attackers) < least:
            return None
        home = list(army.units().tags_not_in(army.detached))
        static = army._static_side(_middle(attackers), attackers)
        ratio = strength_ratio(army._side(home, attackers).plus(static.dps, static.hp),
                               army._side(attackers, home or attackers))
        return f"home needs us ({ratio:.2f})" if ratio < config.STRIKE_HOME_RATIO else None

    def _meets(self, coming: ComingArmy) -> bool:
        """This army came out to meet us and is in a fight with us, so bot/judge.py decides. In a practice attack played on twice
        37 of ours turned round twice, 900 killed for 200 lost, because the 3,425 in front of them walked towards our bases."""
        here = [e for e in self.army._fought() if e.position.distance_to(coming.center) < config.FOUGHT_NEAR]
        return bool(here) and self.army.value(here) >= config.FOUGHT_SHARE * coming.value

    # ------------------------------------------------------------------- end --
    def called_home(self) -> None:
        """For tools/restage.py: the group with this role is on its way home because it is needed there."""
        self.phase, self._since = Phase.RETREAT, self.bot.time
        self._trouble = self.army.rally_point(), 0.0

    def _go_home(self, reason: str) -> None:
        self.phase, self._since = Phase.RETREAT, self.bot.time
        self._ended = self.bot.time
        killed = self._killed() - self._killed_at_start
        good = killed >= self._lost
        self.next_at = self.bot.time + (config.STRIKE_PAUSE if good else config.STRIKE_PAUSE_BAD)
        self.history.append({"t": round(self.bot.time), "killed": round(killed), "lost": round(self._lost),
                             "bases": self._bases_hit, "why": reason, "early": self.early, "size": round(self._start_value)})
        log.info("[%s] strike goes home: %s; killed %.0f, lost %.0f", self.bot.time_formatted, reason, killed, self._lost)

    def _finish(self, how: str) -> None:
        if self.phase is not Phase.RETREAT:
            self._go_home(how)
        for tag in [t for t, r in self.army.detached.items() if r == ROLE]:
            del self.army.detached[tag]
        self._joining.clear()
        self.phase = Phase.IDLE


def _middle(units: list[Unit]) -> Point2:
    n = len(units)
    return Point2((sum(u.position.x for u in units) / n, sum(u.position.y for u in units) / n))
