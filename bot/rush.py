"""Holding an early rush: notice that we are weaker, buy army first, and fight as one group with the probes.

Why this exists (research/early-rushes.md has the numbers). A zergling flood beat us at 5:59 on the ladder on
2026-12-24, and a practice copy of it beat the bot of that day on every ladder map. Replays showed the same things:

- **We didn't notice.** "Outmatched" compared what armies cost. 21 zerglings cost less than two stalkers and two
  sentries, and beat them easily. So the bot kept buying probes and saved for a third nexus during the attack.
  Now both sides are compared by damage and hp (`strength_ratio`), and units seen far from home count too.
- **We fought in pieces.** Stalkers stepped back from melee units one by one, in every direction, while probes were
  called to fight and sent back to mine every second. Now, while we are weaker, everyone fights around one spot in the
  mineral line, where only a few zerglings can reach each unit, and the probes there join and stay until it is over.
- **We never cleaned up.** After holding, an army of 2,400 stood at home for three minutes next to a hatchery on our
  natural, with 26 probes on one base. Once we are clearly stronger, everyone kills what they built on our side.

It only acts before config.RUSH_UNTIL and only while the attack is a real match for us: a stronger army fights the
normal way (bot/army.py). Probes that run from a fight they can't win are bot/probe_safety.py's job, not this one's.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Iterable
from typing import TYPE_CHECKING

from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config, locusts
from bot.build_read import WORKERS, Signal
from bot.bunker_watch import BunkerWatch, bunker_crew
from bot.cannon_nest import CannonNest
from bot.cannon_watch import CannonWatch
from bot.combat import Side, strength_ratio
from bot.per_step import per_step
from bot.power import can_start
from bot.shots import loaded

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)

MELEE = {U.ZERGLING, U.ZEALOT}
ROACHES = {U.ROACH, U.ROACHBURROWED, U.RAVAGER}
HALLS = {U.HATCHERY, U.LAIR, U.HIVE, U.NEXUS, U.COMMANDCENTER, U.ORBITALCOMMAND, U.PLANETARYFORTRESS}
ARMED = {U.SPINECRAWLER, U.BUNKER, U.PHOTONCANNON}
# What we kill first of a proxy: what shoots, then what powers or makes units.
CLEAR_FIRST = [ARMED, {U.PYLON}, {U.GATEWAY, U.WARPGATE, U.BARRACKS, U.FACTORY, U.STARPORT, U.SPAWNINGPOOL}, HALLS]
IGNORED = {U.CREEPTUMOR, U.CREEPTUMORBURROWED, U.CREEPTUMORQUEEN, U.BARRACKSFLYING, U.FACTORYFLYING, U.STARPORTFLYING,
           U.COMMANDCENTERFLYING, U.ORBITALCOMMANDFLYING}
MARINE_DPS = 10.0                     # of each in a Bunker, four at most
ZEALOT = Side(18.6, 150.0)
STAY_HOME = {U.QUEEN, U.SPINECRAWLER, U.SPINECRAWLERUPROOTED}   # seen by a scout, but not on their way to us


# ------------------------------------------------------------------ pure --
def mostly_melee(counts: dict[U, float]) -> bool:
    """counts: what the attackers are worth, by type. True when zerglings and zealots are most of it.

    Workers don't count either way. An early pool brings its drones and is still melee. SCVs in front of marines are
    not: against Firo's rush the group stood in the mineral line and was shot there.
    """
    fighters = {t: v for t, v in counts.items() if t not in WORKERS}
    if not fighters:
        return bool(counts)
    return sum(v for t, v in fighters.items() if t in MELEE) >= config.RUSH_MELEE_SHARE * sum(fighters.values())


def brings_roaches(counts: dict[U, float]) -> bool:
    """counts: as above. Zealots are for zerglings only. Staged for the same minerals, 7 stalkers and 10 zealots beat
    12 roaches, 3 ravagers and 26 zerglings once in four fights, 11 stalkers and 5 zealots three times."""
    fighters = sum(v for t, v in counts.items() if t not in WORKERS)
    return fighters > 0 and sum(counts.get(t, 0.0) for t in ROACHES) >= config.FLOOD_ROACHES * fighters


def all_workers(foes: Iterable[Unit]) -> bool:
    """A worker rush at our probes. Both sides hit equally hard then, so it counts how many of ours reach one of theirs at once and who is
    hit twice in a row: bunched up as against zerglings (bot/probe_fight.py) we lost 3.3 probes for all 12 of theirs, one by one 5.8."""
    kinds = [e.type_id in WORKERS for e in foes]
    return config.BUNCH_WORKERS and len(kinds) >= config.SWARM_FROM and all(kinds)


def group_up(ratio: float, before: bool, everybody: float = 0.0) -> bool:
    """Fight as one group with the probes? The bar to stop is higher than the bar to start, so nobody turns around
    every second. ratio: our units near this base against the attackers. everybody: the same with all of ours, wherever they stand."""
    if everybody >= config.RUSH_CRUSH * (config.RUSH_CRUSH_UNTIL if before else 1.0):
        return False
    return ratio < (config.RUSH_GROUP_UNTIL if before else config.RUSH_GROUP_BELOW)


def only_an_opening(ratio: float, supply: float, expanded: bool, before: bool) -> bool:
    """An early pool whose zerglings our first units beat with ease. ratio: our army against every fighter seen so far and
    not killed. Once decided, one more zergling that shows up changes nothing."""
    if before:
        return ratio >= config.POOL_OVER_UNTIL_RATIO
    return ratio >= config.POOL_OVER_RATIO and supply >= (config.POOL_OVER_SUPPLY if expanded else config.POOL_OVER_SUPPLY_BLIND)


def on_our_side(ours: float, theirs: float, hall: bool) -> bool:
    """Is a building this far from our natural or main, and this far from theirs, a proxy? A base of theirs only
    counts right next to ours: on small maps their third can be closer to us than a proxy."""
    return ours < (config.FOOTHOLD_HALL if hall else config.FOOTHOLD_REACH) and ours < 0.7 * theirs


def on_our_half(spot: Point2, ours: list[Point2], theirs: list[Point2]) -> bool:
    """Is this place closer to one of our bases than to one of theirs?"""
    return min(spot.distance_to(p) for p in ours) < min(spot.distance_to(p) for p in theirs)


def worth_cancelling(progress: float, hp: float, hp_max: float) -> bool:
    """A building that is shot down before it is finished. It starts at a tenth of its hit points and gains with
    time, so little hp only means danger once it is a bit further along."""
    return progress > 0.12 and hp < config.CANCEL_BELOW * hp_max


def out_of_reach(spots: list[Point2], guns: list[Point2]) -> Point2:
    """The first of these places that no cannon covers, else the one furthest from them."""
    def clear(p: Point2) -> float:
        return min((p.distance_to(g) for g in guns), default=99.0)
    return next((p for p in spots if clear(p) > config.GUN_REACH), None) or max(spots, key=clear)


def probes_to_win(army: Side, probe: Side, enemy: Side, available: int, ratio: float) -> int | None:
    """The fewest probes that make the army this much stronger than the attackers, or None if all of them don't."""
    for n in range(0, available + 1):
        if strength_ratio(army.plus(n * probe.dps, n * probe.hp), enemy) >= ratio:
            return n
    return None


