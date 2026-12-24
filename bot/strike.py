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
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId as Up
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.build_read import LIFTED, TOWNHALLS, WORKERS
from bot.combat import strength_ratio
from bot.scouting import NOT_ARMY
from bot.split import gathered

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)

ROLE = "strike"
SUPPORT = {U.SENTRY, U.HIGHTEMPLAR}
# Shoots at ground units: counted as part of the defence of a base.
STATIC_GROUND = {U.PHOTONCANNON, U.BUNKER, U.SPINECRAWLER, U.PLANETARYFORTRESS}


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


def lead_needed(minerals: float) -> float:
    """How many times our guess of their army ours must be before everyone goes. A bank that rebuilds ours lowers it."""
    if minerals < config.PRESS_BANK:
        return config.PRESS_LEAD
    huge = min(1.0, (minerals - config.PRESS_BANK) / (config.PRESS_BANK_HUGE - config.PRESS_BANK))
    return config.PRESS_BANK_LEAD - huge * (config.PRESS_BANK_LEAD - config.PRESS_BANK_HUGE_LEAD)


def should_press(ours: float, theirs: float, supply: float, minerals: float) -> bool:
    """(Nearly) full with a clearly bigger army than theirs, or full with a bank that rebuilds ours. Waiting only helps
    them: they keep growing and we can't."""
    return supply >= config.PRESS_SUPPLY and ours >= lead_needed(minerals) * theirs


def early_lead(group: float, theirs: float) -> bool:
    """Is the group we would send enough for their whole army, wherever it is? Before 8:30 we are often far ahead."""
    return group >= config.EARLY_LEAD_RATIO * theirs


def too_far_ahead(distance: dict[int, float], spread: float) -> set[int]:
    """Units more than `spread` closer to the target than the last quarter of the group: they wait."""
    if not distance:
        return set()
    order = sorted(distance.values())
    slow = order[int(0.75 * (len(order) - 1))]
    return {tag for tag, d in distance.items() if d < slow - spread}


