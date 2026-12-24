"""Army: gateway production, defending, attrition fights and unit micro.

Plan: sit in front of our newest base, next to cannons and batteries, and
take fights there. Away from home the army only fights when it is clearly
stronger and walks back the moment a fight turns. From the mid game a strike
group (bot/strike.py) attacks their outer bases while the rest stays home; the
whole army only goes when (nearly) maxed or far ahead.

Micro:
- Stalkers shoot the weakest target in range, step back while their weapon
  reloads, and blink out when shields are gone and health is low.
- Zealots run at the closest ground unit.
- Sentries stay behind the stalkers, on the way to a fight and in it, and cast
  Guardian Shield over them against ranged armies. One sentry always keeps the
  energy for that; the others cast hallucinated phoenix scouts (bot/recon.py).
- With BULWARK_GATHER=1 the whole army makes one choice when our bases are attacked
  (bot/combat.py): fight, or stand together at one of our bases. New units gather there too.
- Early on, probes are pulled against worker rushes, small ling/zealot
  pokes and proxy cannons/pylons near our bases.
"""

from __future__ import annotations

import logging
import math
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from enum import Enum
from typing import TYPE_CHECKING, Any

import numpy as np
from sc2.data import Race
from sc2.ids.ability_id import AbilityId
from sc2.ids.buff_id import BuffId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId as Up
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units
from scipy.optimize import linear_sum_assignment

from bot import config, pvp
from bot.airsupport import AIR_TYPES
from bot.airwatch import AirWatch
from bot.answer import Answer, touching_share, xy
from bot.build_read import LIFTED, TOWNHALLS, WORKERS
from bot.chase import Chase
from bot.cliffs import Cliffs, Plan
from bot.combat import Beating, Side, Stance, battery_hp, choose_point, decide, probes_needed, sentry_cap, strength_ratio
from bot.drops import TRANSPORTS, Drops
from bot.engage import DIVE_TARGETS, Engage
from bot.flak import RAIDERS, SHOOTERS, Flak
from bot.judge import Judge, hit_points
from bot.lance import best_line, colossus, reached
from bot.linewatch import LineWatch
from bot.lockon import walks_away
from bot.lookouts import WatchLine
from bot.march import WALKERS, March, minds
from bot.parts import part
from bot.per_step import per_step
from bot.posts import VISION_ROLES, Posts, RoverDuty
from bot.power import can_start
from bot.probe_fight import ProbeFight
from bot.recall import Recall
from bot.regroup import Packs, Regroup, main_group
from bot.runby import Runby
from bot.rush import RushDefense
from bot.shipwatch import ShipWatch
from bot.shots import loaded
from bot.skirmish import Skirmish
from bot.spies import Spies
from bot.split import gathered
from bot.strike import Strike, lead_needed, should_press
from bot.tempests import TempestHunt
from bot.warpin import WarpIn
from bot.way_home import WayHome
from bot.worm import Worms

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

ARMY_TYPES = {U.ZEALOT, U.STALKER, U.SENTRY, U.ADEPT, U.IMMORTAL, U.COLOSSUS, U.DISRUPTOR, U.HIGHTEMPLAR, U.ARCHON} | AIR_TYPES
WARP_ABILITY = {
    U.ZEALOT: AbilityId.WARPGATETRAIN_ZEALOT,
    U.STALKER: AbilityId.WARPGATETRAIN_STALKER,
    U.SENTRY: AbilityId.WARPGATETRAIN_SENTRY,
    U.ADEPT: AbilityId.TRAINWARP_ADEPT,
    U.HIGHTEMPLAR: AbilityId.WARPGATETRAIN_HIGHTEMPLAR,
}
WARP_ABILITIES = set(WARP_ABILITY.values())
WARP_COOLDOWN = {U.ZEALOT: 20.0, U.STALKER: 23.0, U.SENTRY: 23.0, U.ADEPT: 20.0, U.HIGHTEMPLAR: 32.0}   # seconds, without chrono
MIX_KEYS = {"zealot": U.ZEALOT, "stalker": U.STALKER, "sentry": U.SENTRY}
HARMLESS = {
    U.LARVA, U.EGG, U.OVERLORD, U.OVERLORDCOCOON, U.OVERSEER, U.OBSERVER, U.OBSERVERSIEGEMODE,
    U.CHANGELING, U.CHANGELINGMARINE, U.CHANGELINGMARINESHIELD, U.CHANGELINGZEALOT,
    U.CHANGELINGZERGLING, U.CHANGELINGZERGLINGWINGS, U.MULE, U.ADEPTPHASESHIFT,
}
DANGEROUS_NO_WEAPON = {
    U.BANELING, U.WIDOWMINE, U.WIDOWMINEBURROWED, U.DISRUPTOR, U.INFESTOR, U.HIGHTEMPLAR,
    U.RAVEN, U.VIPER, U.SWARMHOSTMP, U.CARRIER, U.BATTLECRUISER, U.LURKERMPBURROWED, U.LURKERMP, U.VOIDRAY, U.SENTRY,
    U.LOCUSTMPFLYING,
}
# Rough corrections to plain weapon dps for judging fights: splash, stim, and melee units that queue up.
DPS_FACTOR = {
    U.SIEGETANKSIEGED: 2.5, U.COLOSSUS: 2.0, U.LURKERMPBURROWED: 2.0, U.HELLIONTANK: 1.5, U.ARCHON: 1.5,
    U.ULTRALISK: 1.5, U.MARINE: 1.25, U.MARAUDER: 1.25, U.ZEALOT: 0.75, U.ZERGLING: 0.75,
}
# Units whose damage is a spell or that have no weapon in the game data: a flat dps guess.
FLAT_DPS = {
    U.BANELING: 40.0, U.DISRUPTOR: 60.0, U.WIDOWMINE: 25.0, U.WIDOWMINEBURROWED: 25.0, U.HIGHTEMPLAR: 40.0,
    U.VOIDRAY: 16.0, U.SENTRY: 6.0, U.CARRIER: 60.0, U.LURKERMP: 20.0, U.INFESTOR: 15.0, U.SWARMHOSTMP: 20.0,
}
OUTRANGES_US = {U.SIEGETANK, U.SIEGETANKSIEGED, U.LURKERMPBURROWED, U.COLOSSUS, U.DISRUPTOR, U.TEMPEST, U.BROODLORD}
ARMED_STRUCTURES = {U.PHOTONCANNON, U.BUNKER, U.SPINECRAWLER, U.PLANETARYFORTRESS}
STORMERS = {U.STALKER, U.IMMORTAL, U.ZEALOT, U.ARCHON}      # go for these buildings, the others keep their own rules
MAKERS = {U.CARRIER, U.BROODLORD}
MADE = {U.INTERCEPTOR, U.BROODLING}
# Walk up and shoot at our buildings from up to 12 away (tanks and lurkers: Judge.worth has its own rule for them).
SHELLS = {U.COLOSSUS, U.TEMPEST, U.BROODLORD, U.RAVAGER}
OUTRANGE = {U.SIEGETANK, U.SIEGETANKSIEGED, U.CYCLONE}      # hit a unit that waits from further away than stalkers shoot
OUTRANGE_LATE = {U.LIBERATORAG, U.LURKERMPBURROWED, U.BROODLORD, U.TEMPEST, U.DISRUPTOR}
HALVES = {"half 1": 0, "half 2": 1}         # names of the groups of stay()
# Pickets watch a future base from this far off its centre: a unit standing where the nexus goes blocks it
# (Ley Lines: every try at the 4th base failed with "location invalid" while a stalker stood 3 cells off).
PICKET_OFFSET = 7
# Parts of the army's step that keep units of their own, and the roles of these (Army.detached). See Army._part.
ROLES_OF = {
    "strike": {"strike"}, "home_guard": {"homeguard"}, "runby": {"runby"}, "spies": {"spy"}, "worms": {"worm"}, "hunters": {"hunt"},
    "rovers": {"rover"}, "pickets": {"picket"}, "vision": {"tower", "poke"}, "walk_home": {"homeward"}, "early_posts": {"guard"},
    "gate": {"gate"}, "airwatch": {"airwatch"}, "shipwatch": {"shipwatch"}, "drops": {"dropguard"}, "tempests": {"tempests"},
    "linewatch": {"linewatch"},
    "four_gate": {"fourgate"},
}


class Mode(Enum):
    DEFEND = "defend"
    ATTACK = "attack"