def ratio_at_proxy(ours: Side, there: Side, makers: int) -> float:
    """How much stronger we are than the enemies there plus one more unit from each gateway or barracks.

    Those come out one at a time and die one at a time, so under the square law each adds the square of itself, not of
    the whole: three zealots and four gateways fight like 3.6 zealots. Counted as seven at once, groups of 7 to 12 units
    turned around in front of four hidden gateways up to seven times a game, and all four still stood at 6:30.
    """
    return strength_ratio(ours, Side(there.dps * there.hp + makers * ZEALOT.dps * ZEALOT.hp, 1.0))


def on_its_way_to_build(w: Unit) -> bool:
    """This probe carries a building order: pulled into a fight, it would never place the building."""
    return bool(w.orders) and w.orders[0].ability.id.name.startswith("PROTOSSBUILD")


def stays_home(time: float, supply: float, expanded: bool, fighters: int, coming: int) -> bool:
    """An early pool that pays for a second base and keeps its few zerglings at home.

    WITHOUTNUMBER again, 2026-12-24: at 2:17 our scout had seen a queen, all six zerglings in their main and the second hatchery. We
    waited until 3:05 for an army twice as strong as those six, and had 43 probes at 6:00 instead of 60. One or two that look around on
    our half are scouts."""
    return (config.POOL_AT_HOME and expanded and time >= config.POOL_AT_HOME_FROM and supply >= config.POOL_AT_HOME_SUPPLY
            and fighters <= config.POOL_AT_HOME_MOST and coming <= config.POOL_AT_HOME_SCOUTS)