def bad_trade(lost: float, killed: float, start_value: float) -> bool:
    """We are paying more than they are, and it is no longer small change."""
    return lost > config.STRIKE_LOSS_SHARE * start_value and lost > killed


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
        self._next_reinforce = 0.0
        self._bases_hit = 0
        self._logged = -99.0
        self._looked = -99.0
        self._ended = -999.0
        self._waited = 0.0        # seconds the leaders have been waiting for the rest
        self._stepped = 0.0
        self.pressing = False     # nearly everyone goes, and home gets by on what warps in
        self.early = False        # before the usual time, because their army is far smaller than ours
        self.history: list[dict] = []

    # --------------------------------------------------------------- queries --
    def units(self) -> Units:
        tags = {t for t, r in self.army.detached.items() if r == ROLE}
        return self.army.units().tags_in(tags)

    @property
    def attacking(self) -> bool:
        return self.phase in (Phase.GATHER, Phase.ATTACK)

    def _striker_types(self) -> set[U]:
        if self.pressing or (self.early and config.EARLY_LEAD_ALL):
            # Everyone, also the slow and the short-ranged ones: they soak up shots and cast shields.
            return {u.type_id for u in self.army.units()}
        types = {U.STALKER, U.IMMORTAL, U.COLOSSUS}
        if Up.CHARGE in self.bot.state.upgrades:
            types.add(U.ZEALOT)     # without Charge they never reach anything
        return types

    def _killed(self) -> float:
        sc = self.bot.state.score
        return sc.killed_value_units + sc.killed_value_structures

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

    def _next_target(self, bases: list[Base]) -> Base | None:
        target = pick_base(bases)
        self._any_building = target is None and config.LEAD
        return self._last_building() if self._any_building else target

    def _last_building(self) -> Base | None:
        """No base of theirs known any more: any building we remember will do, the closest one first."""
        front = self.army.rally_point()
        left = [s for s in self.bot.scouting.structures.values()
                if s.type_id not in LIFTED and s.type_id not in TOWNHALLS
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
            self._lost += self._unit_value.pop(tag, 0.0)

    # ------------------------------------------------------------------ step --
    def step(self, threats: Units) -> None:
        from bot.army import Mode

        if self.level <= 0:
            return
        group = self.units()
        if self.phase is Phase.IDLE:
            if self.army.mode is Mode.DEFEND:
                self._maybe_launch(threats)
            return
        if self.army.mode is Mode.ATTACK or not group:
            self._finish("joined the main attack" if group else "group lost")
            return
        for u in group:
            cost = self.bot.calculate_unit_value(u.type_id)
            self._unit_value[u.tag] = cost.minerals + cost.vespene
        self._joining &= group.tags
        if self.bot.time >= config.STRIKE_FROM:
            self.early = False      # from here on the usual rules say who may go and when to leave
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
        ours = army.value(army.units())
        self.pressing = army.has_lead(ours)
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
            return
        cluster = bot.scouting.enemy_army_cluster(max_age=20.0)
        group = self._spare(self._fewest())
        target = self._next_target(bases)
        # Their army unseen is no reason to stay: the group judges what it meets and can leave.
        wait = None
        small = self._recall_value() if self.early else config.STRIKE_RECALL_VALUE
        if army.value([e for e in threats if e.type_id not in WORKERS]) >= small:
            wait = "our bases are under attack"
        elif cluster and cluster[1] > config.STRIKE_INCOMING_SHARE * ours and bot.scouting.incoming() is not None:
            wait = "their army is coming"      # meet it at home, then hit back
        elif cluster and bot.scouting.incoming() is not None and self._too_big_for_home(
                cluster[1], ours - army.value(group)):
            wait = "their army is close, home would be too weak"
        elif target is None:
            wait = "no enemy base known"
        elif not group:
            wait = "not enough units to spare"
        elif not self.pressing and army.value(group) < config.STRIKE_ARMY_RATIO * their_army:
            wait = f"they have more army ({their_army:.0f} seen, {army.value(group):.0f} to send)"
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
        """Before STRIKE_FROM: is what we could send now far more than their whole army, and have we just seen it?"""
        sc, now = self.bot.scouting, self.bot.time
        if not config.EARLY_LEAD or not config.EARLY_LEAD_FROM <= now < config.STRIKE_FROM:
            return False
        self.early = True       # decides who may go
        group = self.army.value(self._spare(config.EARLY_LEAD_UNITS))
        theirs, known = sc.army_estimate(), sc.army_info_fresh() and sc.army_located()
        if now - self._looked > 15:
            self._looked = now
            log.info("[%s] early lead? %.0f could go, they have about %.0f%s", self.bot.time_formatted, group, theirs,
                     "" if known else ", but we have not seen enough of it lately")
        return known and group > 0 and early_lead(group, theirs)

    def _fewest(self) -> int:
        return config.EARLY_LEAD_UNITS if self.early else config.STRIKE_MIN_UNITS

    def _spare(self, minimum: int, from_one_post: bool = False) -> list[Unit]:
        """Units we can send without leaving home too weak, closest to the rally point first. Empty if fewer than `minimum`.

        from_one_post: while the army stands split at two bases, take them all from the half that has more to give."""
        home = self.army.units().tags_not_in(self.army.detached)
        fit = home.of_type(self._striker_types()).filter(
            lambda u: u.shield > (0.3 if self.pressing or self.early else 0.6) * u.shield_max)
        guards, along = home, []
        if config.LEAD:
            # Sentries and templar hold no base on their own: they don't count as guards, and go along on top.
            guards, along = home.exclude_type(SUPPORT), list(fit.of_type(SUPPORT))
            fit = fit.exclude_type(SUPPORT)
        n = group_size(fit.amount, guards.amount, self.pressing, self.units().amount if config.LEAD else 0)
        if self.early:
            n = min(fit.amount, home.amount - len(along) - config.EARLY_LEAD_KEEP)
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
        together = gathered([u.position for u in group], spot, config.MUSTER_RADIUS, config.MUSTER_SHARE)
        if together or self.bot.time - self._since > config.STRIKE_GATHER_SECONDS:
            self.phase, self._since = Phase.ATTACK, self.bot.time
            return
        for u in group:
            u.attack(spot)

    def _attack(self, group: Units) -> None:
        bot, army = self.bot, self.army
        self._reinforce(group)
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
            if u is None or u.distance_to(middle) < 10:
                self._joining.discard(tag)

        ratio, contact = self._odds(body, middle)
        if bot.time - self._logged > 10:
            self._logged = bot.time
            log.info("[%s] strike: %d of %d together at (%.0f, %.0f), %.0f from the target, %d joining, odds %.2f",
                     bot.time_formatted, len(body), core.amount, middle.x, middle.y, middle.distance_to(self.target),
                     len(self._joining), ratio)
        # Full supply and money in the bank: we rebuild what we lose, so an even trade is good for us.
        rich = bot.supply_used >= 180 and bot.minerals >= config.STRIKE_RICH_BANK
        if contact and ratio < (config.STRIKE_LEAVE_RATIO_RICH if rich else config.STRIKE_LEAVE_RATIO):
            self._go_home(f"their army is stronger here ({ratio:.2f})")
        elif bad_trade(self._lost, self._killed() - self._killed_at_start, self._start_value):
            self._go_home("bad trade")
        elif core.amount < self._fewest() // 2:
            self._go_home("group too small")
        elif (self.early and not contact and middle.distance_to(self.target) > config.EARLY_LEAD_COMMIT
              and not self._still_ahead(core)):
            self._go_home(f"they have more than we thought (about {bot.scouting.army_estimate():.0f})")
        if self.phase is Phase.RETREAT:
            self._retreat(group)
            return
        if not self._target_stands():
            self._bases_hit += 1
            log.info("[%s] strike: base at (%.0f, %.0f) is gone", bot.time_formatted, self.target.x, self.target.y)
            following = self._next_target(self._bases()) if self.level >= 2 else None
            if following is None:
                self._go_home("base destroyed")
                self._retreat(group)
                return
            self.target = following.position
        # Stay together on the way: whoever is far ahead stands still until the rest has caught up. (Walking
        # back to the middle instead made two halves chase each other for a minute.)
        ahead: set[int] = set()
        if not contact and len(body) < 0.8 * core.amount and middle.distance_to(self.target) > 15:
            ahead = too_far_ahead({u.tag: u.distance_to(self.target) for u in core}, config.STRIKE_SPREAD)
        self._waited = self._waited + bot.time - self._stepped if ahead else 0.0
        self._stepped = bot.time
        rally = army.rally_point()
        hall = [s for s in bot.enemy_structures if s.type_id in TOWNHALLS and s.distance_to(self.target) < 3]
        fighting = self._fighting(group)
        army._micro(fighting, self.target, rally, away=True)
        for u in group.tags_not_in(fighting.tags):
            if u.tag in self._joining:
                u.attack(middle)
            elif u.tag in ahead:
                u.hold_position()
            elif hall and not hall[0].is_snapshot and u.distance_to(self.target) < 12:
                u.attack(hall[0])
            else:
                u.attack(self.target)

    def _still_ahead(self, core: Units) -> bool:
        """On the way over: scouts may find the rest of their army. Better to hear it now than from the army itself."""
        return self.army.value(core) >= config.EARLY_LEAD_TURN * self.bot.scouting.army_estimate()

    def _fighting(self, group: Units) -> Units:
        """Units with something to shoot at nearby. The army's own micro (bot/army.py) controls these."""
        enemies = self.army.enemy_fighters()
        return group.filter(lambda u: bool(enemies.closer_than(12, u)))

    def _retreat(self, group: Units) -> None:
        bot, army = self.bot, self.army
        rally = army.rally_point()
        if group.closer_than(14, rally).amount >= 0.7 * group.amount or bot.time - self._since > 60:
            self._finish("home")
            return
        body = army._body(group)
        ratio, contact = self._odds(body, _middle(body))
        if contact and ratio >= config.STRIKE_TURN_RATIO:
            # Only part of their army chased us: take that trade.
            fighting = self._fighting(group)
            army._micro(fighting, _middle(list(fighting)) if fighting else rally, rally, away=True)
            for u in group.tags_not_in(fighting.tags):
                u.move(rally)
            return
        army._fall_back(group, army.enemy_fighters(), rally, bot.already_pending_upgrade(Up.BLINKTECH) == 1)

    def _reinforce(self, group: Units) -> None:
        """Keep the pressure up: new units walk over together, never one by one."""
        bot = self.bot
        if self.level < 2 or self._joining or bot.time < self._next_reinforce:
            return
        self._next_reinforce = bot.time + 5
        pack = self._spare(config.STRIKE_PACK, from_one_post=True)
        if not pack:
            return
        for u in pack:
            self.army.detached[u.tag] = ROLE
            self._joining.add(u.tag)
        self._start_value += self.army.value(pack)
        log.info("[%s] strike: %d more units on the way to the %d there", bot.time_formatted, len(pack), group.amount)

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
        attackers = [e for e in threats if e.type_id not in WORKERS]
        cluster = self.bot.scouting.enemy_army_cluster(max_age=8.0)
        if not attackers and cluster and self.bot.scouting.incoming() is not None:
            # Their army walks to our bases and slipped past the strike: go back before it arrives, not after.
            home_value = army.value(army.units().tags_not_in(army.detached))
            if cluster[1] >= least and self._too_big_for_home(cluster[1], home_value):
                return f"their army is heading for us ({cluster[1]:.0f} against {home_value:.0f} at home)"
        if not attackers or army.value(attackers) < least:
            return None
        home = list(army.units().tags_not_in(army.detached))
        static = army._static_side(_middle(attackers), attackers)
        ratio = strength_ratio(army._side(home, attackers).plus(static.dps, static.hp),
                               army._side(attackers, home or attackers))
        return f"home needs us ({ratio:.2f})" if ratio < config.STRIKE_HOME_RATIO else None

    # ------------------------------------------------------------------- end --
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