class Army:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.mode = Mode.DEFEND
        self.in_combat = False
        self._last_combat = -99.0
        self._attack_start_supply = 0.0
        self._blink_ready: dict[int, float] = {}
        self._stalker_aim: dict[int, tuple[int, float]] = {}  # stalker or immortal tag -> (target tag, until when)
        self._shield_cast_at = -99.0
        self.engage = Engage(self)
        self._shots: dict[int, list[tuple[float, float]]] = {}   # enemy tag -> (lands at, damage) of our shots
        self._shots_at = -99.0
        self.worker_defenders: set[int] = set()
        self._attack_cooldown_until = 0.0
        self.waiting_production = 0
        self._gate_ready_at: dict[int, float] = {}   # warpgate -> when its cooldown is over
        self.beating = Beating()
        self.beaten = False                  # our army is losing, or about to: units before everything else
        self._weaker_at = -999.0
        self._next_comparison = 0.0
        self._ordered_now: dict[U, int] = {}      # units ordered in this step
        self._closeout = False
        self.second_front = False            # the attack of those at home is a second group beside a strike that is out
        self.attack_spot = Point2((0, 0))    # where the whole-army attack is going
        self._raid_at = -99.0             # last time enemy units were at our bases
        self.guarded: tuple[Point2, float] | None = None    # the raid the home guard deals with: where, and its value
        self._collapsed = False           # closing out because they have next to no army left
        self._hunt_target: dict[int, Point2] = {}
        self.outmatched_at = -999.0  # last time an attack on our bases was bigger than our army
        self.peak_army_supply = 0.0
        # Units on vision duty, kept out of the main army: tag -> role ("tower" or "poke")
        self.detached: dict[int, str] = {}
        self._rests: dict[str, float] = {}    # part of the step that kept failing -> left out until then
        # unit tag -> cell of its watchtower. Not the tower's tag: that changes whenever the tower goes out of sight.
        self._tower_of: dict[int, Point2] = {}
        self._next_poke = 5 * 60 + 30
        self._poke_started = 0.0
        self._last_siege_log = -99.0
        self._picket_spot: dict[int, Point2] = {}
        self.watch = WatchLine(self)
        self._picket_cooldown: dict[Point2, float] = {}
        self._tower_cooldown: dict[Point2, float] = {}    # cell of a watchtower -> stay away until then
        self._homeward: dict[int, float] = {}     # lookouts on their way back: tag -> with the army then at the latest
        self._formation_at: dict[int, float] = {}
        # Army preservation: one stance for the whole army while our bases are attacked.
        self.stance = Stance.HOLD
        self.strongpoint: Point2 | None = None    # where the army gathers during an attack
        self._stood: tuple[Point2, float] | None = None    # where everybody waited while nobody was near our bases, and when that was
        self._contact: dict[str, tuple[float, float]] = {}      # for _brace(), by group: since when and until when one of them was near
        self._loose: dict[str, float] = {}                 # until when the group doesn't stand still
        self._health: dict[str, dict[int, float]] = {}     # health and shields a look ago
        self._leash: Point2 | None = None         # don't chase further than STRONGPOINT_REACH from here
        self._stance_at = -99.0
        self._point_at = -99.0
        self._attack_started = self._attack_seen_at = -99.0
        self._at_point = False
        self._strength = (1.0, -99.0)              # smoothed strength ratio, and when
        self._seen: dict[int, tuple[Unit, float]] = {}    # enemy tag -> last look at it
        self._dps_cache: dict[tuple, float] = {}
        self._shot_cache: dict[tuple, float] = {}
        self.fallbacks = 0
        self.judge = Judge(self)
        self.skirmish = Skirmish(self)    # small fights before the judge is on
        self.chase = Chase(self.bot)
        self.answer = Answer(self)        # who goes where when our bases are attacked
        self.flak = Flak(self)            # flyers at our bases: who can hit them, and what is missing
        self.drops = Drops(self)          # loaded transports on their way into our bases
        self.airwatch = AirWatch(self)    # mutalisks: some Stalkers wait for them between the inner mineral lines
        self.shipwatch = ShipWatch(self)  # the same for Battlecruisers, and Stalkers before everything else
        self.linewatch = LineWatch(self)  # Banshees: an Observer and two Stalkers at every mineral line
        self.tempests = TempestHunt(self)  # Stalkers that go after Tempests until those are dead
        self.way_home = WayHome(self)
        self.strike = Strike(self)
        self._alarm_until = -99.0         # lookouts stay with the army until then
        self._muster_until = -99.0        # an attack waits for everyone until then, at the latest
        self.probe_fight = ProbeFight(bot)
        self.rush = RushDefense(self)     # early attacks that are a match for us
        self.posts = Posts(self)          # two halves at our two outermost bases
        self.regroup = Regroup(self)      # after a lost fight: gather first, then go back together
        self.packs = Packs(self)         # new units follow an attack in groups
        self.warpin = WarpIn(self)
        self.recall = Recall(self)       # a nexus brings a group home at once
        self.cliffs = Cliffs(self)       # their army is below a cliff: wait, or all go round the same way
        self.worms = Worms(self)         # nydus worms at our bases: shot before they open
        self.spies = Spies(self)         # overlords that watch our bases: shot while nothing else is going on
        self.runby = Runby(self)         # full, rich and no attack possible: Zealots raid their bases
        self.march = March(bot)          # an attack on its way walks past buildings
        self._leaving_until = -99.0      # an attack was just called off: everyone is on the way home...
        self._called_home = False        # ...because our bases are attacked
        self._home_fight_at = -99.0       # last time a real group of enemies was at our bases
        self._upon_us_at = -99.0          # last time their army was this close to most of ours
        self._going_to: Point2 | None = None    # home under attack: where the whole army goes
        self.rovers = RoverDuty(self)     # stalkers walking the middle of the map for vision

    def on_unit_destroyed(self, tag: int) -> None:
        self.worker_defenders.discard(tag)
        self.judge.on_unit_destroyed(tag)
        self._seen.pop(tag, None)
        # Whatever killed a lookout is still there: the next one used to walk into it two frames later.
        if tag in self._picket_spot:
            self._picket_cooldown[_key(self._picket_spot[tag])] = self.bot.time + config.LOOKOUT_COOL_OFF
        if tag in self._tower_of:
            self._tower_cooldown[self._tower_of[tag]] = self.bot.time + config.LOOKOUT_COOL_OFF
        self.rush.on_unit_destroyed(tag)
        self.drops.on_unit_destroyed(tag)
        self.strike.on_unit_destroyed(tag)
        self.rovers.on_unit_destroyed(tag)

    @property
    def giving_ground(self) -> bool:
        """Our bases are attacked and we are not strong enough to go out: no moment to pay for another nexus."""
        return self.regroup.active or self.strongpoint is not None and self.stance is not Stance.FIGHT

    # -------------------------------------------------- judging a fight --
    def _dps(self, attacker: Unit, target: Unit) -> float:
        flat = FLAT_DPS.get(attacker.type_id)
        if flat is not None:
            return flat
        key = (attacker.type_id, target.type_id, attacker.attack_upgrade_level, target.armor_upgrade_level)
        if key not in self._dps_cache:
            damage, speed, _ = attacker.calculate_damage_vs_target(target)
            if not speed and not (attacker.can_be_attacked and attacker.is_ready):
                # python-sc2 says 0 for whoever isn't finished: a stalker that is still warping in, and also a unit we can't detect.
                # Remembering that made a Dark Templar count as nothing for the rest of the game, and all our stalkers harmless to
                # zerglings until the next upgrade, when the first one to meet them had just been warped in.
                plain = attacker.air_dps if target.is_flying else attacker.ground_dps
                return plain * DPS_FACTOR.get(attacker.type_id, 1.0)
            if not speed and attacker.type_id == U.BUNKER:
                return 0.0  # empty right now
            self._dps_cache[key] = damage / speed * DPS_FACTOR.get(attacker.type_id, 1.0) if speed else 0.0
        return self._dps_cache[key]

    def _side(self, units: list[Unit], targets: list[Unit]) -> Side:
        """Total hp of `units`, and their dps averaged over what the other side is made of.

        A Bunker out of our sight used to have none. In a match against BenBotBC our first stalkers went for it, saw it, turned round
        and went again, three times a second, until its marines had shot four of them."""
        if not units or not targets:
            return Side()
        weight: dict[U, float] = {}
        sample: dict[U, Unit] = {}
        for t in targets:
            weight[t.type_id] = weight.get(t.type_id, 0.0) + hit_points(t)
            sample[t.type_id] = t
        total = sum(weight.values()) or 1.0
        dps = sum(self._dps(u, sample[k]) * w / total for u in units for k, w in weight.items())
        return Side(dps, sum(hit_points(u) for u in units))

    def _look_for_a_beating(self, ours: float) -> None:
        """Sets `beaten`: we just lost a good part of the army, or the enemies we know of would beat all of it."""
        bot, score = self.bot, self.bot.state.score
        self.beating.update(bot.time, ours, score.lost_minerals_army + score.lost_vespene_army - self.runby.lost,
                            score.killed_minerals_army + score.killed_vespene_army)
        if bot.time >= self._next_comparison:
            self._next_comparison = bot.time + 1.0
            known = [u for u, at in self._seen.values() if bot.time - at <= config.WEAKER_MEMORY]
            mine = list(self.units())
            even = config.WEAKER_RATIO_ZERG if bot.enemy_race is Race.Zerg else config.WEAKER_RATIO
            if (config.WEAKER_FROM < bot.time < config.WEAKER_UNTIL and self.value(known) >= config.WEAKER_MIN_WORTH
                    and strength_ratio(self._side(mine, known), self._side(known, mine)) < even):
                self._weaker_at = bot.time
        self.beaten = (self.beating.on(bot.time, ours, bot.scouting.enemy_army_value())
                       or bot.time - self._weaker_at < config.WEAKER_SECONDS)

    def at_war(self) -> bool:
        """A good part of our army died just now, whoever is winning."""
        return self.beating.share >= config.WAR_SHARE

    def _remember_enemies(self, fighters: Units) -> None:
        now = self.bot.time
        for u in fighters:
            # Interceptors are their Carrier's weapon. Counted as units of their own, 14 Carriers became "122 enemies" once
            # these were in the air, and the judge called off a fight we were winning.
            if u.type_id not in WORKERS and (u.type_id != U.INTERCEPTOR or not config.CARRIER_IS_ONE):
                self._seen[u.tag] = (u, now)
        for tag in [t for t, (_, at) in self._seen.items() if now - at > max(40.0, config.JUDGE_REMEMBER)
                    and t not in self.bot.buried.spots]:
            del self._seen[tag]

    def _enemies_around(self, where: Point2, radius: float = 20.0, memory: float | None = None) -> list[Unit]:
        """Enemy fighters near a point, including those that stepped out of sight a moment ago."""
        now, keep = self.bot.time, config.ENEMY_FIGHT_MEMORY if memory is None else memory
        return [u for u, at in self._seen.values() if now - at <= keep and u.distance_to(where) < radius]

    def _body(self, army: Units) -> list[Unit]:
        """The part of the army that is together: the biggest group within 12 of one of them. The rest is still walking.

        It used to take the first group of more than half. Seen from a unit at the edge that is 16 of 27 that stood together,
        and an attack waited for the other 11, then went without them.
        """
        units = list(army)
        if not units:
            return []
        at = np.array([u.position_tuple for u in units])
        near = np.hypot(at[:, None, 0] - at[None, :, 0], at[:, None, 1] - at[None, :, 1]) < 12
        return [units[i] for i in np.nonzero(near[near.sum(axis=1).argmax()])[0]]

    def _static_side(self, where: Point2, targets: list[Unit]) -> Side:
        """What our batteries and cannons add to a fight at `where`."""
        near = self.bot.structures.of_type({U.SHIELDBATTERY, U.PHOTONCANNON}).ready.closer_than(9, where)
        side = self._side(list(near.of_type(U.PHOTONCANNON)), targets)
        return side.plus(hp=battery_hp([b.energy for b in near.of_type(U.SHIELDBATTERY)]))

    def _strongpoints(self) -> list[Point2]:
        """One place to stand per base: at its batteries and cannons, or in front of the nexus without any."""
        bot = self.bot
        out = []
        bases = bot.townhalls.ready
        for nexus in bases:
            # The main sits behind the natural: hiding there gives up half our income and the best batteries.
            if nexus.distance_to(bot.start_location) < 5 and bot.natural is not None and bases.closer_than(5, bot.natural):
                continue
            static = bot.structures.of_type({U.SHIELDBATTERY, U.PHOTONCANNON}).ready.closer_than(13, nexus)
            static = static.of_type(U.SHIELDBATTERY) or static
            out.append(static.center if static else nexus.position.towards(bot.scouting.enemy_main_guess, 4))
        return out

    def _defend(self, army: Units, threats: Units, rally: Point2) -> tuple[Point2, Point2]:
        """Our bases are attacked: pick one stance for the whole army. Returns (target, gathering point).

        Looks at the biggest enemy group first. If we can't beat it but can beat another one (a drop, a
        run-by), go and do that; otherwise gather at the most forward strongpoint that can hold.
        """
        bot = self.bot
        left = list(threats)
        groups: list[list[Unit]] = []
        while left:
            anchor = max(left, key=lambda e: bot.calculate_unit_value(e.type_id).minerals)
            group = [e for e in left if e.distance_to(anchor) < 13]
            groups.append(group)
            left = [e for e in left if e.distance_to(anchor) >= 13]
        groups.sort(key=self.value, reverse=True)
        body = self._body(army)
        if bot.time - self._attack_seen_at > 15:
            self._attack_started = bot.time
        self._attack_seen_at = bot.time
        points = self._strongpoints() or [rally]
        first = None
        for group in groups[:4]:
            plan = self._judge(army, body, group, points, biggest=group is groups[0])
            first = first or plan
            if plan[0] is Stance.FIGHT:
                first = plan
                break
        stance, point, group, in_reach, open_ratio, home_ratio = first
        if stance is not self.stance and bot.time - self._stance_at < config.STANCE_MIN_SECONDS:
            stance = self.stance
        if stance is not self.stance:
            if self.stance is Stance.FIGHT:
                self.fallbacks += 1
            log.info("[%s] stance %s: %d of %d together, strength %.2f in the open, %.2f at (%.0f, %.0f)",
                     bot.time_formatted, stance.value, len(body), army.amount, open_ratio, home_ratio, point.x, point.y)
            self.stance, self._stance_at = stance, bot.time
        if self.strongpoint is None or point.distance_to(self.strongpoint) > 4:
            self._point_at = bot.time
        self.strongpoint = point
        if open_ratio < config.PROBES_LEAVE_RATIO:
            # Losing or close, right at a base: its probes work elsewhere until the enemy is gone.
            bot.economy.unsafe_bases |= {n.tag for n in bot.townhalls.ready if min(e.distance_to(n) for e in group) < 11}
        if stance is not Stance.FIGHT:
            if open_ratio < config.OPEN_STAY_RATIO:
                self.outmatched_at = bot.time    # macro: army before probes and tech
            # Probes leave a base we are not holding, and stay away until the enemy is gone (see step()).
            bot.economy.unsafe_bases |= {
                n.tag for n in bot.townhalls.ready
                if n.distance_to(point) > 14 and min(e.distance_to(n) for e in group) < 14
            }
            return point, point
        outranged = any(e.type_id in OUTRANGES_US for e in group)
        self._leash = point if in_reach and open_ratio < config.OPEN_FIGHT_RATIO and not outranged else None
        return min(group, key=lambda e: e.distance_to(point)).position, point

    def _smooth(self, ratio: float) -> float:
        now = self.bot.time
        old, at = self._strength
        gap = now - at
        if gap < 3:
            ratio = old + (min(ratio, 5.0) - old) * min(1.0, gap / config.STRENGTH_SMOOTHING)
        self._strength = (min(ratio, 5.0), now)
        return ratio

    def _judge(self, army: Units, body: list[Unit], group: list[Unit], points: list[Point2], biggest: bool) -> tuple:
        n = len(group)
        center = Point2((sum(e.position.x for e in group) / n, sum(e.position.y for e in group) / n))
        known = {e.tag: e for e in self._enemies_around(center)}
        known.update({e.tag: e for e in group})
        enemies = list(known.values())
        joined = {u.tag: u for u in body}
        # Units a few steps behind count too: they arrive while the fight is still going.
        joined.update({u.tag: u for u in army if u.distance_to(center) < 25})
        ours = self._side(list(joined.values()), enemies)
        theirs = self._side(enemies, list(joined.values()))
        open_ratio = strength_ratio(ours, theirs)
        if biggest:
            now = open_ratio
            open_ratio = self._smooth(now)
            if self.stance is not Stance.FIGHT:
                open_ratio = min(now, open_ratio)    # an army walking into sight looks small at first: don't go out on old news
        middle = Point2((sum(u.position.x for u in body) / len(body), sum(u.position.y for u in body) / len(body))
                        ) if body else self.bot.start_location

        whole = self._side(list(army), enemies)

        def at(p: Point2) -> float:
            # With the army in two halves, counting only the half that is together made every base look lost.
            # Where nearly everyone arrives before the enemy, the whole army fights. All or nothing on purpose:
            # a different count per base made the gathering point jump between bases.
            s = self._static_side(p, enemies)
            arrive = sum(u.distance_to(p) < center.distance_to(p) + 5 for u in army)
            side = whole if arrive >= 0.8 * army.amount else ours
            return strength_ratio(side.plus(s.dps, s.hp), theirs)

        # Never run through the enemy to reach a strongpoint.
        reachable = [p for p in points if middle.distance_to(p) < center.distance_to(p) + 8] or points
        ratios = [at(p) for p in reachable]
        # Batteries get built and die, so the point moves a little: the same base is the same strongpoint.
        near_current = [i for i, p in enumerate(reachable)
                        if self.strongpoint is not None and p.distance_to(self.strongpoint) < 4]
        current = near_current[0] if near_current else None
        if current is not None and self.bot.time - self._point_at < config.POINT_MIN_SECONDS:
            i = current
        else:
            i = choose_point(ratios, [p.distance_to(center) for p in reachable], current)
        point = reachable[i]
        reach = config.STRONGPOINT_REACH + (4 if any(e.type_id in OUTRANGES_US for e in group) else 0)
        in_reach = min(e.distance_to(point) for e in group) < reach
        contact = bool(body) and min(e.distance_to(u) for e in group for u in body) < 7
        if contact and middle.distance_to(point) > config.FALLBACK_MAX_DISTANCE:
            stance = Stance.FIGHT    # too far from help to get away
        else:
            self._at_point = middle.distance_to(point) < (10 if self._at_point else 6)
            stance = decide(self.stance, open_ratio, in_reach, self._at_point, contact)
            first_look = self.bot.time - self._attack_started < config.FIRST_LOOK_SECONDS
            if stance is Stance.FIGHT and first_look and not in_reach and not contact:
                stance = Stance.HOLD if self._at_point else Stance.FALL_BACK
        return stance, point, group, in_reach, open_ratio, ratios[i]

    # ------------------------------------------------------------- queries --
    @per_step
    def units(self) -> Units:
        return self.bot.units(ARMY_TYPES).filter(lambda u: not u.is_hallucination)

    @per_step
    def army_supply(self) -> float:
        supply = sum(self.bot.calculate_supply_cost(u.type_id) for u in self.units())
        self.peak_army_supply = max(self.peak_army_supply, supply)
        return supply

    @per_step
    def ground_supply(self) -> float:
        return sum(self.bot.calculate_supply_cost(u.type_id) for u in self.units() if u.type_id not in AIR_TYPES)

    def value(self, units: Units | list[Unit]) -> float:
        total = 0.0
        for u in units:
            cost = self.bot.calculate_unit_value(u.type_id)
            max_hp = u.health_max + u.shield_max
            frac = (u.health + u.shield) / max_hp if max_hp else 1.0
            total += (cost.minerals + cost.vespene) * (0.3 + 0.7 * frac)
        return total

    def enemy_fighters(self) -> Units:
        """Every armed enemy the game shows us, also those over ground we can't see.

        The game reveals units that shoot at us from the dark or from high ground. python-sc2 calls them snapshots, like
        buildings we only remember, and we used to skip them: two tanks shot 6 of 12 stalkers that stood still.
        """
        drops = {e.tag for e in self.drops.coming()}
        return self.bot.enemy_units.filter(
            lambda u: u.tag in drops
            or u.type_id not in HARMLESS
            and not u.is_hallucination
            and (u.can_attack or u.type_id in DANGEROUS_NO_WEAPON)
        )

    @per_step
    def forts(self) -> Units:
        """Their buildings that shoot, as far as we see them now."""
        return self.bot.enemy_structures.filter(lambda s: s.type_id in ARMED_STRUCTURES and s.is_ready and s.health > 0)

    def hidden_enemies(self) -> list[Unit]:
        """Armed enemies nobody can shoot because no detector is near: Dark Templar, cloaked Banshees and Ghosts.

        The game shows where they are, with 0 health. Burrowed Lurkers and Roaches are not listed at all.
        """
        return [e for e in self.enemy_fighters() if not e.can_be_attacked]

    def rally_point(self) -> Point2:
        bot = self.bot
        if self.regroup.active:
            return self.regroup.point    # a strike on its way home and lookouts come here too
        nest = self.rush.nest.place()
        if nest is not None:
            return nest
        enemy = bot.scouting.enemy_main_guess
        bases = bot.townhalls.ready or bot.townhalls
        if bot.macro.two_gates.above and any(b.distance_to(bot.start_location) < 5 for b in bases):
            top = bot.early.ramp_point()
            if top is not None:
                return top
        # A nexus being built is the most exposed thing we own: stand on it until it finishes,
        # so units sent to snipe it meet the army instead of a lone building.
        building = bot.townhalls.not_ready
        # A small army stays at the finished bases instead: alone at a new nexus it was beaten piece by piece.
        if (building and bot.townhalls.ready.amount >= 2
                and self.army_supply() >= config.NEXUS_GUARD_SUPPLY and not self.rush.weaker):
            nexus = building.closest_to(enemy)
            return nexus.position.towards(enemy, 5)
        # The last base we have left may be another one than the main: everyone waited on the ramp of a dead main, 45 cells
        # away from the only nexus.
        if not bases or bases.amount == 1 and bases.first.distance_to(bot.start_location) < 5:
            if building:
                hold = bot.early.hold_point() if building.first.distance_to(bot.natural or enemy) < 5 else None
                return hold or building.first.position.towards(enemy, 4)
            return bot.main_base_ramp.top_center.towards(bot.start_location, 2)
        front = bot.early.front_base(bases)
        if bot.natural is not None and front.distance_to(bot.natural) < 5:
            # Natural is the front: an arc just behind its opening.
            hold = bot.early.hold_point()
            if hold is not None:
                return hold
        return front.position.towards(enemy, 7)

    def battery_point(self, near: Point2, max_distance: float = 25.0) -> Point2 | None:
        """The ready shield battery with energy closest to a fight: where to fall back to."""
        batteries = self.bot.structures(U.SHIELDBATTERY).ready.filter(lambda b: b.energy >= 20)
        if not batteries:
            return None
        b = batteries.closest_to(near)
        if b.distance_to(near) > max_distance:
            return None
        return b.position

    def defense_point(self) -> Point2:
        """Where the army waits when nothing is attacking, from what the scouts have seen.

        With three bases the place that Posts chose from where their army is, and how soon it could be at our two outermost bases.
        Before that, a push on its way (scouts saw their army closing in): the base it is heading for.
        Otherwise the rally point (front base, or a nexus under construction).
        """
        bot = self.bot
        if config.ONE_PLACE and self.posts.middle is not None:
            return self.posts.middle
        coming = None if bot.macro.two_gates.above else bot.scouting.incoming_army()
        if coming is not None:
            heading, toward = coming.base, coming.center
            if bot.natural is not None and heading.distance_to(bot.natural) < 5:
                hold = bot.early.hold_point()
                if hold is not None:
                    return hold
            if heading.distance_to(toward) > 1:
                return heading.towards(toward, 6)
            return heading
        return self.posts.middle or self.rally_point()

    def threats(self) -> Units:
        bot = self.bot
        ours = bot.structures
        if not ours:
            return Units([], bot)
        fighters = self._without_onlookers(self.enemy_fighters())
        if not self.answer.on:
            fighters = fighters.exclude_type(TRANSPORTS)       # the whole army would go: Drops.meet() sends a few
        workers = fighters.of_type(WORKERS)
        non_workers = fighters.exclude_type(WORKERS)
        threats = non_workers.filter(lambda e: e.type_id in TRANSPORTS or ours.closest_distance_to(e) < config.THREAT_RADIUS)
        # Enemy workers only count when several come together (worker rush) or attack us. In a cannon rush one builds in our main and two
        # run around our natural to keep our probes busy: all of ours went for those, and the cannons were finished.
        near_workers = workers.filter(lambda e: ours.closest_distance_to(e) < 12)
        many = config.CANNON_WORKERS if self.rush.cannons.rushed else 3
        together = max((near_workers.closer_than(config.WORKERS_TOGETHER, e).amount for e in near_workers), default=0)
        if together >= many or near_workers and bot.scouting.read.response.pull_workers:
            threats = threats + near_workers
        return threats.filter(lambda e: not self.rush.nest.sheltered(e))

    def _without_onlookers(self, enemies: Units) -> Units:
        """A Phoenix that may be a hallucination only looks. Stalkers in range shoot at it anyway, but nobody leaves his place for it.

        In a practice game all of ours, Zealots and an Immortal too, walked 25 cells out of the opening of our second base after a
        fake one. Five seconds later 3,200 stood in front of them, and 730 of our 2,725 were left."""
        if not config.NOT_AFTER_SCOUTS or self.bot.scouting.doubts.over:
            return enemies
        return enemies.exclude_type(U.PHOENIX)

    def _shooters_only(self, army: Units, foes: Units) -> Units:
        """Nothing but flyers came: whoever can't shoot up stays where the army waits, for those who come on foot. Returns the others."""
        if not config.NOT_AFTER_FLYERS or any(not e.is_flying for e in foes):
            return army
        others = army.filter(lambda u: u.type_id not in SHOOTERS)
        if others:
            self.stay(others, self.defense_point(), group=2)
        return army.tags_not_in(others.tags)

    def prey(self) -> frozenset[int]:
        """Enemies that a group of its own deals with. Everybody else takes no notice of them."""
        return self.airwatch.prey | self.shipwatch.prey | self.tempests.prey | self.linewatch.prey

    def _with_recent(self, threats: Units) -> Units:
        """The threats, and those that went out of sight a moment ago. One step into the fog used to end the alarm: in
        the loss to Prodoc the army turned round 24 times in two minutes, back and forth between them and the rally point."""
        now, seen, ours, prey = self.bot.time, threats.tags, self.bot.structures, self.prey()
        hidden = [u for tag, (u, at) in self._seen.items() if 0 < now - at <= config.ANSWER_FADE and tag not in seen
                  and tag not in prey and ours and ours.closest_distance_to(u.position) < config.THREAT_RADIUS]
        return Units(list(threats) + hidden, self.bot) if hidden else threats

    def _part(self, name: str, fn: Callable, *args: Any, otherwise: Any = None) -> Any:
        """One part of step(): what it returns, or `otherwise` when it fails. The others run anyway. One that keeps failing
        rests for a while and lets go of its units, because nobody else gives them orders."""
        bot = self.bot
        if bot.time < self._rests.get(name, 0.0):
            return otherwise
        try:
            return fn(*args)
        except Exception:
            if bot.failed(f"army_{name}") >= config.ARMY_ERRORS and name in ROLES_OF:
                self._rests[name] = bot.time + config.PART_REST
                self.detached = {t: r for t, r in self.detached.items() if r not in ROLES_OF[name]}
            return otherwise

    def _each(self, army: Iterable[Unit], control: Callable[[Unit], None], target: Point2) -> None:
        """Orders unit by unit. An error over one of them must not leave those after it without any."""
        for u in army:
            try:
                control(u)
            except Exception:
                self.bot.failed("army_unit")
                u.attack(target)

    def in_trouble(self, errors: int) -> None:
        """The step itself failed, for the errors-th time."""
        if errors >= config.ARMY_ERRORS:
            self.play_safe()
        if errors >= 2 * config.ARMY_ERRORS:
            self.plain_orders()

    def plain_orders(self) -> None:
        """The step fails whatever is switched off. An attack order for everyone is better than standing around."""
        bot, units = self.bot, self.units()
        home = bot.townhalls.center if bot.townhalls else bot.start_location
        enemy = bot.scouting.enemy_main_guess
        threats = self.threats()
        if threats:
            spot = threats.closest_to(home).position
        elif self.army_supply() >= config.PLAIN_ATTACK_SUPPLY:
            spot = bot.enemy_structures.closest_to(home).position if bot.enemy_structures else enemy
        else:
            front = bot.townhalls.closest_to(enemy).position if bot.townhalls else home
            spot = front.towards(enemy, 6)
        for u in units:
            u.attack(spot)

    def play_safe(self) -> None:
        """Something in here keeps failing. The army would stand still, so the newest parts are off for the rest of this game."""
        if (self.judge.enabled or self.answer.enabled or self.regroup.on or self.recall.on or self.cliffs.on or self.worms.on
                or self.spies.on):
            log.error("[%s] fight choices, regroup, recall, cliffs, worms and spies off, the old rules from here on",
                      self.bot.time_formatted)
            self.judge.enabled = self.answer.enabled = self.regroup.on = self.recall.on = self.cliffs.on = False
            self.worms.on = self.spies.on = False

    # ---------------------------------------------------------------- step --
    async def step(self) -> None:
        bot, run = self.bot, self._part
        run("flyers", bot.air.update)
        alive = {t: r for t, r in self.detached.items() if bot.units.find_by_tag(t) is not None}
        run("runby", self.runby.count_losses, alive)
        self.detached = {t: r for t, r in self.detached.items() if t in alive}
        self._remember_enemies(self._without_onlookers(self.enemy_fighters()))
        run("four_gate", bot.four_gate.lead)
        run("probe_fight", self.probe_fight.look_after_the_hurt)
        run("rush", self.rush.look, self.threats())
        run("rush", self.rush.save_refunds)
        run("bunker_watch", self.rush.bunkers.step)
        threats = self.threats()
        threats = run("linewatch", self.linewatch.step, threats, otherwise=threats)
        threats = run("early_posts", bot.early.leave_to_guards, threats, otherwise=threats)
        ours = self.value(self.units())
        run("beating", self._look_for_a_beating, ours)
        if threats and self.value(threats) > 0.8 * ours:
            self.outmatched_at = bot.time
        # A raid that one half of the army handles is no reason to call the lookouts home. Counting heads, 4 zerglings
        # called them all and 3 colossi nobody.
        if self.value(threats) >= config.ALARM_SHARE * ours and threats and not self.posts.local:
            self._alarm_until = bot.time + config.ALARM_SECONDS
        no_lookouts = (bot.time < self._alarm_until or self.rush.all_hands or self.strike.takes_everyone or self._few_against_a_push()
                       or self.linewatch.short)
        run("rovers", self.rovers.run, no_lookouts)
        run("pickets", self._pickets, no_lookouts)
        run("vision", self._vision_duty, no_lookouts)
        run("walk_home", self._walk_home)
        run("hunters", self._hunters)
        run("worms", self.worms.step)
        run("spies", self.spies.step, not no_lookouts and not threats)
        run("gate", bot.gate.open_up, threats, not no_lookouts)
        run("runby", self.runby.step, self.value(threats) < config.RUNBY_CALM * ours)
        run("drops", self.drops.meet, threats)
        threats = run("airwatch", self.airwatch.step, threats, otherwise=threats)
        threats = run("shipwatch", self.shipwatch.step, threats, otherwise=threats)
        threats = run("tempests", self.tempests.step, threats, otherwise=threats)
        for_the_army = run("home_guard", self._home_guard, threats, otherwise=threats)
        fighters = self._without_onlookers(self.enemy_fighters())
        run("recall", self.recall.step)
        run("strike", self.strike.step, for_the_army)
        if self.mode is Mode.ATTACK:
            threats = for_the_army
        # Two templar on their way to become an archon get no other order. The formation called them back every second: a pair
        # 6 apart took 55 s to join, now 3.
        army = self.units().tags_not_in(self.detached).filter(lambda u: not bot.templar.busy(u))
        self._leash = self._going_to = None
        bot.economy.unsafe_bases = {n.tag for n in bot.townhalls.ready.tags_in(bot.economy.unsafe_bases)
                                    if self._enemies_around(n.position, 16.0)} | self.rush.cannons.bases_under_fire()
        bot.economy.under_guns = self.rush.nest.fields()
        self.in_combat = bool(threats) or (bool(fighters) and any(fighters.closer_than(10, u) for u in army))
        if self.in_combat:
            self._last_combat = bot.time
        if threats.amount >= 4:
            self._home_fight_at = bot.time

        gone = run("clear_out", self.rush.clear_out, army, threats) if self.mode is Mode.DEFEND else None
        if gone:
            army = army.tags_not_in(gone.tags)
            threats = self.rush.raid
        if self.mode is Mode.DEFEND and run("gate", bot.gate.fight, army, threats):
            self.rush.step_aside()
            if not bot.gate.called:
                run("probes", self._worker_defense, threats.filter(lambda e: e.is_flying or bot.gate.inside(e.position)), army)
            return
        if self.mode is Mode.DEFEND and run("rush_fight", self.rush.fight, army, threats):
            return
        run("probes", self._worker_defense, threats, army)
        if self.mode is Mode.DEFEND and run("rush_fight", self.rush.stay_clear, army, threats):
            return
        if gone and not army:
            self._observers(gone, self.rush.clearing)
            return
        raided = self._raided(threats, army)
        self._choose_mode(army, raided)

        rally = self.rally_point()
        if self.mode is Mode.ATTACK and raided:
            # Defensive identity: a real counter-attack on our bases beats any attack of ours.
            log.info("[%s] bases under attack, army recalled", bot.time_formatted)
            self.mode = Mode.DEFEND
            self._attack_cooldown_until = bot.time + 60
            self._leaving_until, self._called_home = bot.time + 25, True
        answers = self.answer.on or self.answer.early(army)
        known = self._with_recent(threats) if answers else threats
        if self.mode is Mode.DEFEND and bot.macro.two_gates.above:
            known = run("two_gates", bot.macro.two_gates.who_comes_up, known, otherwise=known)
        if run("posts", self.posts.run, army, known):
            self._observers(army, rally)
            return
        if self.mode is not Mode.ATTACK:
            self.packs.end()
        pull_back, tether = False, None
        if self.mode is Mode.ATTACK:
            target = self.attack_spot = self._attack_target()
            if self._mustering(army, rally):
                if threats or self.in_combat:
                    self._micro(army, threats.closest_to(rally).position if threats else rally, rally)
                else:
                    self._formation(army, rally)
                self._observers(army, rally)
                return
            late = None
            if config.PACKS:
                army, late = self.packs.split(army, rally)
            if self._should_retreat(army):
                log.info("[%s] attack called off, back to defense", bot.time_formatted)
                self.mode = Mode.DEFEND
                self._attack_cooldown_until = bot.time + 90
                stand = self._fight_at_home() if self.judge.on else None
                if stand is not None:
                    target = stand      # they met us at our own door: stay, the next step defends it
                else:
                    self._leaving_until, self._called_home = bot.time + 25, False
                    pull_back = self.judge.on
                    target = self.way_home.point("army", army) if pull_back else rally
            if late and threats:
                self._micro(late, threats.closest_to(rally).position, rally, name="followers")
            elif late:
                self._formation(late, rally)
        elif known:
            early = bot.time < config.GATHER_FROM and self.army_supply() < config.GATHER_MIN_SUPPLY
            if early or not config.GATHER:
                # The first few units have nowhere to fall back to: the natural is not even finished, and walking
                # them up to the main hands it over. Defend what we have, as long as it is close.
                home = bot.townhalls.center if bot.townhalls else bot.start_location
                foes = known
                if config.GUARDS_BY_NEED and bot.pvt is not None and not answers:
                    foes = self.answer.front(army, known)
                spot = target = foes.closest_to(home).position
                rally = self._place(rally)
                if not self.answer.on:
                    army = self._shooters_only(army, known)
                    if not army:
                        self._observers(army, rally)
                        return
                if answers:
                    answered = self.answer.send(army, known, home, rally)
                    army, spot, target, foes = answered.rest, answered.spot, answered.target, answered.group or known
                    if spot is None or not army:    # only raids, and squads deal with them: everybody else stays put
                        if army:
                            self.stay(army, rally if self.judge.on and self._waits() else self.defense_point(), tethered=self.stands_fast())
                        self._observers(army, rally)
                        return
                close = bot.structures.closest_distance_to(spot) <= 8 or self._shelled(known)
                if not close and not self._upon_us(army, foes, spot.distance_to(rally)) and not self._can_take_fight(army, spot):
                    # Fall back into battery range, if there is any, and make them come to us; else to the rally point.
                    fallback = self.battery_point(spot)
                    target = fallback.towards(spot, 2) if fallback is not None else rally
                    if self.judge.on and fallback is None and bot.townhalls:
                        # Wait at the base they are coming for, not at the newest one on the other side of the map.
                        # Nobody runs here: behind us are only probes.
                        base = bot.townhalls.closest_to(spot).position
                        if not self._waits() or rally.distance_to(base) > config.WAIT_LATE_NEAR:
                            target = base.towards(spot, 3)
                    if self._waits():
                        tether = target
            else:
                target, rally = self._defend(army, known, rally)
        else:
            target = self._intel_target(army)
            if target is None:
                rally = self.defense_point()
                self._stood = rally, bot.time
                target = rally
                tether = rally if self._waits() else None
                if army and self.judge.on:
                    if self.judge.closing_in("army", army, near_home=True):
                        # A step outside our bases, or out of sight for a moment, and we win this: go on.
                        target = self.judge.groups["army"].where or rally
                    elif self.in_combat and army.center.distance_to(rally) > 15:
                        # Coming home from an attack we called off: keep walking, all of us.
                        pull_back, target = True, self.way_home.point("army", army)
        if not threats and bot.time - self._stance_at > 5:
            self.stance, self.strongpoint = Stance.HOLD, None

        cliff = None
        if self.mode is Mode.DEFEND and not pull_back and not self.regroup.active:
            cliff = self.cliffs.look(army)
            if cliff is not None and target.distance_to(cliff.them) < config.CLIFF_SAME:
                target = cliff.goal
        if self.mode is Mode.DEFEND and known:
            self._going_to = target
        waiting = None
        if self.mode is Mode.DEFEND and not config.GATHER and cliff is None:
            army, waiting = self.regroup.split(army, known)
        if waiting:
            self._formation(waiting, self.regroup.point)
        if self.mode is Mode.DEFEND and bot.time < self._leaving_until:
            army = army.tags_not_in(self._recall_army(army, threats, target if pull_back else rally))
        front = run("march", self.march.waiting, "army", army, target) if self.mode is Mode.ATTACK and not pull_back else None
        self._micro(army, target, rally, pull_back=pull_back, cliff=cliff, tether=tether, wait=front)
        self._observers(waiting or army, target)

    def _recall_army(self, army: Units, threats: Units, rally: Point2) -> set[int]:
        """An attack was called off a moment ago. Tags of the units a recall takes care of."""
        raid = main_group([e for e in threats if e.type_id not in WORKERS], self.value)
        if not raid:
            return self.recall.bring("army", army, rally)
        base = self.bot.townhalls.closest_to(Point2.center([e.position for e in raid])).position if self.bot.townhalls else rally
        need = config.RECALL_ENOUGH * self.value(raid) - self.value(self.units().closer_than(35, base))
        return self.recall.bring("army", army, base, self._called_home, need)

    def _intel_target(self, army: Units) -> Point2 | None:
        """Nothing is hitting our buildings yet, but the scouts or guards saw something worth moving for."""
        bot = self.bot
        recon = bot.recon
        # A drop or air harass the phoenix guards spotted at one of our bases.
        if recon.alert is not None and bot.time < recon.alert_until and (
                not self.judge.on or self._can_take_fight(army, recon.alert, at_home=True)):
            return recon.alert
        # Tanks, lurkers, liberator zones... setting up on our bases: break the contain while it is small.
        siege = bot.scouting.siege_threats()
        if siege:
            bases = bot.townhalls
            spot = min(siege, key=lambda s: bases.closest_distance_to(s.position)).position
            if self._can_take_fight(army, spot):
                if bot.time - self._last_siege_log > 20:
                    self._last_siege_log = bot.time
                    log.info("[%s] intel: siege units near our base at (%.0f, %.0f), moving to break it",
                             bot.time_formatted, spot.x, spot.y)
                return spot
        return None

    # ----------------------------------------------------------- home guard --
    def _raid_value(self, raid: Units | list[Unit]) -> float:
        """What hits our bases, with those we saw right behind it: the first few units of an army look like a raid, and
        the attack went on while 12,000 walked into our front base behind a "raid" worth 900.

        But not when most of them are in a fight with our attack. In a ladder game played on from 9:05 (TYPHON) a single
        zergling near our third base counted for their whole army, which we were beating 30 cells away: 15 units left that
        fight as a guard, and a nexus recalled 23 more.
        """
        if not self.answer.on:
            return self.value(raid)
        # A drop comes without its army. In a practice game one Medivac over a lone pylon, 25 cells from theirs, turned 21 of 25 attackers round.
        if all(self.drops.brings(e) for e in raid):
            return self.value(raid) + self.drops.inside(raid)
        fought = self._fought()
        seen, total = self.value(raid), self.answer.total(list(raid), {u.tag for u in fought})
        return seen if fought and self.value(fought) >= total - seen else total

    def _raided(self, threats: Units, army: Units) -> bool:
        """Too much at our bases for an attack with everyone: we don't start one, and come back from one."""
        if not threats:
            return False
        recall_share = 0.5 if self.closing_out() else 0.25  # closing out: only a real counter-attack recalls
        limit = max(800.0, recall_share * self.value(army))
        return self.value(threats) > limit or self._raid_value(threats) > limit

    @per_step
    def _fought(self) -> list[Unit]:
        """Enemies close to our attack a moment ago."""
        attack = [u for u in self.units() if self.detached.get(u.tag) == "strike"
                  or self.mode is Mode.ATTACK and u.tag not in self.detached]
        seen = [u for u, at in self._seen.values() if self.bot.time - at <= config.FOUGHT_SECONDS]
        if not attack or not seen:
            return []
        us, them = np.array([u.position for u in attack]), np.array([u.position for u in seen])
        near = np.hypot(*(them[:, None] - us[None]).transpose(2, 0, 1)).min(axis=1) < config.FOUGHT_NEAR
        return [u for u, yes in zip(seen, near) if yes]

    def _home_guard(self, threats: Units) -> Units:
        """The army is away and something hits our bases: send back enough to beat it, and let the rest go on.

        On the ladder six attacks in a row were called off for raids of at most half our army, most of them with 2 to 7
        times their army on our side. Returns the threats the rest of the army still has to care about.
        """
        bot = self.bot
        self.guarded = None
        guard = {t for t, r in self.detached.items() if r == "homeguard"}
        raid = [e for e in threats if e.type_id not in WORKERS]
        away = self.mode is Mode.ATTACK or self.strike.attacking
        if raid:
            self._raid_at = bot.time
        if not config.LEAD or (not guard and not (away and raid)):
            return threats
        if not away or (not raid and bot.time - self._raid_at > config.GUARD_STAY):
            for t in guard:
                self.detached.pop(t, None)
            return threats
        everyone = self.units()
        ours = {u.tag: u for u in everyone}
        if raid:
            spot = max(raid, key=lambda e: sum(o.distance_to(e) < 10 for o in raid)).position
            # When the whole army attacks nobody else fights here, so whoever is still at home has to join the guard.
            waiting = self.mode is not Mode.ATTACK or not config.FLAK
            near = [u for u in everyone
                    if u.tag in guard or waiting and u.tag not in self.detached and u.distance_to(spot) < 25]
            need = guard_need(self._raid_value(raid), self.value(near), self.value(everyone))
            if need is None:
                for t in guard:
                    self.detached.pop(t, None)
                return threats          # too big for a guard: the old rules bring everyone home
            walkers = [e for e in raid if e.type_id not in RAIDERS] if config.FLAK else raid
            if len(walkers) < len(raid):
                need = guard_need(self._raid_value(walkers), self.value(near), self.value(everyone)) or 0.0
            candidates = everyone.filter(lambda u: u.tag not in guard and self.detached.get(u.tag) in (None, "strike")
                                         and u.type_id in {U.STALKER, U.ZEALOT, U.IMMORTAL, U.ARCHON})
            added, flak = 0, self.flak.call()
            up_first = flak > 0
            for u in sorted(candidates, key=lambda u: (up_first and u.type_id not in SHOOTERS,
                                                       u.distance_to(spot) - config.GUARD_HEALTHY * _health_share(u))):
                if need <= 0 and (flak <= 0 or u.type_id not in SHOOTERS):
                    break
                if u in near:
                    continue
                self.detached[u.tag] = "homeguard"
                guard.add(u.tag)
                worth = self.value([u])
                need -= worth
                flak -= worth if u.type_id in SHOOTERS else 0.0
                added += 1
            if added:
                log.info("[%s] home guard: %d units against a raid worth %.0f at (%.0f, %.0f), the rest goes on",
                         bot.time_formatted, len(guard), self.value(raid), spot.x, spot.y)
            enough = config.GUARD_RATIO * self._raid_value(walkers) - self.value([u for u in near if u.tag not in guard])
            if len(walkers) < len(raid):
                enough = max(enough, self.value([u for u in everyone if u.tag in guard and u.type_id in SHOOTERS]))
            self.guarded = spot, self._raid_value(raid)
        else:
            spot, enough = self.rally_point(), 0.0
        group = everyone.tags_in({t for t in guard if t in ours})
        if group and config.GUARD_GOES_HOME:
            group = self._send_home(group, spot, bool(raid), enough)
        if group:
            self._micro(group, spot, self.rally_point(), away=True, name="homeguard")
        tags = {e.tag for e in raid}
        return threats.filter(lambda e: e.tag not in tags)

    def _send_home(self, guard: Units, spot: Point2, raided: bool, enough: float) -> Units:
        """Those of the guard who are still far away: a nexus recalls them, or they walk. Returns the others, who fight.

        They used to get an attack order from the middle of our attack, and joined every fight around them. 12 units called
        back from the enemy's base against 40 zerglings were still there 75 seconds later, and 32 probes were dead."""
        bot = self.bot
        base = bot.townhalls.closest_to(spot).position if bot.townhalls else spot
        there = guard.closer_than(config.GUARD_WALK, spot)
        taken = self.recall.bring("homeguard", guard.tags_not_in(there.tags), base, raided and enough > 0, enough,
                                  config.GUARD_RECALL_UNITS, stay=self.units().tags_not_in(guard.tags))
        self._pull_back(guard.tags_not_in(there.tags | taken), self.enemy_fighters(), spot,
                        bot.already_pending_upgrade(Up.BLINKTECH) == 1)
        return there

    # ------------------------------------------------------------- closeout --
    @per_step
    def closing_out(self) -> bool:
        """Far ahead: finish the game instead of trading forever (AI Arena scores a 60-minute tie as nothing).

        On when we have killed at least twice what we lost, after 12:00, with a big army; stays on until
        the army drops below CLOSEOUT_MIN_ARMY. Also on when their army is next to nothing (COLLAPSED_LEAD), however
        costly the fights before were: a ladder game was tied at 45:00 against 0 workers and 3 buildings.
        """
        bot = self.bot
        sc = bot.state.score
        army = self.army_supply()
        if self._closeout:
            if army < config.CLOSEOUT_MIN_ARMY:
                self._closeout = self._collapsed = False
                log.info("[%s] closeout off: army down to %d supply", bot.time_formatted, army)
            elif self._collapsed and self.value(self.units()) < config.COLLAPSED_OVER * bot.scouting.army_estimate():
                self._closeout = self._collapsed = False
                log.info("[%s] closeout off: they do have an army (about %.0f)", bot.time_formatted,
                         bot.scouting.army_estimate())
            return self._closeout
        if (config.LEAD and bot.time > config.COLLAPSED_FROM and army >= config.CLOSEOUT_START_ARMY
                and bot.scouting.army_info_fresh()
                and self.value(self.units()) >= config.COLLAPSED_LEAD * bot.scouting.army_estimate()):
            self._closeout = self._collapsed = True
            log.info("[%s] closeout: they have next to no army left (about %.0f against our %.0f)", bot.time_formatted,
                     bot.scouting.army_estimate(), self.value(self.units()))
            return True
        killed = sc.killed_value_units + sc.killed_value_structures
        lost = sc.lost_minerals_army + sc.lost_vespene_army + sc.lost_minerals_economy + sc.lost_vespene_economy
        if (bot.time > config.CLOSEOUT_EARLIEST and army >= config.CLOSEOUT_START_ARMY
                and killed >= config.CLOSEOUT_KILL_RATIO * max(lost, 1.0) and self._far_ahead_now()):
            self._closeout = True
            log.info("[%s] closeout: killed %.0f vs lost %.0f, army %d supply: hunting every building",
                     bot.time_formatted, killed, lost, army)
        return self._closeout

    def _far_ahead_now(self) -> bool:
        """Killing twice what we lost says little when both are small: 700 against 350 at 14:16 sent the whole army, with
        no way back, into a bigger one. Their army has to be clearly smaller today as well."""
        sc = self.bot.scouting
        return (not config.LEAD or not sc.army_info_fresh()
                or self.value(self.units()) >= config.CLOSEOUT_LEAD * sc.army_estimate())

    def _hunters(self) -> None:
        """While closing out, a few fast units sweep the stalest places on the map for hidden buildings."""
        bot = self.bot
        hunters = {t for t, r in self.detached.items() if r == "hunt"}
        if not self.closing_out() or config.HUNT_LAST and not self._time_to_hunt():
            for t in hunters:
                self.detached.pop(t, None)
                self._hunt_target.pop(t, None)
            return
        units = self.units()
        free = units.tags_not_in(self.detached).of_type({U.STALKER, U.ZEALOT})
        while len(hunters) < config.HUNTERS and free:
            pick = (free.of_type(U.STALKER) or free).furthest_to(bot.start_location)
            self.detached[pick.tag] = "hunt"
            hunters.add(pick.tag)
            free = free.tags_not_in({pick.tag})
        taken = {p for t, p in self._hunt_target.items() if t in hunters}
        for tag in hunters:
            u = units.find_by_tag(tag)
            if u is None:
                self.detached.pop(tag, None)
                self._hunt_target.pop(tag, None)
                continue
            target = self._hunt_target.get(tag)
            if target is None or u.distance_to(target) < 3 or bot.is_visible(target):
                options = bot.scouting.stalest_hunt_points(u.position, 1, taken)
                if not options:
                    continue
                target = options[0]
                taken.add(target)
                self._hunt_target[tag] = target
            seen = bot.enemy_structures.closer_than(10, u)
            u.attack(seen.closest_to(u) if seen else target)

    def _time_to_hunt(self) -> bool:
        """Lone units only find buildings once hardly any army is left to meet. Until then the army has bases to attack."""
        sc = self.bot.scouting
        return not sc.structures or sum(s.value for s in sc.army_book.values()) < config.HUNT_ARMY

    def _choose_mode(self, army: Units, raided: bool = False) -> None:
        """Is it time to attack with everyone? Not while our bases are `raided`: everybody is there to deal with that first."""
        bot = self.bot
        if raided and config.RAID_FIRST:
            return
        if self.mode is not Mode.ATTACK and self.closing_out() and bot.time >= self._attack_cooldown_until - 40:
            self.second_front = config.LEAD and self.strike.attacking
            if self.second_front and not self._strong_alone(army):
                return  # already in their base: calling everyone home to gather first would only give them time
            self.mode = Mode.ATTACK
            self._muster_until = bot.time + config.MUSTER_SECONDS
            self._attack_start_supply = self.army_supply()
            log.info("[%s] closeout attack (army supply %d)%s", bot.time_formatted, self._attack_start_supply,
                     ", a second group beside the strike" if self.second_front else "")
            return
        if self.strike.level >= 2 and self.strike.attacking:
            return  # the strike is doing the job and gets the new units; home stays guarded
        if self.mode is Mode.ATTACK or bot.time < 6 * 60 + 30 or bot.time < self._attack_cooldown_until:
            return
        # Templar are worth their storms, not a fight: without them 6,974 against 5,740 looked like a winning attack.
        our_value = self.value(army.exclude_type(U.HIGHTEMPLAR))
        # What we saw recently can be a small part of their army: also use the biggest army we have ever seen.
        # Scouting rarely sees a whole army, so also assume a typical army for the game time
        # (about 1,000 resources per minute after 3:00). Lost to an unseen Terran army without this.
        expected = min(9000.0, max(0.0, (bot.time / 60 - 3) * 1000))
        enemy_value = max(bot.scouting.enemy_army_value(), bot.scouting.peak_enemy_army_value, expected)
        known, lead = config.LEAD and bot.scouting.army_info_fresh(), 1.2
        if known:
            # The biggest army ever seen stays big after it died, and the clock guess was 3 times too high after
            # 11:00 on the ladder: the bot sat at 200/200 against almost nothing.
            enemy_value, lead = bot.scouting.army_estimate(), lead_needed(bot.minerals, self.they_fly())
        # Maxed out still needs a lead on what we know of their army.
        supply = bot.supply_used + self.held_supply()  # room kept for templar counts as filled
        maxed = supply >= config.ATTACK_SUPPLY and our_value >= lead * enemy_value
        far_ahead = (
            enemy_value > 0
            and our_value >= config.ATTACK_ARMY_RATIO * enemy_value
            and bot.supply_used >= 150
        )
        # Attrition: maxed with a bank that rebuilds most of the army is a trade we can always afford.
        # CheatInsane games sat at 200 supply with 20,000+ minerals banked and never moved out.
        remax = not known and supply >= 190 and bot.minerals >= 2500 and bot.vespene >= 500   # known: in `lead` already
        if self.strike.level >= 2 and config.STRIKE_HOLD_MAXED:
            # Not into a bigger army: that cost 11,000 for 6,000 in one trip. Strikes trade where their army isn't.
            remax = remax and our_value >= enemy_value
        if maxed or far_ahead or remax:
            self.mode, self.second_front = Mode.ATTACK, False
            self._muster_until = bot.time + config.MUSTER_SECONDS
            self._attack_start_supply = self.army_supply()
            log.info("[%s] moving out (army supply %d, value %.0f vs %.0f)",
                     bot.time_formatted, self._attack_start_supply, our_value, enemy_value)

    def _strong_alone(self, army: Units) -> bool:
        """A strike is taking their bases and the game is won. Can the units at home take another base at the same time?

        Counted against what we have seen: the usual growth since then (army_estimate) made 4,000 of the last 600, three
        minutes after their economy was gone."""
        sc = self.bot.scouting
        return (config.FINISH_TOGETHER and bool(army) and sc.army_info_fresh()
                and self.value(army) >= config.SECOND_FRONT * sc.army_seen())

    def has_lead(self, our_value: float) -> bool:
        """Nearly full and ahead (or rich) by what we know of them: time to go with everyone (bot/strike.py)."""
        sc = self.bot.scouting
        return (config.LEAD and sc.army_info_fresh() and sc.army_located()
                and should_press(our_value, sc.army_estimate(), self.bot.supply_used, self.bot.minerals, self.they_fly(),
                                 self.bot.pvp is not None))

    def they_fly(self) -> bool:
        """A Protoss whose army is a fleet: it gets better the longer we wait, and ours at full supply does not."""
        return self.bot.pvp is not None and self.bot.pvp.air

    def _mustering(self, army: Units, where: Point2) -> bool:
        """Gather before an attack leaves. The army may stand in two halves with lookouts all over the map: sent off
        straight from there it arrived in pieces (1,025 killed for 3,900 lost, against 6,225 for 2,725 together)."""
        if self.bot.time >= self._muster_until:
            return False
        if self.gathered(army, where):
            log.info("[%s] army gathered, attack leaves", self.bot.time_formatted)
            self._muster_until = -99.0
            return False
        return True

    def gathered(self, group: Units, where: Point2) -> bool:
        """By what they are worth: three Colossi are 3 of 24 units and a third of the army."""
        worth = [self.value([u]) for u in group] if config.MARCH_TOGETHER else None
        return gathered([u.position for u in group], where, config.MUSTER_RADIUS, config.MUSTER_SHARE, worth)

    def _should_retreat(self, army: Units) -> bool:
        if self.judge.on and army and self.judge.leaving("army", army):
            return True
        if self.closing_out():
            return False  # closing_out() itself ends once the army is too small
        if self.army_supply() < 0.5 * self._attack_start_supply:
            return True
        if not army:
            return True
        center = army.center
        bot_structures = self.bot.enemy_structures.of_type(ARMED_STRUCTURES).ready
        local_enemy = self.enemy_fighters().closer_than(14, center)
        if not local_enemy:
            return False
        if self.judge.on:
            return False
        near = army.closer_than(14, center)
        if self.value(near) < config.RETREAT_RATIO * self.value(local_enemy):
            return True
        if not config.GATHER:
            return False
        enemy = list(local_enemy) + list(bot_structures.closer_than(12, center))
        return strength_ratio(self._side(list(near), enemy), self._side(enemy, list(near))) < config.ATTACK_RETREAT_RATIO

    def _shelled(self, foes: Units) -> bool:
        """Do they shoot at our buildings from further away than the 8 cells that count as "at our base"?"""
        ours = self.bot.structures
        return any(ours.closest_distance_to(e.position) <= config.SHELL_REACH for e in foes if e.type_id in SHELLS)

    def _waits_early(self) -> bool:
        """Against Protoss and Terran, before bot/judge.py decides: an army that is too big for us is met at our place and not followed from there.

        Terran: 4,200 of ours left the opening of the second base for the first three marines of 3,250. These stepped back, the stalkers turned
        round, and the immortal, the colossus and five zealots stood there alone. Nobody waits for siege tanks and cyclones: they reach further."""
        if config.PVP_TETHER <= 0 or self.judge.on:
            return False
        return self.bot.pvp is not None or config.PVT_WAITS and self.bot.pvt is not None and not self._outranged()

    def _waits(self) -> bool:
        """The same after that against everybody. It counts once the judge said that it is not worth walking out to them."""
        return config.WAIT_LATE and not self._outranged() if self.judge.on else self._waits_early()

    def stands_fast(self) -> bool:
        """While squads deal with a raid: do the others stay in their rows, or go for whoever comes within 12 of one of them?"""
        return not self.answer.on or self._waits()

    def _outranged(self) -> bool:
        ours, now, kinds = self.bot.structures, self.bot.time, OUTRANGE | OUTRANGE_LATE if self.judge.on else OUTRANGE
        return bool(ours) and any(u.type_id in kinds and now - at <= config.EARLY_BEHIND and ours.closest_distance_to(u.position) < config.OUTRANGE_NEAR
                                  for u, at in self._seen.values())

    def _reach(self) -> float:
        """How far from the place where we wait we go for one of them."""
        if self.bot.macro.two_gates.above:
            return config.TWO_GATES_REACH
        return config.PVP_TETHER if self.bot.pvt is None else config.PVT_TETHER

    def _place(self, rally: Point2) -> Point2:
        """Where we stood when they came: falling back means going there, and what is far away is measured from there.

        With three bases we stand between the two outer ones. In a practice game everybody left an even fight there after five seconds and
        walked 13 cells along our front to the rally point, with ten Zealots behind them: 1,700 of ours for 600 of theirs."""
        if not config.PVP_KEEP_PLACE or not self._waits():
            return rally
        if self._stood is not None and self.bot.time - self._stood[1] < config.PVP_KEEP_PLACE:
            return self._stood[0]
        return self.posts.middle or rally

    def _upon_us(self, army: Units, foes: Units, out: float = 0.0) -> bool:
        """Has the fight come to most of us already? Then nobody goes back to wait for it at the base.

        out: how far from the place where we wait the closest of them is. In a practice game 3,200 stepped back after the first shots.
        Our 2,575 stayed close behind them, so this said yes until they were 30 cells away and died there, with four new stalkers at home."""
        if not config.UPON_US or not (self.judge.on or config.UPON_US_EARLY):
            return False
        distance, waits = config.UPON_US_DISTANCE, out > 0 and self._waits()
        if waits:
            distance = config.PVP_UPON_US
            if out > config.PVP_TETHER:
                return False
        if touching_share(xy(army), xy(foes), distance) >= config.UPON_US_SHARE and (
                not waits or not self.judge.on or self._many_are_here(army, foes, self._near(army, foes, distance))):
            self._upon_us_at = self.bot.time
        return self.bot.time - self._upon_us_at < config.UPON_US_SECONDS

    def _near(self, army: Units, foes: Units, distance: float) -> list[Unit]:
        """Those of them that are this close to one of ours."""
        ours, theirs = xy(army), xy(foes)
        if not len(ours) or not len(theirs):
            return []
        gaps = np.hypot(ours[:, None, 0] - theirs[None, :, 0], ours[:, None, 1] - theirs[None, :, 1]).min(axis=0)
        return [e for e, gap in zip(foes, gaps) if gap < distance]

    def _many_are_here(self, army: Units, foes: Units, near: list[Unit]) -> bool:
        """Are these a good part of their army, or only the first few of it?"""
        may_be = max(self.value(foes), self.judge.may_be_here(foes.closest_to(army.center).position))
        return self.value(near) >= config.UPON_US_MASS * may_be

    def _brace(self, name: str, army: Units, enemies: Units, where: Point2, blink: bool) -> bool:
        """We wait for them, and only the first few are here: our rows stand still and shoot. False: each goes for those near it.

        A Terran push stops out of our range, and its first few come closer. Thirteen Zealots ran at these one after the other and
        died 14 cells in front of everybody else, before our Colossi had fired."""
        bot, now = self.bot, self.bot.time
        health = {u.tag: u.health + u.shield for u in army}
        before, self._health[name] = self._health.get(name, {}), health
        if not config.BRACE or not self.judge.on or not enemies or now < self._loose.get(name, 0.0):
            return False
        near = self._near(army, enemies, config.BRACE_NEAR)
        since, last = self._contact.get(name, (now, -99.0))
        if near:
            since = since if now - last <= config.BRACE_FADE else now
            self._contact[name] = since, now
            fight = now - since > config.BRACE_SECONDS or self._many_are_here(army, enemies, near)
        else:       # hit from where we can't answer, and not by the last shot of somebody who stepped back
            fight = now - last > config.BRACE_LAST_SHOT and any(h < before.get(tag, 0.0) for tag, h in health.items())
        if fight:
            self._loose[name] = now + config.BRACE_LOOSE
            return False
        if not near:
            self._formation(army, where, group=HALVES.get(name, -1))
            return True

        def stand(u: Unit) -> None:
            if walks_away(bot, u, enemies, blink):
                return
            close = enemies.closer_than(12, u)
            if u.type_id == U.SENTRY:
                self._sentry(u, army, close, where)
            elif u.type_id == U.HIGHTEMPLAR:
                bot.templar.templar(u, army, close, where)
            elif u.type_id == U.DISRUPTOR:
                bot.nova.walk(u, army, enemies.closer_than(config.NOVA_SEES, u), where)
            elif u.type_id in AIR_TYPES:
                bot.air.fight(u, army, close, where)
            elif u.distance_to(where) > config.BRACE_ROOM and not close:
                u.move(where)
            elif not (u.orders and u.orders[0].ability.exact_id == AbilityId.HOLDPOSITION_HOLD):
                u.hold_position()

        self._each(army, stand, where)
        return True

    def _fight_at_home(self) -> Point2 | None:
        """Where to stand if the main army's fight is at one of our own bases, else None. Leaving a base we stand at gives
        it away and gets us shot in the back: behind it are only probes and the next base."""
        fight, bases = self.judge.groups.get("army"), self.bot.townhalls
        if fight is None or fight.where is None or not bases:
            return None
        base = bases.closest_to(fight.where).position
        return base.towards(fight.where, 3) if base.distance_to(fight.where) < config.JUDGE_HOME else None

    def _behind(self, where: Point2) -> float:
        """What may be here already, or right behind the few in sight, before the judge looks at such things: whoever we saw a moment ago
        and could be here by now, and everyone they should have while an attack is on its way.

        In two practice games all of ours left the opening of the second base for the first stalkers in sight, 30 cells away. That was
        the front of 4,400, standing there together, against 4,175 of ours arriving in a long line."""
        if not config.EARLY_BEHIND:
            return 0.0
        scouting = self.bot.scouting
        everyone = self.bot.macro.holding() or self.bot.pvt is not None and self._waits_early() and not (
            scouting.army_located() and scouting.army_over_there())
        return max(scouting.could_be_at(where, config.EARLY_BEHIND), scouting.army_estimate() if everyone else 0.0)

    def _can_take_fight(self, army: Units, where: Point2, at_home: bool = False) -> bool:
        if self.judge.on:
            return self.judge.worth("army", army, where, at_home)
        if not config.GATHER:
            seen = self._without_onlookers(self.enemy_fighters()).closer_than(14, where)
            static = self.bot.structures.of_type(ARMED_STRUCTURES | {U.SHIELDBATTERY}).ready.closer_than(10, where)
            lead = config.PVT_GO_OUT if self.bot.pvt is not None and self._waits_early() else config.ENGAGE_RATIO_AWAY
            return not seen or self.value(army) + 250 * static.amount >= lead * max(self.value(seen), self._behind(where))
        enemy = self._enemies_around(where, memory=40.0)
        if not enemy:
            return True
        body, static = self._body(army), self._static_side(where, enemy)
        ours = self._side(body, enemy).plus(static.dps, static.hp)
        return strength_ratio(ours, self._side(enemy, body)) >= config.OPEN_FIGHT_RATIO

    def _attack_target(self) -> Point2:
        bot = self.bot
        structures = [s for s in bot.scouting.structures.values()]
        army = self.units()
        if self.second_front:
            army = army.tags_not_in(self.detached)
        origin = army.center if army else bot.start_location
        if config.LEAD:
            # Buildings that lifted off may hang where we can't walk: the army would stand under them forever.
            structures = [s for s in structures if s.type_id not in LIFTED or bot.in_pathing_grid(s.position)]
            if self.closing_out():
                # Bases first: with the workers dead nothing new comes. Closest building first took 4 to 6 minutes on
                # the ladder, with a full army against next to nothing, because their economy kept going.
                structures = [s for s in structures if s.type_id in TOWNHALLS] or structures
                if self.second_front and self.strike.attacking:
                    structures = [s for s in structures
                                  if s.position.distance_to(self.strike.target) > config.SAME_TARGET] or structures
        if structures:
            if self.judge.on:
                structures = [s for s in structures if not self.judge.avoid(s.position)] or structures
            return min(structures, key=lambda s: s.position.distance_to(origin)).position
        # Nothing known left: hunt. Go to the base location we have not looked at for the longest.
        return bot.scouting.stalest_location(origin)

    # --------------------------------------------------------------- vision --
    def vision_room(self) -> int:
        """How many more units may leave the army to watch the map."""
        away = sum(r in VISION_ROLES for r in self.detached.values())
        return max(2, int(config.MAX_VISION_SHARE * self.units().amount)) - away

    def _vision_duty(self, everyone_home: bool) -> None:
        """Use a few units proactively: hold the watchtowers and poke the enemy natural for information."""
        bot = self.bot
        if bot.time < 4 * 60 or everyone_home:
            # Under real attack everyone fights.
            if everyone_home:
                for tag in [t for t, r in self.detached.items() if r in VISION_ROLES | {"hunt"}]:
                    self.send_home(tag)
                self._tower_of.clear()
            return
        push = bot.scouting.incoming() is not None     # the pickets just came home for it: don't send others out instead
        units = self.units()
        enemies = self.enemy_fighters()

        # Watchtowers: the two closest to our front, one cheap unit each.
        rally = self.rally_point()
        towers = bot.watchtowers.sorted_by_distance_to(rally)[:2] if bot.watchtowers else []
        held = set(self._tower_of.values())
        for tower in towers:
            cell = tower.position.rounded
            if cell in held or bot.time < self._tower_cooldown.get(cell, 0):
                continue
            free = units.tags_not_in(self.detached).of_type({U.ZEALOT, U.STALKER})
            if free.amount < 6 or self.vision_room() <= 0 or push:
                break
            pick = (free.of_type(U.ZEALOT) or free).closest_to(tower)
            self.detached[pick.tag] = "tower"
            self._tower_of[pick.tag] = cell
        for tag, cell in list(self._tower_of.items()):
            u = units.find_by_tag(tag)
            tower = next((t for t in bot.watchtowers if t.position.rounded == cell), None)
            if u is None or tower is None:
                self._tower_of.pop(tag, None)
                self.detached.pop(tag, None)
                continue
            danger = enemies.closer_than(9, u)
            if danger and self.value(danger) > self.value([u]) * 1.5:
                # Outnumbered: give the tower up, rejoin the army, try again later.
                self._tower_of.pop(tag)
                self._tower_cooldown[cell] = bot.time + config.LOOKOUT_COOL_OFF
                self.send_home(tag)
                continue
            spot = tower.position.towards(rally, 1.5)
            if u.distance_to(spot) > 1.5:
                u.move(spot)

        # Poke: two stalkers run to the front of the enemy natural, look, and come back.
        pokers = [t for t, r in self.detached.items() if r == "poke"]
        if pokers:
            done = push or bot.time - self._poke_started > 40
            for tag in pokers:
                u = units.find_by_tag(tag)
                if u is None:
                    continue
                near = enemies.closer_than(10, u)
                hurt = u.shield < u.shield_max * 0.5
                if done or hurt or near.amount >= 3:
                    self.send_home(tag)
                    continue
                enat = bot.scouting.enemy_natural() or bot.scouting.enemy_main_guess
                look = enat.towards(rally, 12)
                if near and not loaded(u):
                    u.move(u.position.towards(near.closest_to(u).position, -3))
                elif near:
                    u.attack(min(near, key=lambda e: e.health + e.shield))
                else:
                    u.move(look)
            return
        # Rovers do this job continuously once they are out.
        if (self.mode is Mode.DEFEND and not self.in_combat and bot.time >= self._next_poke and not push
                and not self.rovers.side and self.vision_room() >= 2):
            stalkers = units.tags_not_in(self.detached).of_type(U.STALKER)
            if stalkers.amount >= 6:
                for u in stalkers.sorted_by_distance_to(bot.scouting.enemy_main_guess)[:2]:
                    self.detached[u.tag] = "poke"
                self._poke_started = bot.time
                self._next_poke = bot.time + 75
                log.info("[%s] poking the enemy natural for information", bot.time_formatted)

    def _few_against_a_push(self) -> bool:
        """Their army is on its way and ours is small: every lookout comes home now, not when the fight has begun."""
        return config.WATCH_LINE and self.units().amount < config.FEW_UNITS and self.bot.scouting.incoming() is not None

    # -------------------------------------------------------------- pickets --
    def picket_spots(self) -> list[Point2]:
        """Places one stalker each should watch, the most important first: the road their army takes from where we saw it, the ways to
        our bases as a whole (bot/lookouts.py), our next expansion, the base after next."""
        bot = self.bot
        enemy_main = bot.scouting.enemy_main_guess
        rally = self.rally_point()
        known = [s.position for s in bot.scouting.structures.values()]
        free = [
            loc for loc in bot.expansion_locations_list
            if not bot.townhalls.closer_than(4, loc)
            and not any(p.distance_to(loc) < 8 for p in known)
            and loc.distance_to(bot.start_location) < loc.distance_to(enemy_main)
        ]
        free.sort(key=lambda loc: loc.distance_to(bot.start_location))
        future = [loc.towards(enemy_main, PICKET_OFFSET) for loc in free[:2]]
        roads = self._road_spots(rally)
        # Their army in the middle of the map is seconds away, a base we don't have yet can wait.
        order = [*roads, *future] if self.posts.their_place is not None else [*future[:1], *roads, *future[1:]]
        if config.WATCH_LINE:
            few = self.units().amount < config.FEW_UNITS
            line = self.watch.places(2 if few else 3)
            if few:     # everybody has to be back before their army is here
                future = [p for p in future if self.watch.walk(p) <= config.WATCH_DISTANCES[-1]]
            order = [*(roads if self.posts.their_place is not None else ()), *line, *future]
        spots: list[Point2] = []
        for spot in order:
            if not any(spot.distance_to(p) < 10 for p in spots):
                spots.append(spot)
        return spots[: config.MAX_PICKETS]

    def _road_spots(self, rally: Point2) -> list[Point2]:
        """On the road their army takes to each army post.

        From where we last saw it: a push of 70 units once walked the last 40 cells between three of our lookouts, who watched the
        road from the enemy main, and we saw it 3 cells before it hit us. Nobody knows where it is: the road from their main, further
        out once the army can spare the unit.
        """
        posts, out, wait = self.posts, [], self.posts.middle or rally
        for post in posts.posts or config.BOTH_ROADS and posts.both or [wait]:
            road = posts.road(post)
            if posts.their_place is not None:
                walk = 0 if posts.posts else round(post.distance_to(wait))      # what our army needs to get there
                k = min(config.ROAD_PICKET + walk, len(road) - 1 - config.ROAD_PICKET_OFF)
                if k < config.ROAD_PICKET_LEAST:
                    continue        # so close that the army sees them itself
            else:
                k = int((0.5 if self.units().amount >= 16 else 0.35) * (len(road) - 1))
            if road:
                out.append(Point2(road[k]))
        return out

    def _release_pickets(self) -> None:
        for tag in [t for t, r in self.detached.items() if r == "picket"]:
            self._picket_spot.pop(tag, None)
            self.send_home(tag)

    def send_home(self, tag: int) -> None:
        """A lookout gives up its place. It stays out of the army until it is back: the army's order used to replace its
        escape in the same step, so it turned round and fought alone, and the army left its formation for that fight."""
        self.detached[tag] = "homeward"
        self._homeward[tag] = self.bot.time + config.HOMEWARD_SECONDS

    def _walk_home(self) -> None:
        if not self._homeward:
            return
        units, enemies, home = self.units(), self.enemy_fighters(), self.rally_point()
        army = units.tags_not_in(self.detached)
        for tag, until in list(self._homeward.items()):
            u = units.find_by_tag(tag)
            if u is None or self.detached.get(tag) != "homeward":
                del self._homeward[tag]
                continue
            if self.bot.time > until or u.distance_to(home) < 12 or army and army.closest_distance_to(u) < 6:
                del self._homeward[tag], self.detached[tag]
                continue
            danger = enemies.closer_than(11, u)
            if danger:
                self.rovers.leave(u, danger)
            else:
                u.move(home)

    def _pickets(self, everyone_home: bool) -> None:
        """Spread a few stalkers out as eyes. They leave their spot when outnumbered and rejoin the army."""
        bot = self.bot
        if bot.time < config.PICKETS_FROM or self.mode is Mode.ATTACK or everyone_home:
            self._release_pickets()
            return
        push = bot.scouting.incoming_army()
        if push is not None and (not config.EYES_STAY or push.value >= config.EYES_STAY_UNTIL * bot.scouting.army_seen()):
            # A push is coming, and it is most of what they have: everyone home.
            if any(r == "picket" for r in self.detached.values()):
                log.info("[%s] intel: enemy army closing in, pickets back to the army", bot.time_formatted)
            self._release_pickets()
            return
        units = self.units()
        enemies = self.enemy_fighters()
        self._post_pickets(units)
        for tag, spot in list(self._picket_spot.items()):
            u = units.find_by_tag(tag)
            danger = enemies.closer_than(11, u)
            if danger and self.value(danger) > config.PICKET_FLEE_RATIO * self.value([u]):
                self._picket_cooldown[_key(spot)] = bot.time + config.LOOKOUT_COOL_OFF
                self._picket_spot.pop(tag, None)
                self.send_home(tag)
                continue
            in_range = danger.filter(lambda e: u.target_in_range(e))
            if in_range and loaded(u):
                u.attack(min(in_range, key=lambda e: e.health + e.shield))
            elif danger and not loaded(u) and danger.closest_to(u).ground_range < u.ground_range:
                u.move(u.position.towards(danger.closest_to(u).position, -2))
            elif u.distance_to(spot) > 2 and not danger:
                u.move(spot)

    def _post_pickets(self, units: Units) -> None:
        """Who stands where. The first places come first: a place that moved a few cells takes its lookout along, and one that is not
        among the first any more gives its lookout to one that is.

        Both used to end with nobody on the road: at 5:00 its place moved by 6 cells, the lookout went back to the army, and
        a unit for a watchtower took the last free seat (lost ladder game against Minomega)."""
        now, on = self.bot.time, self._picket_spot
        for tag in [t for t in on if self.detached.get(t) != "picket" or units.find_by_tag(t) is None]:
            del on[tag]
        home = units.tags_not_in(self.detached)
        free = home.of_type(U.STALKER)
        room = max(0, min(self.vision_room(), home.amount - config.PICKET_MIN_ARMY, free.amount))
        hot = [Point2(p) for p, until in self._picket_cooldown.items() if now < until]
        spots = [s for s in self.picket_spots() if not any(s.distance_to(p) < 6 for p in hot)][: len(on) + room]
        idle, open_spots = dict(on), []
        for spot in spots:
            tag = next((t for t, place in idle.items() if place.distance_to(spot) < 6), None)
            if tag is None:
                open_spots.append(spot)
            else:
                del idle[tag]
        for spot in open_spots:
            if idle:
                tag = min(idle, key=lambda t: idle[t].distance_to(spot))
                del idle[tag]
            elif room > 0:
                pick = free.closest_to(spot)
                free, room, tag = free.tags_not_in({pick.tag}), room - 1, pick.tag
                self.detached[tag] = "picket"
            else:
                break
            on[tag] = spot
        for tag in idle:        # nobody needs these places any more (base taken)
            del on[tag], self.detached[tag]

    def on_watch(self, tag: int) -> bool:
        """Is this the lookout on one of the ways to our bases, whom nobody should take away?"""
        spot = self._picket_spot.get(tag)
        return config.WATCH_LINE and spot is not None and any(spot.distance_to(p) < 6 for n in (2, 3) for p in self.watch.places(n))

    # ------------------------------------------------------------ formation --
    def formation_slots(self, center: Point2, facing: Point2, counts: list[int]) -> list[list[Point2]]:
        """Rows of slots across the line to the enemy. counts: units per group, front group first.

        Each group fills rows of up to 8, spaced config.FORMATION_SPACING apart, so one tank shot,
        baneling or storm hits two units instead of ten.
        """
        return formation_slots(center, facing, counts, config.FORMATION_SPACING)

    def stay(self, army: Units, where: Point2, facing: Point2 | None = None, group: int = -1, tethered: bool = False) -> None:
        """Hold the position while squads deal with raids elsewhere. Whoever has an enemy near fights it.

        tethered: but follows it only as far as _reach()."""
        fighters = self.enemy_fighters()
        if any(fighters.closer_than(12, u) for u in army):
            self._micro(army, where, where, name=f"half {group + 1}" if group >= 0 else "army", tether=where if tethered else None)
        else:
            self._formation(army, where, facing, group)

    def _formation(self, army: Units, center: Point2, facing: Point2 | None = None, group: int = -1) -> None:
        """group: which half this is, so both halves get their orders."""
        bot = self.bot
        if bot.time - self._formation_at.get(group, -99.0) < 1.0:
            return
        self._formation_at[group] = bot.time
        front = army.of_type({U.ZEALOT, U.IMMORTAL, U.ARCHON})
        mid = army.of_type(U.STALKER)
        back = army.of_type({U.SENTRY, U.COLOSSUS, U.HIGHTEMPLAR, U.DISRUPTOR} | AIR_TYPES)
        opening = bot.early.opening(center)
        if opening is not None:
            spots = bot.early.hold_slots(opening, {"front": front.amount, "mid": mid.amount, "back": back.amount})
            for name, group in (("front", front), ("mid", mid), ("back", back)):
                free = Units(group, bot)
                for slot in spots.get(name, []):
                    u = free.closest_to(slot)
                    free = free.tags_not_in({u.tag})
                    if u.distance_to(slot) > 1.2:
                        u.move(slot)
                for u in free:  # more units than spots: stay close
                    if u.distance_to(center) > 5:
                        u.move(center)
            return
        enemy = config.FACE_THE_ROAD and self.posts.facing_to(center) or facing or bot.scouting.enemy_main_guess
        groups = [g for g in (front, mid, back) if g]
        slots = self.formation_slots(center, enemy, [g.amount for g in groups])
        for group, group_slots in zip(groups, slots):
            for u, slot in zip(group, closest_places([u.position for u in group], group_slots)):
                if not bot.in_pathing_grid(slot):
                    slot = center
                if u.distance_to(slot) > 1.2:
                    u.move(slot)

    # ---------------------------------------------------------------- micro --
    def attacking(self) -> bool:
        return self.mode is Mode.ATTACK

    def _micro(self, army: Units, target: Point2, rally: Point2, away: bool = False, name: str = "army",
               pull_back: bool = False, cliff: Plan | None = None, tether: Point2 | None = None, wait: set[int] | None = None) -> None:
        """away: a strike group out on the map. The stance and leash of the home defence don't apply to it.
        name: which group this is, for bot/judge.py. pull_back: this fight is not worth it, everyone leaves.
        cliff: their army is on the other side of one (bot/cliffs.py). tether: the place where we wait. Enemies further than
        _reach() from it are only shot at, not followed. wait: tags of those who stand still until the others
        have caught up (bot/march.py), unless somebody is near to fight."""
        bot = self.bot
        enemies = self._without_onlookers(self.enemy_fighters())
        blink = bot.already_pending_upgrade(Up.BLINKTECH) == 1
        idle_home = target == rally and not self.in_combat and not away
        if idle_home:
            self._formation(army, rally)
            return
        reach = self._reach()
        if tether is not None and target == rally and (bot.pvt is not None or self.judge.on) and not any(
                e.distance_to(tether) < reach or u.target_in_range(e) for u in army for e in enemies.closer_than(12, u)):
            self._formation(army, rally, group=HALVES.get(name, -1))     # in rows until they are here: on the way to the same point everybody would stand in a heap
            return
        defending = self.mode is Mode.DEFEND and self.strongpoint is not None and not away
        if defending and self.stance is Stance.FALL_BACK:
            self._fall_back(army, enemies, rally, blink)
            return
        # Holding, or winning only because of the batteries: don't chase out of their reach.
        leash = None
        if defending:
            leash = self.strongpoint if self.stance is Stance.HOLD else self._leash
        if leash is not None and self.stance is Stance.HOLD and not enemies.closer_than(config.STRONGPOINT_REACH + 3, leash):
            self._formation(army, leash)
            return
        hidden = [e for e in enemies if not e.can_be_attacked]
        if hidden:
            enemies = enemies.tags_not_in({e.tag for e in hidden})
            army = army.filter(lambda u: not self._keep_away(u, hidden, enemies))
        if tether is not None and target == tether and self._brace(name, army, enemies, tether, blink):
            return
        if name == "army" and not away and self.mode is Mode.DEFEND and cliff is None and self.skirmish.on():
            others = self.skirmish.order(army, enemies, tether or rally, blink)
            if others is not None:
                army, target, tether = others, self.skirmish.spot, None
                if not army:
                    return
        attacking = name == "strike" or name == "army" and self.mode is Mode.ATTACK
        lures = self.march.lures(name, army, enemies) if attacking else {}
        behind = cliff.behind if cliff is not None else frozenset()
        self.engage.plan(army, enemies.tags_not_in(behind) if behind else enemies, target, blink and leash is None)
        gather = self.engage.gather
        if self.judge.on and gather is not None and self.judge.engaged(name):
            gather = None     # pulled out of a running fight to wait for the rest: 6 of 57 died in 5 s (Vesper 9:56)
        if (self.judge.on and gather is None and cliff is None
                and self.judge.closing_in(name, army, near_home=self.mode is Mode.DEFEND and not away)):
            self._close_in(army, enemies, target, rally, blink, lures=lures)
            return
        meet = self.judge.meeting_point(name, army) if self.judge.on and (away or self.mode is Mode.ATTACK) else None
        if pull_back or meet is not None:
            self._pull_back(army, enemies, target if pull_back else meet, blink)
            return
        if gather is None and cliff is None and leash is None and self._stand_and_shoot(army, enemies, target):
            self._close_in(army, enemies, target, rally, blink, follow=False, tether=tether)
            return
        marching = config.WALK_PAST and self.mode is Mode.ATTACK and not away and not self.engage.slots
        met = self._met(army, enemies) if tether is not None else None

        def control(u: Unit) -> None:
            if walks_away(bot, u, enemies, blink):
                return
            if gather is not None:
                u.move(gather)
                return
            near = enemies.closer_than(12, u)
            if lures:
                near = near.filter(lambda e: minds(u, e, lures))
            if wait and u.tag in wait and not near:
                u.hold_position()
                return
            if (away or self.mode is Mode.ATTACK) and self._storm(u, near, close_in=False):
                return
            if leash is not None:
                near = near.filter(lambda e: e.distance_to(leash) < config.STRONGPOINT_REACH or u.target_in_range(e))
            if tether is not None:
                near = near.filter(lambda e: e.distance_to(tether) < reach or u.target_in_range(e))
            if cliff is not None and u.type_id != U.HIGHTEMPLAR:
                near = near.filter(lambda e: e.tag not in behind or u.target_in_range(e))
                if cliff.hold and not near:
                    if u.distance_to(target) > config.CLIFF_ROOM:
                        u.move(target)
                    return
            if marching and not near and u.type_id in WALKERS and self.march.passes(u, target):
                u.move(target)
            elif u.type_id == U.STALKER:
                self._stalker(u, near, target, rally, blink)
            elif u.type_id == U.ZEALOT:
                ground = near.filter(lambda e: not e.is_flying)
                if met is not None:
                    ground = ground.filter(lambda e: e.tag in met or e.distance_to(u) < config.PVP_ZEALOT_REACH)
                if away and self.chase.on:
                    self.chase.order(u, ground, target)
                elif ground:
                    u.attack(ground.closest_to(u))
                else:
                    u.attack(target)
            elif u.type_id == U.SENTRY:
                self._sentry(u, army, near, target)
            elif u.type_id == U.HIGHTEMPLAR:
                bot.templar.templar(u, army, near, target)
            elif u.type_id == U.DISRUPTOR:
                bot.nova.walk(u, army, enemies.closer_than(config.NOVA_SEES, u), target)
            elif u.type_id == U.ARCHON:
                # Splash, tanky, short range: walks at whatever is closest, air included.
                u.attack(self._makers_first(near).closest_to(u) if near else target)
            elif u.type_id in AIR_TYPES:
                bot.air.fight(u, army, near, target)
            else:
                self._robo_unit(u, near, target)

        self._each(army, control, target)

    def _met(self, army: Units, enemies: Units) -> set[int] | None:
        """While everybody waits for a bigger army: the enemies that Zealots go for. Those that two of our shooters reach. None: everybody.

        In a practice game five Zealots ran at 26 enemies at once, 12 cells in front of 23 of ours that waited. They were dead before
        the others had fired."""
        if not config.PVP_ZEALOTS_WAIT:
            return None
        guns = xy(army.filter(lambda u: u.ground_range > 2))
        foes = xy(enemies)
        if not len(guns) or not len(foes):
            return set()
        close = np.hypot(guns[:, None, 0] - foes[None, :, 0], guns[:, None, 1] - foes[None, :, 1]) < config.PVP_ZEALOTS_WAIT
        return {e.tag for e, n in zip(enemies, close.sum(axis=0)) if n >= 2}

    def _stand_and_shoot(self, army: Units, enemies: Units, target: Point2) -> bool:
        """Against Protoss, before bot/judge.py decides (6:30): do enough of ours stand in front to hold their zealots?

        Only when we were sent to where they are, or they come to where we wait. A probe or a flyer that looks at us is no fight."""
        if not config.PVP_STAND or self.bot.pvp is None or self.judge.on or not army:
            return False
        enemies = enemies.filter(lambda e: not e.is_flying and e.type_id not in WORKERS)
        if not enemies or enemies.closest_distance_to(target) > config.PVP_STAND_REACH:
            return False
        ours, theirs = xy(army), xy(enemies)
        close = np.hypot(ours[:, None, 0] - theirs[None, :, 0], ours[:, None, 1] - theirs[None, :, 1]) < config.PVP_STAND_REACH
        return pvp.stand(Counter(u.type_id for u, near in zip(army, close.any(axis=1)) if near),
                         Counter(e.type_id for e, near in zip(enemies, close.any(axis=0)) if near))

    def _pull_back(self, army: Units, enemies: Units, point: Point2, blink: bool) -> None:
        """Everyone leaves together. Before, only stalkers and sentries did: zealots, immortals and archons attacked
        whatever was near and died alone. A shot that is ready is still fired, it costs almost no time."""
        worth = self._makers_first(enemies)     # Interceptors are always in range
        for u in army:
            in_range = None if not loaded(u) else reached(self.bot, u, worth) if u.type_id == U.COLOSSUS else worth.filter(
                lambda e, u=u: u.target_in_range(e))
            if u.distance_to(point) < 5 or in_range and u.ground_range > 2:
                if in_range:
                    if u.type_id == U.STALKER:
                        u.attack(self._stalker_target(u, in_range))
                    elif u.type_id == U.COLOSSUS and config.LANCE_CONTROL:
                        u.attack(best_line(self.bot, u, in_range, enemies.closer_than(12, u)))
                    else:
                        u.attack(min(in_range, key=lambda e: e.health + e.shield))
                elif u.distance_to(point) >= 5:
                    u.move(point)
                continue
            if blink and u.type_id == U.STALKER and self.blink_ready(u) and (
                    u.shield <= 0.3 * u.shield_max and enemies.closer_than(7, u)):
                # Only the hurt ones: everybody blinking away at once came out no better in 25 staged retreats.
                spot = u.position.towards(point, min(config.BLINK_RANGE, u.distance_to(point)))
                if self.bot.in_pathing_grid(spot):
                    u(AbilityId.EFFECT_BLINK_STALKER, spot)
                    self._blink_ready[u.tag] = self.bot.time + config.BLINK_COOLDOWN
                    continue
            u.move(point)

    def _close_in(self, army: Units, enemies: Units, target: Point2, rally: Point2, blink: bool, follow: bool = True,
                  tether: Point2 | None = None, lures: dict[int, set[int]] | None = None) -> None:
        """We are clearly stronger (bot/judge.py): everyone gets in range and stays there.

        Stepping back while reloading keeps most of a big army out of range of the few that outrange it.
        follow: also go for those we don't have near, wherever they are. tether: as in _micro. lures: enemies that only a few
        go for (bot/march.py).
        """
        lures = lures or {}
        known = self.judge.targets(army, without=lures) if follow else []
        self.engage.dive(army, enemies, blink)
        met = self._met(army, enemies) if tether is not None else None

        def control(u: Unit) -> None:
            if walks_away(self.bot, u, enemies, blink):
                return
            near, close_in = enemies.closer_than(12, u), True
            if lures:
                near = near.filter(lambda e: minds(u, e, lures))
            if tether is not None and near:
                close_in = near.closest_distance_to(tether) < self._reach()
                near = near.filter(lambda e: e.distance_to(tether) < self._reach() or u.target_in_range(e))
            if self._storm(u, near, close_in=True):
                return
            goal = min(known, key=lambda p: p.distance_to(u.position)) if known and not near else target
            if config.WALK_PAST and not near and u.type_id in WALKERS and self.march.passes(u, goal):
                u.move(goal)
            elif u.type_id == U.STALKER:
                self._stalker(u, near, goal, rally, blink, close_in=close_in)
            elif u.type_id == U.SENTRY:
                self._sentry(u, army, near, goal)
            elif u.type_id == U.HIGHTEMPLAR:
                self.bot.templar.templar(u, army, near, goal)
            elif u.type_id == U.DISRUPTOR:
                self.bot.nova.walk(u, army, enemies.closer_than(config.NOVA_SEES, u), goal)
            elif u.type_id == U.ZEALOT:
                ground = near.filter(lambda e: not e.is_flying)
                if met is not None:
                    ground = ground.filter(lambda e: e.tag in met or e.distance_to(u) < config.PVP_ZEALOT_REACH)
                u.attack(ground.closest_to(u) if ground else goal)
            elif u.type_id == U.ARCHON:
                u.attack(self._makers_first(near).closest_to(u) if near else goal)
            elif u.type_id in AIR_TYPES:
                self.bot.air.fight(u, army, near, goal)
            else:
                self._robo_unit(u, near, goal, close_in=True)

        self._each(army, control, target)

    def _keep_away(self, u: Unit, hidden: list[Unit], seen: Units) -> bool:
        """Walk out of reach of enemies we can't shoot, unless the ones we can shoot do most of the damage here.

        Orders to attack them are refused, so units used to stand idle beside a Dark Templar until they were dead
        (6 stalkers: no shot fired, 309 health lost in 12 s).
        """
        danger = [e for e in hidden if _can_hit(e, u, config.HIDDEN_MARGIN)]
        if not danger or sum(self._dps(e, u) for e in seen.closer_than(10, u)) > sum(self._dps(e, u) for e in danger):
            return False
        spot = self._way_out(u, danger, 4.0)
        if spot is None:
            return False
        u.move(spot)
        return True

    def _fall_back(self, army: Units, enemies: Units, point: Point2, blink: bool) -> None:
        """Everyone leaves together, without stopping to shoot. Units already at the strongpoint cover the rest."""
        for u in army:
            if u.distance_to(point) < 5:
                in_range = enemies.filter(lambda e: u.target_in_range(e))
                if in_range:
                    u.attack(min(in_range, key=lambda e: e.health + e.shield))
                continue
            chased = enemies.closer_than(7, u)
            if blink and chased and u.type_id == U.STALKER and self.bot.time >= self._blink_ready.get(u.tag, 0):
                u(AbilityId.EFFECT_BLINK_STALKER, u.position.towards(point, 8))
                self._blink_ready[u.tag] = self.bot.time + config.BLINK_COOLDOWN
                continue
            u.move(point)

    def guard_attack(self, u: Unit, intruders: Units, home: Point2 | None = None) -> None:
        """A lone mineral line guard against a reaper, oracle or drop: press forward instead of kiting back.

        Stepping back between shots, the army habit, let staged reapers trade with the probes and leave alive.
        """
        if u.shield <= 0.25 * u.shield_max:
            blink = self.bot.already_pending_upgrade(Up.BLINKTECH) == 1
            self._stalker(u, intruders.closer_than(12, u), intruders.closest_to(u).position, home or self.bot.early.spot, blink)
            return
        intruders = self._makers_first(intruders)
        in_range = intruders.filter(lambda e: u.target_in_range(e))
        if loaded(u):
            u.attack(min(in_range, key=lambda e: e.health + e.shield) if in_range else intruders.closest_to(u))
        else:
            u.move(intruders.closest_to(u).position)

    def _robo_unit(self, u: Unit, near: Units, target: Point2, close_in: bool = False) -> None:
        """Immortals and colossi: shoot what is in range, otherwise move with the army. close_in: Immortals walk on while they reload."""
        if u.type_id == U.COLOSSUS and config.LANCE_CONTROL:
            colossus(self.bot, u, near, target)
            return
        ground = near.filter(lambda e: not e.is_flying)
        in_range = ground.filter(lambda e: u.target_in_range(e))
        if in_range and loaded(u):
            if u.type_id == U.IMMORTAL:
                # Armored targets first: that is what immortals are for.
                u.attack(self._stalker_target(u, in_range.filter(lambda e: e.is_armored) or in_range))
            else:
                u.attack(min(in_range, key=lambda e: e.health + e.shield))
        elif ground:
            closest = ground.closest_to(u)
            if (close_in and in_range and config.IMMORTALS_CLOSE_IN
                    and u.distance_to(closest) - u.radius - closest.radius > config.CLOSE_IN_GAP):
                u.move(closest.position)    # make room for the ones behind
            else:
                u.attack(closest)
        else:
            u.attack(target)

    def _to_battery(self, u: Unit, near: Units) -> bool:
        """Defending: a unit with its shields gone steps back next to a battery that has energy."""
        if self.mode is not Mode.DEFEND or u.shield > 0.15 * u.shield_max or loaded(u) and near.filter(
                lambda e: u.target_in_range(e)):
            return False
        spot = self.battery_point(u.position, max_distance=10)
        if spot is None or u.distance_to(spot) < 3.5:
            return False
        u.move(spot.towards(u.position, 2))
        return True

    def _stalker(self, u: Unit, near: Units, target: Point2, rally: Point2, blink: bool,
                 close_in: bool = False) -> None:
        bot = self.bot
        blink_ready = blink and self.blink_ready(u)
        hurt = (u.shield <= u.shield_max * config.STALKER_BLINK_SHIELD_FRACTION
                and u.health <= u.health_max * config.STALKER_BLINK_HP_FRACTION)
        if hurt and blink_ready and near.filter(lambda e: _can_hit(e, u, 1.5)):
            spot = self._blink_escape(u, near)
            if spot is not None:
                u(AbilityId.EFFECT_BLINK_STALKER, spot)
                self._blink_ready[u.tag] = bot.time + config.BLINK_COOLDOWN
                return
        prey = self.bot.enemy_units.find_by_tag(self.engage.dives.get(u.tag, 0))
        if prey is not None:
            spot = self.engage.dive_spot(u, prey)
            if spot is not None:
                u(AbilityId.EFFECT_BLINK_STALKER, spot)
                u.attack(prey, queue=True)
                self._blink_ready[u.tag] = bot.time + config.BLINK_COOLDOWN
                self.engage.dive_count += 1
                return
        if self._to_battery(u, near):
            return
        in_range = near.filter(lambda e: u.target_in_range(e))
        if config.MAKERS_FIRST and self._at_the_maker(u, near, in_range):
            return
        if in_range and loaded(u):
            u.attack(self._stalker_target(u, in_range))
            return
        if close_in and (in_range or near.exclude_type(TRANSPORTS)):       # don't follow a Medivac around: it flies over cliffs
            closest = (in_range or near.exclude_type(TRANSPORTS)).closest_to(u)
            if in_range and not loaded(u) and u.distance_to(closest) - u.radius - closest.radius > config.CLOSE_IN_GAP:
                u.move(closest.position)    # make room for the ones behind
            elif not in_range:
                u.attack(closest.position)
            else:
                u.attack(self._stalker_target(u, in_range))
            return
        # Walking away from a probe only gives it time to run or mine.
        soldiers = near.exclude_type(WORKERS) if config.STAND_BY_WORKERS else near
        soldiers = soldiers.exclude_type(TRANSPORTS)
        if config.MAKERS_FIRST:
            soldiers = soldiers.filter(lambda e: e.type_id not in MADE)     # nobody gets away from Interceptors
        if soldiers and not loaded(u):
            closest = soldiers.closest_to(u)
            # Step back from units that are shorter-ranged than us; otherwise hold ground.
            their_range = closest.ground_range if not u.is_flying else closest.air_range
            if their_range < u.ground_range:
                u.move(u.position.towards(closest.position, -2))
                return
        slot = self.engage.slots.get(u.tag)
        if slot is not None and not in_range and (self.engage.forming or u.distance_to(slot) > 1.5):
            u.move(slot)
            return
        if config.WIDE_FRONT and soldiers and bot.macro.enemy_race() is Race.Terran:
            # The same target for everybody is a column: 35 units ran at one marine, and 50 of theirs shot at the first few.
            u.attack(soldiers.closest_to(u).position)
            return
        u.attack(target)

    def _storm(self, u: Unit, near: Units, close_in: bool) -> bool:
        """Orders for a unit that has only a Planetary Fortress, bunkers, cannons or spines (and workers) in front of it.

        With an attack order the first ones stopped at the edge of their range and shut the others out: 8 of 32 shot at a
        Planetary Fortress. They step closer while they reload. And ten SCVs repair one faster than 20 stalkers shoot it
        down, but each of them dies from three or four shots."""
        if not config.FORTS or u.type_id not in STORMERS or any(e.type_id not in WORKERS for e in near):
            return False
        forts = [s for s in self.forts() if s.distance_to(u) < config.FORT_REACH + s.radius]
        if not forts:
            return False
        fort = min(forts, key=lambda s: s.distance_to(u))
        crew = near.filter(lambda e: any(e.distance_to(s) < s.radius + 2 for s in forts))
        hits = crew.filter(lambda e: u.target_in_range(e)) if u.type_id is not U.IMMORTAL else crew[:0]
        if hits and loaded(u):
            u.attack(self._stalker_target(u, hits))
        elif crew and u.ground_range < 4:
            u.attack(min(crew, key=lambda e: e.distance_to(u)))
        elif close_in and not loaded(u) and u.distance_to(fort) - u.radius - fort.radius > config.FORT_GAP:
            u.move(fort.position)       # make room for the ones behind
        else:
            u.attack(fort)
        return True

    def _makers_first(self, near: Units) -> Units:
        """Without the Interceptors and Broodlings, if a Carrier or Brood Lord is near."""
        if not config.MAKERS_FIRST or not near.of_type(MAKERS):
            return near
        return near.filter(lambda e: e.type_id not in MADE)

    def _at_the_maker(self, u: Unit, near: Units, in_range: Units) -> bool:
        """Carriers and Brood Lords fight with what they make, and there is always more of it. True when u goes for the maker.

        Also past what stands in front of it: with one Carrier among 18 stalkers and 4 immortals that cost a quarter of
        shooting what is in range first."""
        makers = near.of_type(MAKERS)
        if not makers:
            return False
        reached = in_range.of_type(MAKERS)
        maker = min(makers, key=u.distance_to)
        if reached and loaded(u):
            u.attack(self._stalker_target(u, reached))
        elif reached and u.distance_to(maker) - u.radius - maker.radius > config.CLOSE_IN_GAP:
            u.move(maker.position)      # room for the ones behind
        elif reached or self._gets_near(u, maker):
            u.attack(maker)
        else:
            return False
        return True

    def _gets_near(self, u: Unit, ship: Unit) -> bool:
        """Is there ground at u's height from which it can shoot the ship? One behind a cliff would keep it running around."""
        bot, height = self.bot, self.bot.get_terrain_z_height(u.position)
        for step in (0.0, 2.0, 4.0):    # a building may stand on one of the spots
            p = ship.position.towards(u.position, u.air_range + u.radius + ship.radius - step)
            if bot.in_map_bounds(p) and bot.in_pathing_grid(p) and abs(bot.get_terrain_z_height(p) - height) < 1.0:
                return True
        return False

    def blink_ready(self, u: Unit) -> bool:
        return self.bot.time >= self._blink_ready.get(u.tag, 0)

    def _blink_escape(self, u: Unit, near: Units) -> Point2 | None:
        """Where a hurt stalker blinks to: walkable ground, as far from everything that can shoot it as possible.

        Straight away from the closest enemy is often a cliff edge, a wall or another enemy group; the game
        then refuses the blink or it lands in more fire.
        """
        return self._way_out(u, near, config.BLINK_RANGE)

    def _way_out(self, u: Unit, danger: Units | list[Unit], distance: float) -> Point2 | None:
        """The walkable spot this far from the unit that is furthest from all of `danger`."""
        bot = self.bot
        spots = []
        for i in range(12):
            angle = 2 * math.pi * i / 12
            p = u.position.offset((distance * math.cos(angle), distance * math.sin(angle)))
            if bot.in_map_bounds(p) and bot.in_pathing_grid(p):
                spots.append(p)
        if not spots:
            return None
        return max(spots, key=lambda p: min(e.distance_to(p) for e in danger))

    def _stalker_target(self, u: Unit, in_range: Units) -> Unit:
        """The enemy that costs us the most per shot it takes to kill, among those the shots on their way won't kill.

        Without the second half 20 stalkers all shoot the same marine and 18 shots are wasted.
        """
        now = self.bot.time
        # Keep the target until the shot is out: switching during the wind-up cancels the attack.
        tag, until = self._stalker_aim.get(u.tag, (0, -99.0))
        aimed = in_range.find_by_tag(tag)
        if aimed is not None and now < until:
            return aimed
        in_range = in_range.of_type(DIVE_TARGETS) or in_range
        alive = in_range.filter(lambda e: self._damage_on_its_way(e) < e.health + e.shield)
        if config.FOCUS_THREAT:
            pick = max(alive or in_range, key=lambda e: self._worth_shooting(u, e))
        else:
            pick = min(alive or in_range, key=lambda e: e.health + e.shield - self._damage_on_its_way(e))
        ready = now + u.weapon_cooldown / 22.4
        lands = ready + config.SHOT_SECONDS + config.SHOT_SECONDS_PER_CELL * u.distance_to(pick)
        self._shots.setdefault(pick.tag, []).append((lands, self._shot(u, pick)))
        self._stalker_aim[u.tag] = (pick.tag, ready + config.STALKER_AIM_SECONDS)
        return pick

    def _damage_on_its_way(self, e: Unit) -> float:
        now = self.bot.time
        if self._shots_at != now:
            self._shots_at = now
            self._shots = {tag: left for tag, shots in self._shots.items() if (left := [s for s in shots if s[0] > now])}
        return sum(damage for _, damage in self._shots.get(e.tag, ()))

    def _worth_shooting(self, u: Unit, e: Unit) -> float:
        """Damage per second we stop taking, per shot it costs to kill it."""
        left = e.health + e.shield - self._damage_on_its_way(e)
        shots = max(1.0, math.ceil(left / max(self._shot(u, e), 1.0)))
        return max(self._dps(e, u) if e.type_id not in TRANSPORTS else self.drops.menace(e), 1.0) / shots

    def _shot(self, u: Unit, e: Unit) -> float:
        key = (u.type_id, e.type_id, u.attack_upgrade_level, e.armor_upgrade_level, e.has_buff(BuffId.GUARDIANSHIELD))
        if key not in self._shot_cache:
            damage = u.calculate_damage_vs_target(e)[0]
            if not damage:
                return 0.0      # python-sc2 says so for a stalker that is still warping in: not to be remembered for the others
            self._shot_cache[key] = damage
        return self._shot_cache[key]

    def _sentry(self, u: Unit, army: Units, near: Units, target: Point2) -> None:
        """Behind the stalkers at all times, close enough that Guardian Shield covers them."""
        bot = self.bot
        fighters = army.exclude_type(U.SENTRY)
        if not fighters:
            home = self.rally_point()
            if u.distance_to(home) > 3:
                u.move(home)
            return
        if u.energy >= config.GUARDIAN_SHIELD_ENERGY and self._wants_shield(u, army, fighters, near):
            u(AbilityId.GUARDIANSHIELD_GUARDIANSHIELD)
            self._shield_cast_at = bot.time
            return
        # The main body: stragglers and fresh warp-ins far away must not pull the spot away from it.
        body = fighters.closer_than(12, fighters.closest_to(fighters.center))
        shooters = body.of_type(U.STALKER) or body
        toward = near.closest_to(shooters.center).position if near else target
        spot = behind(shooters.center, toward, config.SENTRY_FOLLOW_DISTANCE)
        if not bot.in_pathing_grid(spot):
            spot = shooters.center
        shooting_at_us = near.filter(lambda e: _can_hit(e, u, 0.5))
        if shooting_at_us and shooters.closest_distance_to(shooting_at_us.closest_to(u)) >= shooting_at_us.closest_to(u).distance_to(u):
            # We are the closest thing they can hit: get out from the front.
            spot = u.position.towards(shooting_at_us.closest_to(u).position, -3)
        if u.distance_to(spot) > 1:
            u.move(spot)

    def _wants_shield(self, u: Unit, army: Units, fighters: Units, near: Units) -> bool:
        """Ranged enemies are about to hit units this sentry would cover, and no other shield is up here."""
        # Interceptors have a range of 2.0 and hit twice for 5. The shield takes 2 off each hit (measured), more than off anything else.
        ranged = near.filter(lambda e: max(e.ground_range, e.air_range) > 2 or config.SHIELD_INTERCEPTORS and e.type_id == U.INTERCEPTOR)
        if ranged.amount < config.GUARDIAN_SHIELD_MIN_RANGED:
            return False
        if self.bot.time - self._shield_cast_at < 1.0:
            return False  # another sentry just cast; its buff shows up a moment later
        if any(s.has_buff(BuffId.GUARDIANSHIELD) for s in army.of_type(U.SENTRY).closer_than(5, u)):
            return False
        covered = fighters.closer_than(config.GUARDIAN_SHIELD_RADIUS, u)
        return covered.amount >= 2 and any(ranged.filter(lambda e: _can_hit(e, f, config.GUARDIAN_SHIELD_AHEAD)) for f in covered)

    def _observers(self, army: Units, target: Point2) -> None:
        self._part("observers", self._place_observers, army, target)

    def _place_observers(self, army: Units, target: Point2) -> None:
        obs = self.linewatch.eyes(self.bot.units(U.OBSERVER))
        if not obs:
            return
        rally = self.rally_point()
        enat = self.bot.scouting.enemy_natural() or self.bot.scouting.enemy_main_guess
        # 1st over the army, 2nd at home where the army isn't, 3rd halfway to the enemy natural (early warning).
        over = self.posts.posts[0] if self.posts.posts else (army.center if army else target)
        bases = self.bot.townhalls.ready
        other = bases.furthest_to(over).position.towards(enat, 4) if bases.amount > 1 else rally
        if len(self.posts.posts) > 1:
            other = self.posts.posts[1]
        spots = [over, other, rally.towards(enat, rally.distance_to(enat) * 0.55)]
        if self.strike.attacking:
            spots.insert(0 if self.strike.eyes_first() else 1, self.strike.lookout())
        # Something we can't see hits us: the closest observer goes there first.
        for spot, near in self.blind_spots():
            o = obs.closest_to(spot)
            obs.remove(o)
            if o.distance_to(spot) > near + 0.5:
                o.move(spot.towards(o.position, near))
            if not obs:
                return
        for spot in spots[:obs.amount]:
            o = obs.closest_to(spot)
            obs.remove(o)
            if o.distance_to(spot) > 3:
                o.move(spot)

    def blind_spots(self) -> list[tuple[Point2, float]]:
        """Where cloaked and burrowed enemies are close to our buildings or units: (where, how close an observer has to be), one
        for each group of them. Also those an observer shows right now: it used to turn round as soon as it had found them, and
        they were gone again."""
        bot = self.bot
        ours = self.units().filter(lambda u: self.detached.get(u.tag) in (None, "strike", "homeguard"))

        def near_us(p: Point2) -> bool:
            return (bool(bot.structures) and bot.structures.closest_distance_to(p) < config.THREAT_RADIUS
                    or bool(ours) and ours.closest_distance_to(p) < 14)

        # Lurkers stay where they are, and what guards them shoots flyers: from as far away as shows them all, over our army.
        out = [(where, max(2.0, config.BURIED_SEEN - wide)) for where, wide in bot.buried.places() if near_us(where)]
        for p in [e.position for e in self.enemy_fighters() if e.is_cloaked and e.tag not in bot.buried.spots]:
            if near_us(p) and all(o.distance_to(p) > 8 for o, _ in out):
                out.append((p, 0.0))
        return out

    # -------------------------------------------------------- worker defense --
    def _worker_defense(self, threats: Units, army: Units) -> None:
        bot = self.bot
        early = bot.time < 6 * 60
        targets = Units([], bot)
        wanted = 0
        if early and bot.townhalls:
            # Where the probes have run from the raiders (bot/probe_safety.py), nobody is sent back one by one: in a
            # replayed ladder raid nearly every probe that died after the others had left was one of those.
            th = bot.townhalls.tags_not_in(bot.economy.closed) or bot.townhalls
            # Probes only fight what has to come up to them. Against roaches, marines, stalkers... pulled probes
            # just die (lost a game to that).
            close = threats.filter(lambda e: th.closest_distance_to(e) < 10 and not e.is_flying and not self.rush.nest.covers(e.position))
            # Adepts shoot. The probes let them come to the mineral line, where they win (ProbeSafety._choose_stand): sent out
            # to the far side of the nexus, 8 of 14 died against two of them.
            guns = set() if config.PROBE_SAFETY and config.PROBES_STAND and config.PROBE_FIGHT else {U.ADEPT}
            probe_fight = close.of_type(WORKERS | {U.ZERGLING, U.ZEALOT} | guns)
            if close and probe_fight.amount == close.amount:
                wanted = self._probes_to_win(close, army.closer_than(15, close.center))
                if wanted:
                    targets = close
        stand = bot.safety.stand
        if stand is not None and (not targets or targets.tags & stand.raiders):
            # More probes than it takes to win can be cheaper: it is over sooner.
            targets, wanted = bot.enemy_units.tags_in(stand.raiders | targets.tags), max(wanted, stand.probes)
        if not targets:
            if not early or not self.rush.small_jobs():
                self._release_defenders()
            return
        swarm = stand is not None and stand.swarm          # nobody steps out: who leaves the bunch dies first
        defenders = bot.workers.tags_in(self.worker_defenders)
        if defenders.amount < wanted:
            home = None if early or stand is None else bot.townhalls.find_by_tag(stand.base)
            for w in self.rush.free_probes().tags_not_in(self.worker_defenders).sorted_by_distance_to(targets.center):
                if defenders.amount >= wanted:
                    break
                if home is not None and w.distance_to(home) > config.STAND_FROM:
                    continue                               # it works at another base
                if not swarm and self.probe_fight.in_danger(w, targets):
                    continue
                self.worker_defenders.add(w.tag)
                bot.reserved_workers.add(w.tag)
                defenders = bot.workers.tags_in(self.worker_defenders)
        for w in defenders:
            if swarm or not self.probe_fight.in_danger(w, targets):
                continue
            if config.PROBE_FIGHT:
                self.worker_defenders.discard(w.tag)
                self.probe_fight.step_out(w, targets)      # it keeps away until they are gone
            else:
                self._release(w)                           # back to mining
        self.probe_fight.attack(bot.workers.tags_in(self.worker_defenders), targets, swarm)

    def _probes_to_win(self, enemies: Units, army: Units) -> int:
        """How many probes to pull so that they and the army beat these melee units; 0 if they should keep mining.

        In a ladder game 12 zerglings killed 20 probes that kept mining, because the old rule stopped at 8 zerglings.
        Those 20 probes plus one zealot win that fight.
        """
        bot = self.bot
        probe = bot.workers.random if bot.workers else None
        if probe is None:
            return 0
        theirs = self._side(list(enemies), list(army) + [probe])
        ours = self._side(list(army), list(enemies))
        one = self._side([probe], list(enemies))
        return probes_needed(ours, Side(one.dps, probe.health_max + probe.shield_max), theirs, bot.workers.amount - 1,
                             fighting=bool(self.worker_defenders))

    def _release(self, w: Unit) -> None:
        self.worker_defenders.discard(w.tag)
        self.bot.reserved_workers.discard(w.tag)
        w.stop()

    def _release_defenders(self) -> None:
        for tag in list(self.worker_defenders):
            w = self.bot.workers.find_by_tag(tag)
            self.worker_defenders.discard(tag)
            self.bot.reserved_workers.discard(tag)
            if w is not None:
                w.stop()

    # ----------------------------------------------------------- production --
    def pending(self, t: U) -> float:
        """Units on the way, those ordered in this very step included: the game reports those only in the next one,
        and every idle gateway used to make the one sentry that was missing."""
        return self.bot.already_pending(t) + self._ordered_now.get(t, 0)

    def desired_type(self) -> U | None:
        bot = self.bot
        if bot.four_gate.chooses:
            return bot.four_gate.next_unit()
        if self.rush.lings and (bot.pvz is None or self.rush.weaker or self.rush.flood_read()):
            mix = self.rush.flood_mix   # from 4:00 only for a real flood: most Zergs show nothing but zerglings until 6:00
        elif bot.pvz is not None and not bot.scouting.read.response.rushed:
            mix = config.PVZ_MIX
        elif bot.pvt is not None and bot.time >= config.PVT_MIX_FROM:
            mix = config.PVT_MIX
        elif bot.pvp is not None and bot.pvp.mix:
            mix = bot.pvp.mix
        else:
            mix = bot.scouting.read.response.mix
        immortal_army = bot.pvp is not None and bool(bot.pvp.mix) and not bot.pvp.air
        army = self.units()
        total = army.amount + 1
        core = bool(bot.structures(U.CYBERNETICSCORE).ready)
        sentries = army.of_type(U.SENTRY).amount + self.pending(U.SENTRY)
        cap = sentry_cap(self.sentries_scheduled(), army.exclude_type(U.SENTRY).amount,
                         bot.macro.under_threat(), config.MAX_SENTRIES)
        if not config.GATHER:
            early_rush = bot.time < config.EARLY_ZEALOT_UNTIL and bot.macro.under_threat()
            spare = int(self.army_supply() // 30)
            cap = min(config.MAX_SENTRIES, max(self.sentries_scheduled(), spare if early_rush else 1 + spare))
        if bot.pvp is not None:
            cap = min(cap, config.PVP_SENTRIES)
        if self.rush.lings or self.rush.imminent or self.rush.weaker:
            cap = 0  # against proxied gateways 650 minerals lay unused at 3:00, waiting for a sentry's 100 gas
        zealots = army.of_type(U.ZEALOT).amount + self.pending(U.ZEALOT)
        early_zealot_cap = self.early_zealot_cap()
        if core and bot.vespene >= 50 and self._shooters_first() and bot.macro.leaves_a_tempest(U.STALKER):
            return U.STALKER
        if core and bot.vespene >= 100 and (bot.gate.wants_sentry(sentries) or bot.macro.two_gates.sentry_due()):
            return U.SENTRY
        if self.wants_templar():
            return U.HIGHTEMPLAR
        best, best_gap = None, -1.0
        for key, frac in mix.items():
            t = MIX_KEYS[key]
            if t != U.ZEALOT and not core:
                continue
            if t == U.SENTRY and sentries >= cap:
                continue
            if t == U.ZEALOT and early_zealot_cap is not None and zealots >= early_zealot_cap:
                continue
            have = army.of_type(t).amount + self.pending(t)
            gap = frac - have / total
            if gap > best_gap:
                best, best_gap = t, gap
        # Sentries on a schedule (1 with the core, 3 by ~6:00) so a hallucinated phoenix is always up by 7:00.
        if core and sentries < min(cap, self.sentries_scheduled()):
            best = U.SENTRY
        in_need = bot.macro.losing_early() or self.rush.imminent
        # Not enough gas: zealots keep the minerals working (only once the early cap allows them).
        zealot_ok = early_zealot_cap is None or zealots < early_zealot_cap
        floor = 100 if in_need and not self.rush.air else 300
        gas = 100 if best == U.SENTRY and config.ONLY_GAS_WAITS else 50
        if best in (U.STALKER, U.SENTRY) and bot.vespene < gas and bot.minerals > floor and zealot_ok:
            best = U.ZEALOT
        # Gas is short or held back for Blink, templar tech, an immortal or a flyer: don't let minerals pile up.
        techs = bot.midgame_tech or bot.pvp is not None or bot.pvz is not None or bot.macro.gas_for_blink
        if (techs and best in (U.STALKER, U.SENTRY) and zealot_ok
                and bot.minerals - bot.reserve_minerals > 400 and not bot.can_spend(best)):
            best = U.ZEALOT
        # The same whatever waits for gas, also before zealots are allowed freely: better than an idle gateway. Only for gas: with 364 of it
        # in the bank and 100 to 124 minerals, 11 zealots took the place of stalkers that were a second and a half away.
        idle_bank = config.PVP_HOLD_IDLE_BANK if bot.macro.holding() else config.NO_IDLE_GATES_BANK
        if (config.NO_IDLE_GATES and core and best in (U.STALKER, U.SENTRY) and bot.vespene - bot.reserve_vespene < gas
                and bot.minerals - bot.reserve_minerals >= idle_bank and not bot.can_spend(best)):
            best = U.ZEALOT
        # Gas piling up: spend it on stalkers instead of zealots. Not next to immortals: there more stalkers lose fights.
        if best == U.ZEALOT and core and bot.vespene > 400 and not immortal_army:
            best = U.STALKER
        return best

    def wants_templar(self) -> bool:
        """High Templar once the archives stand and storm is far enough along that they arrive with energy."""
        bot = self.bot
        if bot.pvp is not None:
            # Always in pairs: half an archon is no use to anyone.
            missing = self.templar_missing()
            gas, supply = (150, 2) if missing % 2 else (300, 4)
            return (missing > 0 and bool(bot.structures(U.TEMPLARARCHIVE).ready)
                    and bot.vespene - bot.reserve_vespene >= gas and bot.supply_left >= supply)
        if not bot.midgame.templar or not bot.structures(U.TEMPLARARCHIVE).ready:
            return False
        if bot.already_pending_upgrade(Up.PSISTORMTECH) < 0.5 or bot.vespene < config.SPARE_GAS:
            return False
        return self.templar_missing() > 0

    def templar_missing(self) -> int:
        army = self.units()
        have = (army.of_type(U.HIGHTEMPLAR).amount + self.bot.already_pending(U.HIGHTEMPLAR)
                + 2 * army.of_type(U.ARCHON).amount)
        if self.bot.pvp is not None:
            return max(0, int(2 * self.bot.pvp.archons - have))
        fighters = army.of_type({U.STALKER, U.ZEALOT, U.IMMORTAL}).amount
        # The core comes first.
        return max(0, int(min(config.TEMPLAR_AND_ARCHONS, fighters // config.FIGHTERS_PER_TEMPLAR) - have))

    def held_supply(self) -> int:
        """Supply below 200 that other gateway units leave free: templar, an idle robotics facility, missing probes.

        Without it stalkers filled 200 supply around 11:00, before storm was done, and 1,000-3,500 gas then sat
        in the bank with no room for a single templar.
        """
        bot = self.bot
        macro = bot.macro
        if bot.pvp is not None:     # the robotics facilities have their own share: immortal_supply()
            missing = self.templar_missing() if bot.structures(U.TEMPLARARCHIVE).ready else 0
            # The second half of an archon always fits.
            room = 2 if missing % 2 else 4 if missing and bot.vespene >= 200 else 0
            if macro.room_for_plan():
                room = max(room, 2 * min(self.templar_missing(), 2 * config.PVP_ROOM_ARCHONS))
            return macro.probe_supply() + macro.phoenix_supply() + room
        room = macro.robo_supply() + macro.probe_supply()
        if bot.pvz is not None:
            return room + macro.flyer_room()
        room += macro.phoenix_supply() + macro.tempest_supply()
        if bot.midgame.templar and self.army_supply() >= config.EXTRA_TECH_ARMY and (
                bot.pvt is None or not config.ROOM_FOR_PLAN or macro.count(U.TEMPLARARCHIVE)):
            room += 2 * self.templar_missing()
        return room

    def immortal_supply(self) -> int:
        """The same for immortals and disruptors against Protoss: gateways fill the last supply long before two robos do."""
        plan = self.bot.pvp
        if plan is None:
            return 0
        robos, macro = self.bot.structures(U.ROBOTICSFACILITY), self.bot.macro
        units, early = robos.ready.amount, macro.room_for_plan()
        if early:
            able = sum(1 for r in robos if r.is_powered or not r.is_ready)      # also one being built
            units = min(config.PVP_ROOM_PER_ROBO * able, config.PVP_ROOM_ROBO_UNITS)
        disruptors = plan.disruptors if early or self.bot.structures(U.ROBOTICSBAY).ready else 0
        missing = max(0, plan.immortals - macro.immortals()) + max(0, disruptors - macro.disruptors())
        return int(4 * min(units, missing))

    def _leaves_room(self, t: U) -> bool:
        if t == U.ZEALOT and self.gas_units_only():
            return False
        return t == U.HIGHTEMPLAR or 200 - self.bot.supply_used - 2 >= self.held_supply() + self.immortal_supply()

    def gas_units_only(self) -> bool:
        """Against Terran, nearly full and nobody dies: a zealot now takes the place of a stalker half a minute later."""
        bot, macro = self.bot, self.bot.macro
        return (bot.pvt is not None and bot.supply_used >= config.PVT_ZEALOT_SUPPLY and not self.at_war() and not macro._army_now()
                and not macro._no_gas_for(U.STALKER))

    def sentries_scheduled(self) -> int:
        """Sentries wanted by now: config.SENTRY_SCHEDULE is [(time, count), ...].

        Past config.SCOUT_SENTRIES only while the fighting army is healthy: not rebuilding or under threat,
        and at least 6 other units per sentry. A ladder review found 30% of lost units were sentries because
        a wiped army was replaced with sentries first.
        """
        bot = self.bot
        n = 0
        for t, count in config.SENTRY_SCHEDULE:
            if bot.time >= t:
                n = count
        if config.SECOND_SENTRY and n == 1 and bot.time >= config.SECOND_SENTRY_FROM and bot.vespene >= config.SECOND_SENTRY_GAS:
            n = 2
        if bot.macro.push_expected():
            n = min(n, 2)
        if bot.time < config.EARLY_ZEALOT_UNTIL and bot.macro.under_threat():
            # A rush is coming: units that shoot first, then one sentry for every three of them.
            return min(n, self.units().exclude_type(U.SENTRY).amount // 3)
        if config.FIGHTERS_FIRST and bot.time >= config.EARLY_ZEALOT_UNTIL and (
                self.regroup.active or bot.macro.rebuilding() or bot.time - self._home_fight_at < config.FIGHTERS_FIRST_SECONDS):
            # What replaces a lost army has to shoot. In the 3 minutes after a lost fight 28% of our new units were
            # sentries, 15% since 2026-12-23, and half of them died within half a minute.
            return min(n, self.units().exclude_type(U.SENTRY).amount // config.FIGHTERS_PER_SENTRY)
        if n > config.SCOUT_SENTRIES:
            others = self.units().exclude_type(U.SENTRY).amount
            if bot.macro.under_threat() or others < 6 * n:
                n = config.SCOUT_SENTRIES
        return n if bot.pvz is None else min(n, config.PVZ_SENTRIES)

    def early_zealot_cap(self) -> int | None:
        """Max zealots early on, or None once zealots are allowed freely.

        Before the core: none, unless a rush is read or we are out-armied at home (then zealots are the
        only unit we can make). Until config.EARLY_ZEALOT_UNTIL: at most config.EARLY_ZEALOTS.
        """
        bot = self.bot
        if bot.time >= config.EARLY_ZEALOT_UNTIL or self.rush.lings or (bot.pvp is not None and bot.pvp.mix):
            return None
        if bot.scouting.read.response.rushed:
            # Enough to hold 12 zerglings together with the probes. 10 of them died in seconds to the banelings and
            # roaches that came next, where 9 stalkers had held.
            return config.RUSH_ZEALOTS
        if bot.macro.two_gates.on:
            return bot.macro.two_gates.zealots()
        if bot.macro.under_threat():
            return None
        if not bot.structures(U.CYBERNETICSCORE).ready:
            core_placed = bot.macro.count(U.CYBERNETICSCORE) >= 1
            first = config.FIRST_ZEALOT and bot.macro.enemy_race() is not Race.Terran or self.rush.cannons.rushed
            return 1 if first and core_placed else 0
        return config.EARLY_ZEALOTS

    def _shooters_first(self) -> bool:
        """Flyers are at our bases, or Battlecruisers will be, and too few of us can shoot up."""
        return self.flak.wanted() or self.shipwatch.short() > 0

    def _affordable(self, t: U) -> bool:
        if t == U.STALKER and self._shooters_first():
            # Flyers kill probes and nobody can hit them: nothing else is worth saving for, except the Tempest that is due.
            return self.bot.can_afford(t) and self.bot.macro.leaves_a_tempest(t)
        if t == U.SENTRY and self.bot.macro.two_gates.sentry_due():
            return self.bot.can_afford(t)       # from gas that nothing else needs
        return self.bot.can_spend(t)

    async def produce(self) -> None:
        """Spend on gateway units. Also counts gateways left idle for lack of money
        (`waiting_production`): new buildings and static defense wait while that is above zero."""
        bot = self.bot
        self.waiting_production = 0
        self._ordered_now = {}
        if bot.supply_left < 2:
            return
        # Before warpgate: train from gateways.
        idle_gates = can_start(bot.structures(U.GATEWAY))
        if bot.four_gate.attacking and bot.macro.warpgate_done:
            idle_gates = []     # they are about to become warpgates: a unit begun now would block that for 27 s
        for i, gate in enumerate(idle_gates):
            t = self._next_unit()
            if t is None:
                break  # nothing wanted yet (before the core): not a gateway starved of money
            if not self._leaves_room(t):
                break
            if not self._affordable(t):
                self.waiting_production = len(idle_gates) - i
                break
            gate.train(t)
            self._ordered_now[t] = self._ordered_now.get(t, 0) + 1
        warpgates = bot.structures(U.WARPGATE).ready
        if not warpgates:
            return
        pylon = part(bot, "army_warp_pylon", self._warp_pylon) or self._any_pylon()
        if pylon is None:
            return
        abilities = await bot.get_available_abilities(warpgates)
        at_front: list[Point2] | None = None        # free places in the field of a prism that is with our attack
        for wg, ab in zip(warpgates, abilities):
            if bot.time < self._gate_ready_at.get(wg.tag, 0.0) and WARP_ABILITIES.isdisjoint(ab):
                continue    # still cooling down: no need to work out what it would make
            t = self._next_unit()
            if t is None or bot.supply_left < 2 or not self._leaves_room(t):
                continue
            if WARP_ABILITY[t] not in ab:
                # The game leaves out units we can't pay for, and says nothing about cooldowns. So a gate that
                # waited for money looked busy, and new buildings took the units' money.
                if config.COUNT_POOR_GATES and bot.time >= self._gate_ready_at.get(wg.tag, 0.0):
                    self.waiting_production += 1
                continue
            if not self._affordable(t):
                self.waiting_production += 1
                continue
            if at_front is None:
                at_front = await bot.prism.front.landing_spots()
            if at_front:
                pos = at_front.pop(0)
            elif bot.prism.front.holding():
                continue
            else:
                pos = await bot.find_placement(WARP_ABILITY[t], pylon.position.random_on_distance(4), placement_step=1)
            if pos is None or bot.macro.is_reserved(pos):
                continue
            wg.warp_in(t, pos)
            self._gate_ready_at[wg.tag] = bot.time + WARP_COOLDOWN[t]
            self._ordered_now[t] = self._ordered_now.get(t, 0) + 1

    def _next_unit(self) -> U | None:
        """What a gateway makes next. If the choice itself fails: anything rather than nothing."""
        try:
            return self.desired_type()
        except Exception:
            self.bot.failed("army_unit_choice")
            return U.STALKER if self.bot.vespene >= 50 and self.bot.structures(U.CYBERNETICSCORE).ready else U.ZEALOT

    def _any_pylon(self) -> Unit | None:
        pylons = self.bot.structures(U.PYLON).ready
        return pylons.closest_to(self.bot.start_location) if pylons else None

    def gates_ready_within(self, seconds: float) -> int:
        """Gateways that are busy now and will want their next unit by then."""
        bot = self.bot
        warp = sum(1 for g in bot.structures(U.WARPGATE).ready
                   if bot.time < self._gate_ready_at.get(g.tag, 0.0) <= bot.time + seconds)
        return warp + sum(1 for g in bot.structures(U.GATEWAY).ready
                          if g.orders and (1 - g.orders[0].progress) * WARP_COOLDOWN[U.STALKER] <= seconds)

    def production_starved(self) -> bool:
        """Gateways are sitting idle for lack of money: units come before more buildings.

        Seen vs CheatInsane: 5 gateways and 7 batteries at 4:00-5:00 with 2-8 army supply.
        """
        return self.waiting_production > 0 and self.bot.minerals < 400

    def _warp_pylon(self) -> Unit | None:
        """Where new units warp in, so that they join the army right away (bot/warpin.py)."""
        if self.bot.four_gate.attacking:
            there = self.bot.four_gate.warp_pylon()
            if there is not None:
                return there
        group = self.shipwatch.meeting()
        if group is not None:
            return self.warpin.pylon(group, 15)      # next to Battlecruisers they would die one by one
        flyers = self.flak.spot()
        if flyers is not None and self.bot.townhalls:
            return self.warpin.pylon(self.bot.townhalls.closest_to(flyers).position, 8)
        # During an attack new units gather at the strongpoint, not at the front one by one.
        goal = self.strongpoint or (None if self.regroup.active else self.posts.reinforce_point()) or self.rally_point()
        if config.FAST_WARP and self._going_to is not None and not self.regroup.active and self.bot.townhalls:
            goal = self.bot.townhalls.closest_to(self._going_to).position    # the base the army is defending
        # Avoid warping into an ongoing fight unless that is all we have.
        return self.warpin.pylon(goal, 14 if self.regroup.active else 10 if config.GATHER else 8)


def _health_share(u: Unit) -> float:
    return (u.health + u.shield) / max(1.0, u.health_max + u.shield_max)


def guard_need(raid: float, there: float, army: float) -> float | None:
    """Value of units to add to the ones already `there` to beat a raid. None: that takes too much of the army."""
    if raid < config.GUARD_FROM:
        return 0.0
    need = config.GUARD_RATIO * raid
    return None if need > config.GUARD_MAX_SHARE * army else need - there


def _can_hit(enemy: Unit, ours: Unit, margin: float) -> bool:
    """Could this enemy shoot our ground unit from where it stands, give or take `margin`?"""
    return enemy.distance_to(ours) <= enemy.ground_range + enemy.radius + ours.radius + margin


def behind(center: Point2, enemy: Point2, distance: float) -> Point2:
    """The point `distance` behind `center`, seen from the enemy."""
    if center.distance_to(enemy) < 0.1:
        return center
    return center.towards(enemy, -distance)


def _key(p: Point2) -> tuple[int, int]:
    return (round(p.x), round(p.y))


def closest_places(units: Sequence[Point2], places: Sequence[Point2]) -> list[Point2]:
    """A place for each unit so that all of them together walk the least. Whoever stands on a place keeps it.

    They used to be handed out in the order across the line. The rows stand behind each other, so there two units are
    level: front and back row swapped places every few seconds (373 times in a 16-minute game).
    """
    away = np.array(units)[:, None] - np.array(places)[None]
    return [places[i] for i in linear_sum_assignment((away ** 2).sum(axis=2))[1]]


def formation_slots(center: Point2, toward: Point2, counts: list[int], spacing: float, width: int = 8) -> list[list[Point2]]:
    """Pure geometry (unit tested). Group 0 is in front (closest to `toward`), later groups behind it."""
    d = toward - center
    norm = math.hypot(d.x, d.y) or 1.0
    fx, fy = d.x / norm, d.y / norm
    px, py = -fy, fx
    out: list[list[Point2]] = []
    total_rows = sum((n + width - 1) // width for n in counts)
    row = 0
    for n in counts:
        slots = []
        left = n
        while left > 0:
            k = min(width, left)
            depth = (total_rows - 1) / 2 - row  # rows centred on `center`, front row furthest forward
            for i in range(k):
                side = (i - (k - 1) / 2) * spacing
                slots.append(Point2((center.x + fx * depth * spacing + px * side,
                                     center.y + fy * depth * spacing + py * side)))
            left -= k
            row += 1
        out.append(slots)
    return out