# ------------------------------------------------------------------- bot --
class RushDefense:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self.grouped = False                  # fighting around `stand` with the probes
        self.stand: Point2 | None = None
        self.weaker_at = -999.0               # last time the enemy army we know of was a match for ours
        self.under_attack_at = -999.0         # last time enemy fighters were at our bases
        self._lings_at = -999.0
        self.roaches = False                  # the enemies we know of are not only zerglings
        self.striking = False                 # everyone goes for them, instead of waiting in the mineral line
        self._gather_since = -999.0
        self._fight_at = -999.0
        self._base: int | None = None         # the base being fought for
        self.ratio: float | None = None       # our army against the enemy army seen lately; None: nobody seen
        self.near_ratio = 99.0                # and against those of them on our half of the map
        self._alive: dict[int, Unit] = {}     # every enemy fighter ever seen that we didn't see die
        self.pool_over = False                # an early pool was read, but it was only an opening
        self.beaten = False                   # an early attack came, and what is left of it is no match for us
        self._beaten_at = -999.0
        self.clearing: Point2 | None = None   # the enemy building on our side that a group is killing
        self._gone: set[int] = set()          # that group
        self.raid = Units([], self.bot)       # the attackers it leaves to the units at home
        self._proxy: Point2 | None = None     # an enemy building on our side, whether we can kill it yet or not
        self._guns: list[Point2] = []         # their finished cannons, bunkers and spine crawlers near our bases
        self._biters: dict[int, float] = {}   # enemy workers that hit one of ours, and when they last did
        self._bitten: dict[int, float] = {}   # hit points of our probes that have an enemy worker next to them
        self.cannons = CannonWatch(self)
        self.nest = CannonNest(self)
        self.bunkers = BunkerWatch(self)

    @property
    def early(self) -> bool:
        return config.RUSH_DEFENSE and self.bot.time < config.RUSH_UNTIL

    # ------------------------------------------------------------ noticing --
    def look(self, threats: Units) -> None:
        """Once per step, before anything is decided: how strong are they, against what we have?"""
        self._guns = self._find_guns()
        self._proxy = self.foothold() if config.RUSH_DEFENSE and self.bot.time < config.CLEAR_UNTIL else None
        self.cannons.step()
        self.nest.look(threats)
        if not self.early:
            self.beaten = False
            return
        self._watch_workers()
        bot, army = self.bot, self.army
        if any(t.type_id != U.PHOENIX for t in threats):    # one of these, real or a hallucination, only looks
            self.under_attack_at = bot.time
        known = self.known_enemies() + [t for t in threats if t.type_id in WORKERS]
        self._alive.update((e.tag, e) for e in known if e.type_id not in WORKERS)
        lings = sum(1 for e in known if e.type_id == U.ZERGLING)
        by_type = self._worth(known)
        if self.flood_read() or (lings >= config.FLOOD_LINGS and mostly_melee(by_type)):
            self._lings_at = bot.time
        self.roaches = brings_roaches(by_type)
        self.pool_over = bot.scouting.pool_over = self._pool_is_over()
        self.beaten = self._is_beaten()
        if not known:
            self.ratio, self.near_ratio = None, 99.0
            return
        self.ratio = self._against(known)
        # Those on our half of the map are on their way. A bigger army that stays at home is no attack, unless the
        # scouting read one: in 63 ladder games a fight followed within a minute 17% of the time, against 11% when ours
        # was bigger. Counting it cost a quarter of our probes in a normal game.
        near = self._on_their_way(known)
        self.near_ratio = self._against(near) if near else 99.0
        checks = [(near, config.RUSH_MIN_WORTH_NEAR, config.RUSH_NEAR_RATIO)]
        if self._attack_read():
            checks.append((known, config.RUSH_MIN_WORTH, config.RUSH_WEAKER_RATIO))
        for foes, needed, enough in checks:
            worth = sum(self._worth(foes).values())
            if worth >= needed and self._against(foes) < enough:
                if bot.time - self.weaker_at > 30:
                    log.info("[%s] rush: %d enemy fighters known, worth %.0f, %d of them near us, ratio %.2f",
                             bot.time_formatted, len(foes), worth, len(near), self._against(foes))
                self.weaker_at = bot.time
                break

    def _against(self, foes: list[Unit]) -> float:
        """Our whole army against these."""
        ours = list(self.army.units())
        return strength_ratio(self.army._side(ours, foes), self.army._side(foes, ours)) if ours else 0.0

    def _attack_read(self) -> bool:
        """The scouting says that they build up for an early attack: then their army counts wherever it stands."""
        read = self.bot.scouting.read
        return self.flood_read() or any(read.has(s) for s in (Signal.EARLY_POOL, Signal.PROXY, Signal.WORKER_RUSH,
                                                              Signal.ONE_BASE, Signal.TIMING_ATTACK))

    def _on_their_way(self, known: list[Unit]) -> list[Unit]:
        """Those that were on our half of the map when we last saw them."""
        bot = self.bot
        scouting = bot.scouting
        ours = [n.position for n in bot.townhalls] + [p for p in (bot.start_location, bot.natural) if p is not None]
        theirs = [p for p in (scouting.enemy_main_guess, scouting.enemy_natural()) if p is not None]
        return [e for e in known if on_our_half(e.position, ours, theirs)]

    def on_unit_destroyed(self, tag: int) -> None:
        self._alive.pop(tag, None)

    def _watch_workers(self) -> None:
        """Which enemy workers hit our probes?

        One or two of them are no rush, so nobody reacted to them. After a practice worker rush that we had beaten, the
        last enemy probe stayed in our mineral line and killed one of ours every ten seconds for five minutes.
        """
        bot = self.bot
        theirs = bot.enemy_units.of_type(WORKERS)
        before, self._bitten = self._bitten, {}
        if not theirs:
            return
        for w in bot.workers:
            biter = theirs.closest_to(w)
            if biter.distance_to(w) < 2.5:
                self._bitten[w.tag] = w.health + w.shield
                if self._bitten[w.tag] < before.get(w.tag, 0.0):
                    self._biters[biter.tag] = bot.time

    def save_refunds(self) -> None:
        """Three quarters of the price come back for an unfinished building that is about to die: 300 for a nexus."""
        if not config.RUSH_DEFENSE:
            return
        self._drop_natural()
        for s in self.bot.structures.not_ready:
            dying = (worth_cancelling(s.build_progress, s.health + s.shield, s.health_max + s.shield_max)
                     and self.army.enemy_fighters().closer_than(10, s))
            # A nexus next to finished cannons can't be mined at, and dies. One Marine in a Bunker needs four minutes for it.
            hopeless = (s.type_id == U.NEXUS and not self.lone_bunker and self.covered(s.position, config.GUN_REACH_NEXUS)
                        and self.army.army_supply() < config.CLEAR_SUPPLY / 2)
            if dying or hopeless:
                log.info("[%s] %s is about to die, cancelled", self.bot.time_formatted, s.type_id.name)
                s(AbilityId.CANCEL_BUILDINPROGRESS)

    def _drop_natural(self) -> None:
        """Hidden barracks or gateways were found and our natural has just been started: take the 300 back.

        Against a copy of Firo's rush (3 barracks, 11 SCVs) the natural died anyway and cost us 1 to 34 probes. Cancelled
        at 1:31, it paid for a zealot at 2:00 and four units by 3:15: one probe lost in each of 3 games."""
        if not self.early or not self.bot.scouting.read.response.drop_natural:
            return
        for n in self.bot.townhalls.not_ready:
            if n.build_progress < config.DROP_NATURAL_PROGRESS:
                log.info("[%s] hidden production near us: natural cancelled", self.bot.time_formatted)
                n(AbilityId.CANCEL_BUILDINPROGRESS)

    def known_enemies(self) -> list[Unit]:
        """Fighters seen in the last config.RUSH_MEMORY seconds, wherever they were."""
        now = self.bot.time
        return [u for u, at in self.army._seen.values()
                if now - at < (locusts.LIVE if u.type_id in locusts.LOCUSTS else config.RUSH_MEMORY) and u.type_id not in STAY_HOME]

    def _worth(self, units: list[Unit]) -> dict[U, float]:
        out: dict[U, float] = {}
        for u in units:
            cost = self.bot.calculate_unit_value(u.type_id)
            out[u.type_id] = out.get(u.type_id, 0.0) + cost.minerals + cost.vespene + locusts.worth([u])
        return out

    def flood_read(self) -> bool:
        """The scouting's read of many zerglings on the way (bot/build_read.py)."""
        flood = getattr(Signal, "LING_FLOOD", None)
        return flood is not None and self.bot.scouting.read.has(flood)

    @property
    def weaker(self) -> bool:
        """Army before economy and tech."""
        return (self.early and not self.ahead
                and (self.bot.time - self.weaker_at < config.RUSH_HOLD_SECONDS or self.flood_read()))

    @property
    def ahead(self) -> bool:
        """The army beats everything we have seen lately with ease: back to a normal economy.

        In practice games against an early pool we had four times their army at 3:45 and still put units first. The
        natural started at 4:34 instead of 4:04."""
        if self.pool_over or self.beaten:
            return True
        # Of a zergling flood only the first few have been seen when it is read.
        enough = config.RUSH_AHEAD_FLOOD if self.flood_read() else config.RUSH_AHEAD_SUPPLY
        return self.army.army_supply() >= enough and (self.ratio is None or self.ratio >= config.RUSH_AHEAD_RATIO)

    def _is_beaten(self) -> bool:
        """The early attack came and lost. Nobody is here any more, and those that got away are no match for our army.

        Hidden gateways or an early pool stay in the scouting's read for minutes. In practice games we had 10 times what was left
        of them at 4:15, and until 5:30 still put every mineral into units: one probe every 12 seconds, 38 of them at 6:30."""
        bot = self.bot
        if (not config.RUSH_BEATEN or self.under_attack_at < 0 or self._proxy is not None or self.flood_read()
                or bot.time - self.under_attack_at < config.RUSH_BEATEN_QUIET or self.army.army_supply() < config.RUSH_BEATEN_SUPPLY):
            return False
        ratio = self._against(list(self._alive.values())) if self._alive else 99.0
        if ratio < config.RUSH_BEATEN_RATIO:
            return False
        if not self.beaten and bot.time - self._beaten_at > 30:
            log.info("[%s] rush: beaten, %d of them left, ratio %.1f: economy again", bot.time_formatted, len(self._alive), ratio)
        self._beaten_at = bot.time
        return True

    def _pool_is_over(self) -> bool:
        """Was their early pool only an opening? Then the read ends (bot/build_read.py) and our economy goes on.

        WITHOUTNUMBER beat us that way on the ladder: a pool at 0:18, a second base at 1:54, six zerglings until 3:00.
        Our second base came at 3:37 (in the practice copy at 4:07, behind nine zealots), and at 9:00 they had 73
        drones against 52 probes. How many we saw in the last 40 s is not enough here: the rest may be hiding."""
        bot = self.bot
        if (not config.POOL_OVER or bot.time > config.EARLY_POOL_UNTIL or self.proxied
                or self.flood_read() or not (self.pool_over or bot.scouting.read.has(Signal.EARLY_POOL))):
            return False
        left = list(self._alive.values())
        main = bot.scouting.enemy_main_guess
        halls = [s.position for s in bot.scouting.structures.values() if s.type_id in HALLS]
        expanded = sum(p.distance_to(main) < p.distance_to(bot.start_location) for p in halls) >= 2   # not a hatchery on our side
        supply = self.army.army_supply()
        if not stays_home(bot.time, supply, expanded, len(left), len(self._on_their_way(left))):
            if bot.time < config.POOL_OVER_FROM and not self.pool_over:
                return False
            if not only_an_opening(self._against(left) if left else 99.0, supply, expanded, self.pool_over):
                return False
        if not self.pool_over:
            log.info("[%s] the early pool was only an opening (%d fighters left of it): economy again",
                     bot.time_formatted, len(self._alive))
            self.weaker_at = self.army.outmatched_at = -999.0
        return True

    @property
    def proxied(self) -> bool:
        """Hidden gateways or barracks near us, read before they can have sent much: a second gateway right away,
        without waiting for the core. (Found by the "Spot early rushes sooner" thread: 445 to 555 minerals lay unused
        at 2:00 with one gateway.)"""
        return (config.RUSH_DEFENSE and self.bot.time < config.IMMINENT_UNTIL
                and self.bot.scouting.read.has(Signal.PROXY))

    @property
    def imminent(self) -> bool:
        """An attack that arrives before or with our first stalker: an early pool or proxied gateways or barracks."""
        read = self.bot.scouting.read
        return (config.RUSH_DEFENSE and self.bot.time < config.IMMINENT_UNTIL and not self.ahead
                and (read.response.rushed or read.has(Signal.PROXY) or read.has(Signal.WORKER_RUSH)))

    @property
    def air(self) -> bool:
        """Flyers are part of it, from hidden Stargates for example: only stalkers shoot up, and each takes 50 gas.

        In a practice game against a hidden Stargate, read at 2:40, our probes left the gas like in any rush. At 4:15 we had
        five stalkers and six zealots."""
        return config.RUSH_AIR_GAS and self.early and self.bot.scouting.read.has(Signal.AIR)

    def units_first(self) -> U | None:
        """What an idle gateway makes next while a rush is on its way. It comes before any building, warpgate or probe.

        Read as a proxy at 1:40, we used to buy two pylons, two gateways and warpgate until 2:28, and met five zealots
        at 2:45 with one of our own. (config.FIRST_ZEALOT, off: also one zealot while the core builds, without a read.)
        """
        bot = self.bot
        if not config.RUSH_DEFENSE or bot.supply_left < 2 or not can_start(bot.structures(U.GATEWAY)):
            return None
        if self.imminent or (bot.time < config.UNITS_FIRST_UNTIL and bot.macro.under_threat() and not self.ahead):
            return self.army.desired_type()
        if (not bot.structures(U.CYBERNETICSCORE).ready and self.army.early_zealot_cap() and not bot.units(U.ZEALOT)
                and not bot.already_pending(U.ZEALOT)):
            return U.ZEALOT
        return None

    @property
    def lings(self) -> bool:
        """Many zerglings: zealots beat them for their price, stalkers and sentries don't."""
        return self.early and self.bot.time - self._lings_at < config.FLOOD_HOLD_SECONDS

    @property
    def flood_mix(self) -> dict[str, float]:
        """What the gateways build while there are that many."""
        return config.FLOOD_MIX_ROACHES if self.roaches else config.FLOOD_MIX

    @property
    def fighting(self) -> bool:
        """Enemies are at our bases or were a moment ago: no saving for a nexus or tech now."""
        return self.early and self.bot.time - self.under_attack_at < config.RUSH_FIGHT_SECONDS

    @property
    def pressed(self) -> bool:
        """The same, and they are not just a few that our army beats with ease. Their whole army, which our scout saw at their
        base, does not count here: then any two units in front of our natural stopped the robotics facility and Blink."""
        return self.fighting and self.near_ratio < config.RUSH_AHEAD_RATIO

    @property
    def all_hands(self) -> bool:
        """No lookouts and no guards while a rush goes on. Against proxied gateways four of our eight units stood
        somewhere on the map as lookouts, and the other four went for the gateways alone, five times in a row."""
        return self.early and (self.weaker or self.fighting or self._proxy is not None)

    @property
    def lone_bunker(self) -> bool:
        """A Bunker stands beside us, and their barracks at home (bot/build_read.py)."""
        return self.bot.scouting.read.has(Signal.BUNKER)

    @property
    def unfinished(self) -> bool:
        """An enemy building still stands on our side of the map: no early attack of ours before it is gone.

        In a practice game 8 of 9 units left for their main at 5:00 while four gateways stood next to our natural. Three
        waves of zealots killed 7 probes behind their back."""
        return self._proxy is not None

    def contested(self, spot: Point2, radius: float = config.RUSH_NO_BUILDING) -> bool:
        """Enemy fighters stand where we want to build, or cannons cover it: the probe would die on its way, again and
        again."""
        return self.early and (self.covered(spot) or bool(self.army.enemy_fighters().closer_than(radius, spot)))

    # --------------------------------------------------- guns near our bases --
    def _find_guns(self) -> list[Point2]:
        """Their finished cannons, bunkers and spine crawlers near our main and natural. One that was still building
        when we last saw it counts as finished."""
        bot = self.bot
        if not config.RUSH_DEFENSE or bot.time > config.CLEAR_UNTIL:
            return []
        ours = [p for p in (bot.start_location, bot.natural) if p is not None]
        building = [s.position for s in bot.enemy_structures if s.type_id in ARMED and not s.is_ready and not s.is_snapshot]
        return [s.position for s in bot.scouting.structures.values()
                if s.type_id in ARMED and min(s.position.distance_to(p) for p in ours) < config.GUNS_NEAR
                and all(s.position.distance_to(b) > 1 for b in building)]

    def covered(self, spot: Point2, reach: float = config.GUN_REACH) -> bool:
        """Can a finished cannon, bunker or spine crawler of theirs shoot at this place?"""
        return any(g.distance_to(spot) < reach for g in self._guns)

    def stay_clear(self, army: Units, threats: Units) -> bool:
        """Cannons stand next to our natural and we can't kill them yet: gather where they don't reach. True if so.

        In a practice cannon rush the first five units walked to their usual place behind the natural's opening one by
        one, and each of them died to three cannons there.
        """
        bot = self.bot
        if (not threats or self.nest.storming or self.cannons.among_themselves(threats, army)) and self.cannons.units_go(army):
            return True
        spot = self.nest.place()
        if spot is not None and not threats:
            self.nest.hold(army, spot)
            return True
        if not self._guns or not self.early or threats or not bot.townhalls:
            return False
        ramp = bot.main_base_ramp.top_center
        home = bot.start_location
        spots = [ramp.towards(home, 3), home.towards(ramp, 6), home]
        if bot.natural is not None and bot.townhalls.ready.closer_than(3, bot.natural):
            spots.insert(0, bot.natural)
        spot = out_of_reach(spots, self._guns)
        jobs = [t for t, _ in self.building_jobs()]
        for u in army:
            near = [t for t in jobs if t.distance_to(u) < 20]
            if near:
                u.attack(min(near, key=u.distance_to))    # builders and cannons that are not finished yet
            elif u.distance_to(spot) > 4:
                u.move(spot)
        return True

    # ------------------------------------------------------------- fighting --
    def fight(self, army: Units, threats: Units) -> bool:
        """Take over the army for a melee rush we can't simply beat. True if it did.

        If the army and part of the probes beat them clearly, everyone gathers in the mineral line for a few seconds
        and goes for them together. If not, the army stands in the mineral line, the probes keep mining, and all of
        them fight there once the attackers come in.
        """
        bot = self.bot
        ground = threats.filter(lambda e: not e.is_flying and not self.nest.covers(e.position))
        if not self.early or not ground or not bot.townhalls or not self._melee(threats):
            if self.grouped and self.early and bot.time - self._fight_at < config.RUSH_LINGER:
                return True  # out of sight for a moment: everyone goes on with their last order
            self._stop()
            return False
        self._fight_at = bot.time
        base = self._base_to_hold(ground)
        foes, side, theirs = self._sides(base, ground, army)
        if not base.is_ready and bot.townhalls.ready:
            # An unfinished nexus has no probes and no mineral line to fight in. It is worth a fight we win, not more.
            if self._need(self.free_probes(), foes, side, theirs) is None:
                base = bot.townhalls.ready.closest_to(base)
                foes, side, theirs = self._sides(base, ground, army)
        self._base = base.tag
        ratio = strength_ratio(side, theirs)
        was = self.grouped
        self.grouped = (group_up(ratio, was) and group_up(ratio, was, self._everybody(army, foes))
                        and not self.nest.covers(self._stand_at(base)))
        if not self.grouped:
            self._stop()
            return False
        self.stand = self._stand_at(base)
        if not was:
            self._gather_since = bot.time
            log.info("[%s] rush: %d enemies, ratio %.2f, everyone fights at %s", bot.time_formatted, len(foes), ratio,
                     self.stand.rounded)
        self._probes(base, ground, foes, side, theirs, army)
        for u in army:
            self._unit(u, ground)
        return True

    def _melee(self, threats: Units) -> bool:
        """Those we don't see right now count too: the marines come right behind the SCVs."""
        near = self.army._enemies_around(self.bot.start_location, config.RUSH_NEAR, memory=config.RUSH_MEMORY)
        everyone = {u.tag: u for u in [*near, *threats]}.values()
        if config.DODGE_BANELINGS and sum(u.type_id is U.BANELING for u in everyone) >= config.RUSH_BANELINGS:
            return False      # they want a crowd of probes in the mineral line, and the probes run from them (bot/dodge.py)
        return mostly_melee(self._worth(list(everyone)))

    def _base_to_hold(self, ground: Units) -> Unit:
        """Where most of them are. Finished bases first, and no running back and forth between two of them."""
        def score(n: Unit) -> tuple[float, float]:
            there = min(4, ground.closer_than(14, n).amount)
            return there + 2 * n.is_ready + 1.5 * (n.tag == self._base), -ground.closest_distance_to(n)
        return max(self.bot.townhalls, key=score)

    def _sides(self, base: Unit, ground: Units, army: Units) -> tuple[list[Unit], Side, Side]:
        """The attackers around this base, our army near it, and theirs."""
        foes = [e for e in self.army._enemies_around(base.position, 32.0, memory=6.0) if not e.is_flying]
        foes += [e for e in ground if e.type_id in WORKERS and e.distance_to(base) < 32]
        foes = foes or list(ground)
        ours = list(army.closer_than(25, base))
        return foes, self.army._side(ours, foes), self.army._side(foes, ours or list(self.bot.workers[:1]))

    def _everybody(self, army: Units, foes: list[Unit]) -> float:
        """How much stronger than these attackers all of us are, also those too far away for `_sides`. One zergling in our main while the
        army stood 30 cells away at the natural counted as stronger than us, and all 14 units and 2 probes ran to it."""
        return strength_ratio(self.army._side(list(army), foes), self.army._side(foes, list(army)))

    def free_probes(self) -> Units:
        """Probes that can fight: those that already do, and those that mine."""
        bot, members = self.bot, self.army.worker_defenders
        return bot.workers.filter(lambda w: w.tag in members
                                  or w.tag not in bot.reserved_workers and not on_its_way_to_build(w))

    def _need(self, free: Units, foes: list[Unit], side: Side, theirs: Side) -> int | None:
        """How many of these probes it takes to win clearly. None: more than we would send."""
        if not free:
            return None
        one = free.first
        probe = Side(self.army._side([one], foes).dps, one.health_max + one.shield_max)
        need = probes_to_win(side, probe, theirs, free.amount, config.RUSH_STRIKE_RATIO)
        return need if need is not None and need <= config.RUSH_STRIKE_SHARE * free.amount else None

    def _stand_at(self, base: Unit) -> Point2:
        """In the mineral line, between the nexus and the patches."""
        minerals = self.bot.mineral_field.closer_than(10, base)
        return base.position.towards(minerals.center, config.RUSH_STAND) if minerals else base.position

    def _unit(self, u: Unit, foes: Units) -> None:
        reach = config.RUSH_STRIKE_REACH if self.striking else config.RUSH_LEASH
        close = foes.filter(lambda e: e.distance_to(self.stand) < reach or e.distance_to(u) < 2.5)
        if not close:
            if u.distance_to(self.stand) > 3:
                u.move(self.stand)
            return
        if u.type_id in (U.STALKER, U.SENTRY):
            in_range = close.filter(lambda e: u.target_in_range(e))
            if in_range and (loaded(u) or u.type_id == U.SENTRY):
                u.attack(min(in_range, key=lambda e: (e.health + e.shield, e.distance_to(u))))
                return
            chasing = close.filter(lambda e: e.type_id == U.ZEALOT and e.distance_to(u) < config.RUSH_BACK_OFF)
            if config.RUSH_KITE and chasing and not close.of_type(U.ZERGLING).closer_than(6, u):
                u.move(self._back_off(u, close))
                return
            if in_range:
                # Reloading. A melee unit on us: a step towards the probes, not away from everyone.
                if min(e.distance_to(u) for e in in_range) < 2 and u.shield < 0.5 * u.shield_max and u.distance_to(self.stand) > 2:
                    u.move(self.stand)
                return
        u.attack(close.closest_to(u))

    def _back_off(self, u: Unit, foes: Units) -> Point2:
        """A few steps away from zealots while reloading. They are slower than a stalker, so it comes back into range
        unhurt. Not into the minerals, where it would be caught, and not far from the group."""
        bot = self.bot
        minerals = bot.mineral_field.closer_than(10, self.stand)
        spots = [u.position.offset((3 * math.cos(a), 3 * math.sin(a))) for a in (math.pi * i / 6 for i in range(12))]
        spots = [p for p in spots if bot.in_map_bounds(p) and bot.in_pathing_grid(p)
                 and all(m.distance_to(p) > 2 for m in minerals) and bot.townhalls.closest_distance_to(p) > 3.2]
        if not spots:
            return self.stand
        return max(spots, key=lambda p: min(foes.closest_distance_to(p), 5.0) - 0.15 * p.distance_to(self.stand))

    def _probes(self, base: Unit, ground: Units, foes: list[Unit], side: Side, theirs: Side, army: Units) -> None:
        """Which probes fight, and whether everyone goes out to meet the attackers."""
        bot = self.bot
        members = self.army.worker_defenders
        here = ground.filter(lambda e: e.distance_to(self.stand) < config.RUSH_PROBE_REACH or e.distance_to(base) < 7)
        free = self.free_probes().closer_than(config.RUSH_PROBES_FROM, base)
        if not free:
            return
        need = self._need(free, foes, side, theirs)
        can_win = need is not None
        if can_win and not self.striking:
            # Together, not one by one: wait in the mineral line until most of them are there.
            group = free.tags_in(members)
            arrived = group.closer_than(7, self.stand).amount
            if here or arrived >= 0.7 * max(need, 1) or bot.time - self._gather_since > config.RUSH_GATHER_SECONDS:
                self.striking = True
                log.info("[%s] rush: %d units and %d probes strike %d enemies", bot.time_formatted, army.amount, need, len(foes))
        if can_win or self.striking:
            wanted = max(need if can_win else free.amount, len(members))
        else:
            self._gather_since = bot.time
            local = free.filter(lambda w: w.distance_to(base) < 16)
            probes = self.army._side(list(local), foes)
            best = strength_ratio(side.plus(probes.dps, probes.hp), theirs)
            wanted = local.amount if here.amount >= (1 if members else 3) and best >= config.RUSH_PROBE_MIN else 0
            if not wanted and not here:
                self._send_back()
        toward = ground.closest_to(base).position if self.striking else self.stand
        targets = ground.filter(lambda e: e.distance_to(self.stand) < config.RUSH_STRIKE_REACH) if self.striking else here
        fight = self.army.probe_fight
        fresh = [w for w in free.tags_not_in(members).sorted_by_distance_to(toward) if not fight.in_danger(w, foes)]
        joining = fresh[:max(0, wanted - len(members))]
        members |= {w.tag for w in joining}
        bot.reserved_workers |= {w.tag for w in joining}
        spare = len(fresh) - len(joining)          # as many hurt ones can step out: a fresh one takes the place in the next step
        fighting = []
        for w in free.tags_in(members):
            if w.shield < 1 and w.health <= config.RUSH_PROBE_HURT and self._run(w, base, ground):
                continue
            if config.PROBE_FIGHT and spare > 0 and targets and fight.in_danger(w, targets):
                spare -= 1
                members.discard(w.tag)
                fight.step_out(w, targets)
            elif targets:
                fighting.append(w)
            elif w.distance_to(self.stand) > 3:
                w.move(self.stand)
        fight.attack(fighting, targets, swarm=all_workers(targets))

    def _run(self, w: Unit, base: Unit, ground: Units) -> bool:
        """A nearly dead probe leaves for another base: it costs the attackers more time than it could deal damage."""
        safe = self.bot.townhalls.ready.filter(lambda n: n.tag != base.tag and ground.closest_distance_to(n) > 15)
        minerals = self.bot.mineral_field.closer_than(10, safe.closest_to(w)) if safe else None
        if not minerals:
            return False
        self.army.worker_defenders.discard(w.tag)
        self.bot.reserved_workers.discard(w.tag)
        w.move(safe.closest_to(w).position)
        w.gather(minerals.closest_to(w), queue=True)
        return True

    # ------------------------------------- probes against small trouble --
    def _biters_here(self) -> list[Unit]:
        """Enemy workers near our bases that hit our probes a moment ago."""
        bot = self.bot
        return [e for e in bot.enemy_units.of_type(WORKERS)
                if bot.time - self._biters.get(e.tag, -999.0) < config.BITER_MEMORY
                and bot.townhalls.closest_distance_to(e) < config.BITER_REACH and not self.nest.covers(e.position)]

    def _beside_us(self, s: Unit) -> bool:
        """Next to one of our bases, or to the place of our natural while there is no nexus."""
        bot = self.bot
        if bot.townhalls and bot.townhalls.closest_distance_to(s) < 25:
            return True
        return config.BUNKER_WATCH and bot.natural is not None and s.position.distance_to(bot.natural) < config.BUNKER_NEAR

    @per_step
    def building_jobs(self) -> list[tuple[Unit, int]]:
        """What probes go for when they build next to our bases, and how many probes each. Most urgent first.

        The builder, cannons and bunkers before they are finished, and pylons. Nothing a finished cannon covers, and no
        gateways or barracks: 4 probes need a minute for one. Units kill those later (`clear_out`).
        We used to send 4 probes per building, up to all but 4 of them. In a practice cannon rush the income fell to a
        third for five minutes, and the first unit came at 6:15.
        """
        bot = self.bot
        near = bot.enemy_structures.filter(self._beside_us)
        fighters = self.army.enemy_fighters().exclude_type(WORKERS)

        def safe(t: Unit) -> bool:
            return not self.covered(t.position) and fighters.closer_than(8, t).amount < 2

        jobs, without = [], set()
        if near:
            builders = bot.enemy_units.of_type(WORKERS).filter(lambda w: near.closest_distance_to(w) < 9)
            # A Bunker without its SCV is never finished. While one builds, it grows faster than four probes can hurt it.
            for b in near.of_type(U.BUNKER).not_ready if config.BUNKER_WATCH else ():
                there = builders.closer_than(config.BUNKER_BUILDER_REACH, b)
                if there:
                    jobs.append((there.closest_to(b), config.PROBES_ON_BUNKER_BUILDER))
                    without.add(b.tag)
            jobs += [(w, config.PROBES_ON_BUILDER) for w in builders.take(2) if all(w is not t for t, _ in jobs)]
        jobs += [(s, config.PROBES_ON_BUILDING) for s in near if s.type_id in ARMED and not s.is_ready and s.tag not in without]
        jobs += [(s, config.PROBES_ON_BUILDING) for s in near if s.type_id == U.PYLON]
        return [(t, n) for t, n in jobs if safe(t)]

    def small_jobs(self) -> bool:
        """A few probes against enemy workers that hit ours, and against what they build next to us. False: nothing to
        do, or nothing probes could stop."""
        bot, members = self.bot, self.army.worker_defenders
        if not config.RUSH_DEFENSE or not bot.townhalls:
            return False
        biters = [(e, config.PROBES_ON_BITER) for e in self._biters_here()]
        cannons = self.cannons.rushed
        most, keep = ((config.CANNON_PROBES, config.CANNON_KEEP_MINING) if cannons
                      else (config.PROBES_ON_BUILDINGS, config.PROBES_KEEP_MINING))
        room = max(min(most, bot.workers.amount - keep), min(config.PROBES_ON_BITER * len(biters), bot.workers.amount - 2))
        if cannons:                                 # the cannons first: those who bite are there to keep us away from them
            jobs = self.cannons.jobs(room)
            jobs += [(e, 1 if jobs else config.PROBES_ON_DECOY) for e, _ in biters]
        else:
            jobs = biters + self.building_jobs()
        if not jobs or room <= 0:
            return False
        pool = [w for w in self.free_probes() if w.health + w.shield >= 12]
        busy: set[int] = set()
        for target, n in jobs:
            free = [w for w in pool if w.tag not in busy]
            # Those already on it stay on it.
            free.sort(key=lambda w: (not (w.tag in members and w.order_target == target.tag), w.distance_to(target)))
            for w in free[:min(n, room - len(busy))]:
                busy.add(w.tag)
                members.add(w.tag)
                bot.reserved_workers.add(w.tag)
                if w.order_target != target.tag:
                    w.attack(target)
        for tag in members - busy:
            w = bot.workers.find_by_tag(tag)
            if w is not None:
                self.army._release(w)
            else:
                members.discard(tag)
        return True

    # ------------------------------------------------------- cleaning up --
    def foothold(self) -> Point2 | None:
        """The enemy building on our side of the map to kill next: a hatchery on our natural, a proxied pylon, gateway
        or barracks, a bunker."""
        bot = self.bot
        scouting = bot.scouting
        ours = [p for p in (bot.start_location, bot.natural) if p is not None]
        theirs = [p for p in (scouting.enemy_main_guess, scouting.enemy_natural()) if p is not None]
        found = []
        for s in scouting.structures.values():
            if s.type_id in IGNORED:
                continue
            near = min(s.position.distance_to(p) for p in ours)
            if on_our_side(near, min(s.position.distance_to(p) for p in theirs), s.type_id in HALLS):
                rank = next((i for i, kinds in enumerate(CLEAR_FIRST) if s.type_id in kinds), len(CLEAR_FIRST))
                found.append((rank, near, s.position))
        # Stay on the one we are at until it is gone, unless something that shoots stands there too.
        return min(found, key=lambda f: (f[0], f[1]))[2] if found else None

    def clear_out(self, army: Units, threats: Units) -> Units:
        """Clearly stronger than what they sent: the whole army kills what they built on our side. Returns those units.

        A rush is only over once its gateways, barracks or hatchery next to us are gone. Until then it keeps
        sending units, and a hatchery on our natural keeps us on one base.

        Units made after that stay at home. They and a few probes handle a zealot or two that slip by. The whole group
        used to turn around for each of them: 9 to 12 units walked to four gateways and back 14 times in two minutes.
        Those it meets on its way are its own business.
        """
        bot, a = self.bot, self.army
        nobody = Units([], bot)
        # Cannons are bot/cannon_watch.py's. And a pylon in front of an army that is on its way with more than we have is no rush: 13 units
        # went out for it, met all of them on open ground and came home 800 poorer than they left, 10 s before the attack.
        spot = None if self.cannons.rushed or bot.macro.holding() else self._proxy
        lone = self.lone_bunker
        raid = threats.filter(lambda e: e.distance_to(spot) > config.CLEAR_LEASH) if spot is not None else nobody
        if self.clearing is not None:
            stay = army.tags_not_in(self._gone)
            army = army.tags_in(self._gone)
            raid = raid.filter(lambda e: not army.closer_than(config.CLEAR_MEET, e))
            go = spot is not None and bool(army) and (not raid or self._home_copes(raid, stay))
        else:
            army = army.ready          # one that is still warping in would follow all alone
            go = (spot is not None and not raid and not self.grouped
                  and sum(bot.calculate_supply_cost(u.type_id) for u in army) >= (config.BUNKER_SUPPLY if lone else config.CLEAR_SUPPLY))
        if not go:
            self.clearing = None
            return nobody
        armed = [s for s in bot.enemy_structures if s.type_id in ARMED and s.is_ready and s.distance_to(spot) < 14]
        known = self._on_their_way(self.known_enemies()) if lone else self.known_enemies()
        foes = [e for e in known if e.tag not in raid.tags] + armed
        makers = sum(s.type_id in CLEAR_FIRST[2] and s.position.distance_to(spot) < 16
                     for s in bot.scouting.structures.values())
        if foes:
            crew = 4.0
            if lone:
                crew = bunker_crew(bot.time, sum(s.type_id == U.BARRACKS for s in bot.scouting.structures.values()))
            theirs = a._side(foes, list(army)).plus(crew * MARINE_DPS * sum(s.type_id == U.BUNKER for s in armed))
            ratio = ratio_at_proxy(a._side(list(army), foes), theirs, makers)
            if ratio < (config.CLEAR_STOP if self.clearing else config.BUNKER_START if lone else config.CLEAR_START):
                if self.clearing:
                    log.info("[%s] rush: too many of them at %s (%.2f), back home", bot.time_formatted, spot.rounded, ratio)
                self.clearing = None
                return nobody
        if self.clearing is None:
            log.info("[%s] rush: %d units kill their building at %s", bot.time_formatted, army.amount, spot.rounded)
            self._gone = army.tags
        self.clearing = spot
        self.raid = raid
        fighters = a.enemy_fighters()
        building = next((s for s in bot.enemy_structures if s.distance_to(spot) < 1), None)
        busy = army.filter(lambda u: building is None or u.distance_to(spot) > 12
                           or bool(fighters.closer_than(self._room(u, building), u)))
        if busy:
            a._micro(busy, spot, a.rally_point(), away=True, name="clear out")
        for u in army.tags_not_in(busy.tags):
            u.attack(building)
        return army

    @staticmethod
    def _room(u: Unit, building: Unit) -> float:
        """A unit goes for the building while no enemy fighter is closer than this.

        Gateways stop at once when their pylon is gone, so stalkers shoot at it while zealots are still coming. They
        used to step back from each zealot instead, and four gateways replaced those as fast as they died.
        """
        return config.CLEAR_PYLON_ROOM if building.type_id == U.PYLON and u.ground_range > 3 else config.CLEAR_ROOM

    def _home_copes(self, raid: Units, stay: Units) -> bool:
        """Can the units at home and a few probes beat this raid while the group is away?"""
        base = self.bot.townhalls.closest_to(raid.first) if self.bot.townhalls else None
        if base is None:
            return False
        foes = list(raid)
        ours = list(stay.closer_than(25, base))
        side, theirs = self.army._side(ours, foes), self.army._side(foes, ours or list(self.bot.workers[:1]))
        if not mostly_melee(self._worth(foes)):
            return strength_ratio(side, theirs) >= config.RUSH_WEAKER_RATIO
        need = self._need(self.free_probes().closer_than(20, base), foes, side, theirs)
        return need is not None and need <= config.CLEAR_HOME_PROBES

    def _send_back(self) -> None:
        self.striking = False
        self.army._release_defenders()

    def step_aside(self) -> None:
        """The gate holds (bot/gate.py): the probes go back to mining."""
        self._stop()

    def _stop(self) -> None:
        if self.grouped:
            self.grouped = False
            self._send_back()
        self.stand = self._base = None
