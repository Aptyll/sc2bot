"""Probes leave a mineral line that is being shot up, mine at a quiet base, and come back when it is over.

Why: until 2026-12-24 no probe ever left its patch, whatever was shooting at it. In 63 ladder games the enemy killed
2,653 of our probes, and for two out of three another base of ours was quiet at that very moment. One Banshee
killed 28 in 52 seconds. A marine and SCV rush killed all 37 while our stalkers were winning the fight.

There are three answers, and the choice is made in minerals:

- Leave: when the raid would kill more than the walk costs, the whole mineral line empties. Everybody mines at the
  quiet base they reach soonest. Three or four probes on a patch earn little, but they live. Where the road leads past
  the raiders they walk around them, or wait out of sight until it is over (bot/safe_way.py).
- Duck: a lone weak unit must not stop a base. Only the probe it hits runs, the others keep mining.
- Stand: when one or two raiders are alone in a mineral line, enough probes to win attack them together. One Adept killed
  14 of 33 probes in 33 seconds because the other base was under attack and nobody was sent to fight it.

Nobody changes bases past raiders either, and probes on the way go around when some appear.

How much a raid will kill is a guess that gets better by the second (`kill_rate`): it starts from what raiders of that
strength did in our ladder games and moves towards what these ones really kill.

This module decides which bases are closed and which probes duck. bot/economy.py does the walking, because it owns
the probes' orders, except for the probes in `steered`: those walk around raiders or wait, step by step from here.
Probes in `bot.reserved_workers` (scouts, builders, probes pulled into a fight) are left alone.
"""

from __future__ import annotations

import logging
import math
from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np
from sc2.constants import IS_LIGHT, IS_MECHANICAL, TARGET_GROUND
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit

from bot import config
from bot.army import DPS_FACTOR
from bot.build_read import WORKERS
from bot.buried import LURKER_RADIUS, Spot
from bot.combat import strength_ratio
from bot.probe_fight import SPLASH
from bot.safe_way import Plan, SafeWays, Way
from bot.split import STEPS, walk_distance
from bot.wall import nearest_walkable
from bot.wall_planner import _walk_grid

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

SNAPSHOT = 2                      # DisplayType of the game's protocol
PROBE_HP = 40.0                   # 20 shields and 20 health
PROBE_SPEED = 3.94
PROBE_DAMAGE = 5.0
PROBE_COOLDOWN = 1.07
GAME_SPEED = 1.4                  # the game data counts in "normal" seconds, bot.time in "faster" ones
ZERGLING_SPEED = 6.58             # with their upgrade
ZERGLING_WORTH = math.sqrt(35 * 5 / 0.497)       # in a fight against probes: the root of hit points times damage per second
# Damage per second against probes, where the plain weapon numbers are missing or miss the point (splash, spells).
# No medivacs or warp prisms: we cannot see what is inside, and an empty one flying past stopped a base in a test.
RAID_DPS = {
    U.ORACLE: 36.0,               # 22 per hit against light, every 0.61 s
    U.VOIDRAY: 17.0,
    U.LIBERATORAG: 66.0,
    U.HELLION: 20.0,              # its flame goes through the whole line
    U.HELLIONTANK: 30.0,
    U.BANELING: 40.0,
    U.WIDOWMINE: 40.0, U.WIDOWMINEBURROWED: 40.0,
    U.DISRUPTOR: 60.0, U.DISRUPTORPHASED: 100.0,
    U.HIGHTEMPLAR: 40.0,
    U.LURKERMPBURROWED: 35.0,     # 20 per hit every 1.43 s, through the whole line
}
RAID_REACH = {
    U.ORACLE: 4.0, U.VOIDRAY: 6.0, U.LIBERATORAG: 12.0, U.BANELING: 2.0, U.WIDOWMINE: 5.0, U.WIDOWMINEBURROWED: 5.0,
    U.DISRUPTOR: 8.0, U.DISRUPTORPHASED: 2.5, U.HIGHTEMPLAR: 8.0,
}
# Units made for killing workers. They tend to go where the probes go, until we have seen that these ones don't.
HUNTERS = {U.REAPER, U.HELLION, U.BANSHEE, U.ORACLE, U.MUTALISK, U.ADEPT, U.ADEPTPHASESHIFT, U.DARKTEMPLAR, U.PHOENIX}
FIGHTERS = {
    U.ZEALOT, U.STALKER, U.SENTRY, U.ADEPT, U.IMMORTAL, U.COLOSSUS, U.HIGHTEMPLAR, U.ARCHON, U.DARKTEMPLAR,
    U.PHOENIX, U.VOIDRAY, U.ORACLE, U.TEMPEST, U.CARRIER,
}


def weapon_dps(weapons) -> float:
    """Damage per second against a probe (light, mechanical, no armor), from the weapons in the game data.

    Not Unit.calculate_damage_vs_target(): that returns 0 for a cloaked unit we cannot detect, because the game does not
    tell us whether it is finished. In the first test a cloaked banshee killed 10 probes that way and nobody ran.
    """
    best = 0.0
    for w in weapons:
        if w.type not in TARGET_GROUND or not w.speed:
            continue
        bonus = max((b.bonus for b in w.damage_bonus if b.attribute in (IS_LIGHT, IS_MECHANICAL)), default=0.0)
        best = max(best, (w.damage + bonus) * w.attacks / w.speed)
    return best * GAME_SPEED


def kill_rate(theory: float, killed: int, seconds: float) -> float:
    """Worth of the probes raiders kill per second, in minerals.

    theory: what their weapons could do if they did nothing else. In the recorded ladder games they did far less, and
    the more there were, the smaller the share: they walk, shoot the same probe twice, shoot at the army. That
    expectation counts as much as RAID_PRIOR_SECONDS of watching them.
    killed: probes they killed in the last `seconds` seconds.
    """
    expected = min(theory, config.RAID_RATE * theory ** config.RAID_RATE_POWER)
    return (config.RAID_PRIOR_SECONDS * expected + config.PROBE_WORTH * killed) / (config.RAID_PRIOR_SECONDS + seconds)


def seconds_to_win(ours: list[tuple[float, float, float]], enemy_dps: float, enemy_hp: float) -> float:
    """How long a raid goes on until our army has dealt with it: inf if it cannot.

    ours: (seconds until it can shoot, dps, hp) of every unit of ours that is close enough to help. The fight starts
    once the units that have arrived are clearly stronger. From then on the raiders die one after the other, so on
    average each of them shoots for half of the fight.
    """
    ours = sorted((max(0.0, t), d, h) for t, d, h in ours)
    dps = hp = 0.0
    start = math.inf
    left = enemy_hp
    for i, (arrives, unit_dps, unit_hp) in enumerate(ours):
        dps += unit_dps
        hp += unit_hp
        if math.isinf(start) and dps * hp >= config.RAID_WIN_RATIO ** 2 * enemy_dps * enemy_hp:
            start = arrives
        if dps <= 0 or math.isinf(start):
            continue
        until_next = ours[i + 1][0] - arrives if i + 1 < len(ours) else math.inf
        if left <= dps * until_next:
            return start + (arrives + left / dps - start) / 2
        left -= dps * until_next
    return math.inf


def stay_cost(crew: int, rate: float, seconds: float) -> float:
    """What a raid costs, in minerals, if every probe keeps mining. rate: worth of the probes it kills per second."""
    return min(rate * max(0.0, seconds), crew * config.PROBE_WORTH)


def mined_by(probes: float, patches: int) -> float:
    """What that many probes mine on that many patches, counted in probes that have room: the first two on a patch do,
    the third earns about a third, any more nothing."""
    full = config.WORKERS_PER_PATCH * patches
    return min(probes, full) + config.THIRD_PROBE_MINES * min(max(0.0, probes - full), patches)


def crowding(crew: int, others: int, patches: int) -> float:
    """Share of their mining that `crew` probes lose at bases with that many patches, where `others` mine already."""
    crew = max(crew, config.LEAVE_MIN_CREW)
    return 1.0 - (mined_by(others + crew, patches) - mined_by(others, patches)) / crew


def leave_cost(crew: int, rate: float, fast_share: float, seconds: float, walk: float, loss: float,
               follow: float = 0.0, past_raiders: bool = False, shot_on_the_way: float = 0.0) -> float:
    """What it costs, in minerals, if every probe of a base leaves for another one, `walk` seconds away.

    If the raiders let them go: the probes mine nothing on the way there and back, and less in between because the
    other bases are full (loss: see `crowding`). The raiders still get some of them, more if they are faster than a
    probe (fast_share: how much of `rate` those do) or if the way leads past them (past_raiders: they came up our only
    ramp. shot_on_the_way: the same in minerals, where we know who stands there).
    If the raiders come after them (follow: how likely that is): the walk was for nothing, and only raiders that are
    slower than a probe kill fewer of them.
    """
    mining = max(crew, config.LEAVE_MIN_CREW) * config.PROBE_MINES
    walking = mining * 2 * min(walk, seconds)
    shot = config.EXPOSED_SECONDS + (config.EXPOSED_FAST - config.EXPOSED_SECONDS) * fast_share
    shot = min(seconds, shot + (config.EXPOSED_ROAD if past_raiders else 0.0))
    crowded = mining * loss * max(0.0, seconds - walk)
    alone = walking + crowded + min(min(rate * shot, 0.6 * crew * config.PROBE_WORTH) + shot_on_the_way,
                                    crew * config.PROBE_WORTH)
    share = config.CHASE_KILLS + (config.CHASE_KILLS_FAST - config.CHASE_KILLS) * fast_share
    chased = walking + share * stay_cost(crew, rate, seconds)
    return (1.0 - follow) * alone + follow * chased


def stay_away_cost(crew: int, seconds: float, loss: float) -> float:
    """What it costs, in minerals, if probes that left already wait until the raid is over."""
    return max(crew, config.LEAVE_MIN_CREW) * config.PROBE_MINES * loss * seconds


def bases_to_close(stay: dict[int, float], leave: dict[int, float], closed: set[int],
                   hide: set[int] = frozenset()) -> set[int]:
    """Which mineral lines to empty, given what it costs at each base if the probes are there, and if they are not.

    The base where staying is cheapest is always kept: the probes have to go somewhere. Unless they do not go to a base
    at all, but wait at a quiet spot (hide). A line that is open closes only for a clear gain, and a closed one opens only
    for a clear gain, or the probes would turn around all the time.
    """
    if len(stay) < 2:
        return set()
    refuge = min(stay, key=lambda b: (stay[b], b in closed))
    out = set()
    for base, cost in stay.items():
        price = leave[base] * config.REOPEN_SHARE if base in closed else leave[base] + config.LEAVE_MARGIN
        if base in hide and cost > price or base != refuge and cost - stay[refuge] > price:
            out.add(base)
    return out


def outruns_probes(u: Unit) -> bool:
    """It could shoot and walk away faster than they come (Reapers, Stalkers). Many just stand there and shoot."""
    return u.ground_range > 2 and u.movement_speed * GAME_SPEED > config.STAND_CATCH * PROBE_SPEED


@dataclass(frozen=True)
class Raider:
    """One enemy as the probes that attack it see it."""
    hp: float
    dps: float                    # damage per second against probes
    kills: float                  # this share of that damage ends in dead probes. The rest is on probes that step out in time
    takes: float                  # a probe is out of the fight after this much of it


def stand_fight(probes: int, crew: int, probe_dps: float, raiders: list[Raider], gap: float) -> tuple[float, float]:
    """(probes lost, seconds) when that many probes attack raiders together. Infinitely many lost if they don't win.

    crew: probes at this base. Those that don't fight step in for hurt ones (bot/probe_fight.py). gap: seconds until the
    probes reach the raiders. They kill one after the other, only so many have room around one, and then they walk to the
    next. Fits 141 practice fights against 18 kinds of raids with 6, 10 and 16 probes.
    """
    left = sorted(raiders, key=lambda r: r.hp)
    seconds = lost = out = done = 0.0
    while left:
        alive = min(probes, crew - out)
        if alive < 1 or seconds > config.STAND_LONGEST:
            return math.inf, seconds
        seconds += 0.25
        out += 0.25 * sum(r.dps / r.takes for r in left)
        lost += 0.25 * sum(r.dps * r.kills for r in left) / PROBE_HP
        if seconds > gap:
            done += 0.25 * probe_dps * config.STAND_HITS * min(alive, config.STAND_ROOM * len(left))
            if done >= left[0].hp:
                left.pop(0)
                done, gap = 0.0, seconds + config.STAND_NEXT
    return lost, seconds


def swarm_fight(probes: int, swarm: float) -> float:
    """Probes lost when that many attack a swarm together. swarm: how many zerglings it is worth.

    From 31 staged raids with 10 to 22 zerglings and 16 to 40 probes. stand_fight() is for small raids: it said 17 probes
    beat 22 zerglings and lose 4, and 26 died. Among many, nobody steps out in time, and there is hardly room for either side:
    they do a third of what their weapons could. What counts is how many probes there are for each of them.
    """
    table = config.SWARM_FIGHTS
    return swarm * float(np.interp(probes / swarm, [each for each, _ in table], [lost for _, lost in table]))


def stand_cost(probes: int, lost: float, seconds: float) -> float:
    """What such a fight costs in minerals: the probes that die, and what the others do not mine meanwhile."""
    return config.PROBE_WORTH * lost + probes * config.PROBE_MINES * (seconds + config.STAND_WALK_BACK)


def falls_in(hull: list[tuple[float, float]]) -> float:
    """Seconds until a nexus is gone if they go on like this. hull: (time, health and shield) over the last seconds."""
    if len(hull) < 2 or hull[-1][0] <= hull[0][0]:
        return math.inf
    per_second = (hull[0][1] - hull[-1][1]) / (hull[-1][0] - hull[0][0])
    return hull[-1][1] / per_second if per_second > 0 else math.inf


def shelter_seconds(walk: float, load: float, through_raiders: bool, guarded: bool = False) -> float:
    """How good a base is to run to, in seconds of mining lost: the walk, and how crowded it is.

    load: probes per patch there. The third probe on a patch earns little, the fourth nothing.
    guarded: our army stands there, so raiders that follow run into it.
    """
    crowd = config.CROWD_SECONDS * max(0.0, load - config.WORKERS_PER_PATCH)
    return (walk / PROBE_SPEED + crowd + (config.RAIDERS_ON_THE_WAY if through_raiders else 0.0)
            - (config.GUARD_BONUS if guarded else 0.0))


@dataclass
class Line:
    """The mineral line of one base."""
    nexus: tuple[float, float] = (0.0, 0.0)
    spots: list[tuple[float, float]] = field(default_factory=list)
    height: float = 0.0
    seen_at: float = -99.0        # a raider was in reach
    since: float = -99.0          # this raid began
    raiders: set[int] = field(default_factory=set)     # tags seen in this raid that did not die
    hit_at: float = -99.0         # a probe working here was hurt
    closed: bool = False          # its probes are away
    overrun: bool = False         # a big group that our units here can't stop is here, or a few seconds away
    hull: list[tuple[float, float]] = field(default_factory=list)   # (time, health and shield of the nexus), last few seconds
    deaths: list[float] = field(default_factory=list)  # when probes working here died, the last few seconds
    theory: float = 0.0           # what the raiders' weapons could kill per second (when it closed)
    judged: tuple[float, float] = (0.0, 0.0)           # worth of the probes they kill per second, how long it will go on
    costs: tuple[float, float] = (0.0, 0.0)            # what it costs if probes work here, and if they do not
    closed_at: float = -99.0
    closed_until: float = -99.0   # opens this late at the earliest
    manned_since: float = 0.0     # enough probes are there to see whether the raiders kill any
    crew: int = 0                 # probes working here (when it closed), or that would come if nobody does
    stood_at: float = -99.0       # the probes here began to fight raiders together...
    first_hit: float | None = None  # ...and hit one
    no_stand_until: float = -99.0
    lost: int = 0
    why: str = ""


@dataclass
class Stand:
    """Probes of a base fight the raiders there together. bot/army.py gives the orders."""
    base: int
    raiders: set[int]             # tags: the units themselves are only good for the step they were read in
    probes: int


@dataclass
class Steered:
    """A probe that walks around raiders to a base (goal: its nexus), or to a quiet spot to wait (goal: None)."""
    goal: int | None
    stop: tuple[float, float] | None     # where it is walking right now
    since: float                         # when it left
    field: int | None = None             # the far mineral field it was sent to, because the way there starts like its own


@dataclass
class Flight:
    """Probes left a base. Did the raiders come after them?"""
    at: float
    base: int
    raiders: dict[int, U]         # tag -> type
    followed: set[U] = field(default_factory=set)


class ProbeSafety:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.lines: dict[int, Line] = {}
        self._probes: dict[int, tuple[float, Point2]] = {}   # probe tag -> (health and shield, where) at the last look
        self._walk = None                                    # walkable cells of the map
        self._fields: dict[int, list[list[float]]] = {}      # nexus tag -> walking distance to it from everywhere
        self._paths: dict[tuple[int, int], tuple[float, list[tuple[int, int]]]] = {}   # the ground does not change
        self._roads: dict[tuple[int, int], tuple[float, bool]] = {}                    # but who stands on it does
        self._guards: set[int] | None = None
        self._weapon_dps: dict[U, float] = {}
        self._home: dict[int, int] = {}                      # probe tag -> nexus it works at
        self.raiders: dict[int, list[Unit]] = {}             # nexus tag -> enemies in reach of its mineral line
        self.coming: dict[int, list[Unit]] = {}              # nexus tag -> a group that walks there and that we can't stop
        self._were: dict[int, Point2] = {}                   # enemy tag -> where it was...
        self._were_at = -99.0                                # ...at this time...
        self._are: dict[int, Point2] = {}                    # ...and at the look after that
        self._armed: list[Unit] = []                         # every enemy near a base that could kill probes
        self._guns: list[tuple[float, float, float, float]] = []   # the same: x, y, how far from it a road is dangerous, minerals per second
        self._last_seen: dict[int, tuple[float, tuple[float, float, float, float]]] = {}      # enemy tag -> when, and its gun then
        self.follow: dict[U, float] = {}                     # unit type -> chance that it comes after fleeing probes
        self._flights: list[Flight] = []
        self.stand: Stand | None = None                      # raiders the probes attack together
        self._foe_hp: dict[int, float] = {}                  # hit points of the raiders the probes fight, at the last look...
        self._fallen = 0.0                                   # ...of those that died since...
        self._hits: list[tuple[float, float]] = []           # ...and how much they lost when, in the last seconds
        self.left = 0             # times a mineral line was emptied
        self.stood = 0            # times probes went to fight raiders together
        self.ducked = 0
        self.steered: dict[int, Steered] = {}                # probe tag -> where this module sends it. The economy leaves them alone
        self.hid = 0              # probes that went to a quiet spot to wait
        self._to_minerals: dict[tuple[float, float], list[list[float]]] = {}   # every base spot of the map -> walking distance to it
        self._field_at: dict[tuple[float, float], Unit | None] = {}            # and a mineral field there, looked up once per check
        self._headings: dict[tuple[int, int, tuple[float, float]], tuple[int, int]] = {}      # where the way there goes first
        self._ways: SafeWays | None = None
        self._plans: dict[bool, Plan] = {}                   # this check's search, made when the first one asks. False: no waiting
        self._quiet: dict[int, bool] = {}                    # nexus tag -> no raid there right now
        self._guns_at = -99.0                                # when we last saw raiders near a base
        self.closed_seconds = 0.0
        self.history: list[dict] = []

    # ---------------------------------------------------------------- step --
    def step(self) -> None:
        bot, eco = self.bot, self.bot.economy
        if not config.PROBE_SAFETY or bot.state.game_loop % config.RAID_CHECK_FRAMES >= bot.client.game_step:
            return
        halls = {h.tag: h for h in bot.townhalls.ready}
        self.lines = {t: self.lines.get(t) or self._new_line(h) for t, h in halls.items()}
        self._find_homes(halls)
        crews = Counter(self._home.values())
        hurt = self._hurt()
        near = self._raiders_near(halls)
        now = bot.time
        self._armed, self._roads, self._guns = [u for u, _, _ in near], {}, self._guns_around(near, now)
        self._plans, self._guards, self._field_at = {}, None, {}
        self._learn_minerals()
        held = self._held()
        self.coming = self._overrun(halls, near)
        self.raiders = {}
        stay: dict[int, float] = {}
        leave: dict[int, float] = {}
        judged: dict[int, tuple[float, float, float, float]] = {}
        hide: set[int] = set()
        for tag in halls:
            self.raiders[tag] = self._in_reach(self.lines[tag], near, config.RAID_MARGIN if tag in eco.closed else 0.0)
        self._learn(now)
        for tag in halls:
            line, close = self.lines[tag], self.coming.get(tag) or self.raiders[tag]
            is_closed = line.closed = tag in eco.closed
            if close:
                if now - line.seen_at > config.QUIET_SECONDS:
                    line.since, line.raiders = now, set()
                line.seen_at = now
                line.raiders |= {u.tag for u in close}
            if is_closed:
                self.closed_seconds += config.RAID_CHECK_FRAMES / 22.4
            else:
                line.crew = max(crews[tag], min(config.LEAVE_MIN_CREW, config.WORKERS_PER_PATCH * eco.patches_at(tag)))
            line.overrun = tag in self.coming
            judged[tag] = self._judge(line, close, is_closed)
        self._quiet = {t: j[0] <= 0 and t not in eco.closed for t, j in judged.items()}
        for tag in halls:
            line, close = self.lines[tag], self.coming.get(tag) or self.raiders[tag]
            is_closed = tag in eco.closed
            rate, fast_share, follow, seconds = judged[tag]
            walk, past, shot, waits = self._way_out(tag, halls) if close or is_closed else (0.0, False, 0.0, False)
            loss = 1.0 if waits else self._crowding(tag, line.crew, is_closed) if close or is_closed else 0.0
            if waits:
                hide.add(tag)
            if is_closed:
                # They are away. If they turn back now, they meet what is left of the raid when they arrive.
                stay[tag] = stay_cost(line.crew, rate, seconds - min(walk, now - line.closed_at))
                leave[tag] = stay_away_cost(line.crew, seconds, loss)
                if not close and line.raiders and now - line.seen_at < config.QUIET_SECONDS:
                    # Out of sight a moment ago is not gone. Still the better place if everywhere else is worse.
                    stay[tag], leave[tag] = config.LEAVE_MIN_CREW * config.PROBE_WORTH / 2, 0.0
            else:
                stay[tag] = stay_cost(line.crew, rate, seconds)
                if close and not self.raiders[tag]:
                    rate, follow = 0.0, 0.0      # not here yet: who leaves now gets away...
                    foes = self._beatable(close) if config.PROBES_STAND and now >= line.no_stand_until else None
                    if foes and _is_swarm(foes):
                        stay[tag] = min(stay[tag], self._stand_plan(foes, crews[tag], config.STAND_GAP)[1])      # ...or they fight
                leave[tag] = (leave_cost(line.crew, rate, fast_share, seconds, walk, loss, follow, past, shot) if crews[tag]
                              else stay_away_cost(line.crew, seconds, loss))
            line.hull = [x for x in line.hull if now - x[0] < config.HULL_SECONDS] + [(now, halls[tag].health + halls[tag].shield)]
            if falls_in(line.hull) < config.NEXUS_FALLS_IN:
                # They shoot the nexus now and the probes next, and the walk has to be made anyway.
                stay[tag], leave[tag] = (line.crew + 1) * config.PROBE_WORTH, 0.0
            if tag in held:
                leave[tag] = math.inf
            line.judged, line.costs = (rate, seconds), (stay[tag], leave[tag])
        self._choose_stand(halls, crews, held)
        if self.stand is not None:
            held = held | {self.stand.base}
            leave[self.stand.base] = math.inf
        closed = bases_to_close(stay, leave, eco.closed & halls.keys(), hide - held)
        for tag in closed:
            self.lines[tag].closed_until = now + config.REOPEN_SECONDS
        waiting = {t for t in eco.closed & halls.keys() if now < self.lines[t].closed_until}
        if len(closed | waiting) < len(halls):
            closed |= waiting      # it looks safe, but only since a moment ago
        for tag in closed - eco.closed:
            self._log_close(tag, halls[tag], crews[tag], stay[tag], leave[tag])
        for tag in (eco.closed & halls.keys()) - closed:
            eco.refill_gas_until = now + config.REFILL_GAS_SECONDS
            self._log_open(tag, halls[tag])
        eco.closed = closed
        # Whoever is there stays, but nobody else goes there while it costs more than working at a full base does.
        eco.raided = {t for t in halls.keys() - closed if self.lines[t].judged[0] > config.RAIDED_RATE}
        for w in hurt:
            home = self._home.get(w.tag)
            if home not in closed | held and self.raiders.get(home):
                self._duck(w, home)
        if config.SAFE_WAYS:
            self._steer(halls)

    def _held(self) -> set[int]:
        """Bases where the army and the probes stand together against a rush (bot/rush.py). That fight needs everyone:
        nobody leaves."""
        rush = getattr(self.bot.army, "rush", None)      # not in every version yet
        return {rush._base} if rush is not None and rush.grouped else set()

    # --------------------------------------------------------------- stand --
    def _choose_stand(self, halls: dict[int, Unit], crews: Counter[int], held: set[int]) -> None:
        """Do the probes of one base attack the raiders there together? Only where that is cheaper than both other answers."""
        now, before, self.stand = self.bot.time, self.stand, None
        best, kinds = 0.0, Counter()
        for tag in halls.keys() - held - self.bot.economy.closed:
            line, close = self.lines[tag], self.raiders[tag]
            standing = before is not None and before.base == tag
            if not config.PROBES_STAND or not close or now < line.no_stand_until:
                continue
            foes = self._beatable(close)
            if foes is None:
                continue
            if standing and not self._winning(foes, line, now):
                line.no_stand_until = now + (config.STAND_PAUSE_FAST if any(map(outruns_probes, foes)) else config.STAND_PAUSE)
                continue
            killed, watched = self._evidence(line, now)
            theory = config.PROBE_WORTH / PROBE_HP * sum(self._dps(u) for u in foes)
            seconds = self._raid_lasts(line, foes, probes_help=False)
            if seconds >= config.RAID_SECONDS:
                seconds = config.STAND_NOBODY_COMES
            # Alone in a mineral line they have nothing else to shoot at, so they come closer to what their weapons can do.
            rate = ((config.RAID_PRIOR_SECONDS * config.STAND_THEORY * theory + config.PROBE_WORTH * killed)
                    / (config.RAID_PRIOR_SECONDS + watched))
            other = stay_cost(line.crew, rate, seconds)
            if len(halls) > 1 and line.costs[0] and not standing:
                other = min(other, line.costs[1])        # once they fight, that price counts on them winning
            crew = crews[tag] + (len(self.bot.army.worker_defenders) if standing else 0)
            probes, cost = self._stand_plan(foes, crew, 0.5 if standing else config.STAND_GAP)
            gain = other * (config.STAND_KEEP if standing else 1.0) - cost - (0.0 if standing else config.STAND_MARGIN)
            if standing and _is_swarm(foes):
                probes, gain = probes or crew, max(gain, 1.0)      # they are faster: who turns round now dies all the same
            if probes and gain > best:
                best, self.stand, kinds = gain, Stand(tag, {u.tag for u in foes}, probes), Counter(u.type_id.name.lower() for u in foes)
                if not standing:
                    line.stood_at, line.first_hit = now, None
                    self._foe_hp, self._fallen, self._hits = {}, 0.0, []
        if self.stand is not None and (before is None or before.base != self.stand.base):
            self.stood += 1
            log.info("[%s] %d probes fight at (%.0f, %.0f): %s", self.bot.time_formatted, self.stand.probes,
                     *halls[self.stand.base].position, ", ".join(f"{n} {k}" for k, n in sorted(kinds.items())))

    def _winning(self, foes: list[Unit], line: Line, now: float) -> bool:
        """At the speed they really hurt them, are these raiders dead soon enough? If not, they dance away, or there is no
        room. (We used to give up after twice the time a win should take: a Stalker that had 20 of its 160 hit points left
        killed 5 probes afterwards.)"""
        hp = {u.tag: u.health + u.shield for u in foes}
        hits = self._fallen + sum(max(0.0, self._foe_hp[tag] - hp[tag]) for tag in hp.keys() & self._foe_hp.keys())
        self._foe_hp, self._fallen = hp, 0.0
        if hits and line.first_hit is None:
            line.first_hit = now
        self._hits = [h for h in self._hits if now - h[0] < config.STAND_LOOK] + [(now, hits)]
        if line.first_hit is None:
            return now - line.stood_at < config.STAND_REACH
        if now - line.first_hit < config.STAND_LOOK:
            return True
        longest = config.SWARM_LONGEST if _is_swarm(foes) else config.STAND_LONGEST
        return sum(h for _, h in self._hits) / config.STAND_LOOK * longest >= sum(hp.values())

    def _beatable(self, close: list[Unit]) -> list[Unit] | None:
        """Everyone the probes would have to fight there, or None if probes should keep their hands off."""
        foes = [u for u in self._armed if min(u.distance_to(c) for c in close) < config.STAND_ALL_WITHIN]
        for u in foes:
            if u.is_flying or not u.can_be_attacked or u.type_id in SPLASH or u.is_structure:
                return None
        healers = self.bot.enemy_units.of_type(U.MEDIVAC) if foes else ()
        return None if any(m.distance_to(u) < 8 for m in healers for u in foes) else foes

    def _stand_plan(self, foes: list[Unit], crew: int, gap: float) -> tuple[int, float]:
        """(how many probes to send, what that costs): the cheapest number that wins. 0: don't."""
        if _is_swarm(foes):
            swarm = sum(math.sqrt((u.health + u.shield) * self._dps(u)) * (1.0 if u.ground_range < 2 else config.SWARM_GUN)
                        for u in foes) / ZERGLING_WORTH
            costs = [(stand_cost(n, swarm_fight(n, swarm), config.SWARM_SECONDS) - config.SWARM_WORTH * swarm, n)
                     for n in range(math.ceil(swarm * config.SWARM_FIGHTS[0][0]), crew + 1)]
            cost, probes = min(costs, default=(math.inf, 0))
            return probes, max(0.0, cost)
        gun, claws = (config.STAND_KILLS, config.STAND_TAKES), (config.STAND_KILLS_MELEE, config.STAND_TAKES_MELEE)
        raiders = [Raider(u.health + u.shield, self._dps(u), *(claws if u.ground_range < 2 else gun)) for u in foes]
        dps = sum(max(0.5, PROBE_DAMAGE - u.armor) for u in foes) / len(foes) / PROBE_COOLDOWN
        best = (0, math.inf)
        for n in range(3, min(crew, config.STAND_MOST) + 1):
            cost = stand_cost(n, *stand_fight(n, crew, dps, raiders, gap))
            if cost < best[1]:
                best = (n, cost)
        return best

    def _crowding(self, tag: int, crew: int, away: bool) -> float:
        """Share of their mining that the probes of this base lose at the others. away: they are there already."""
        eco = self.bot.economy
        there = {p for p, nexus in eco.patches_open().items() if nexus != tag and nexus not in eco.raided}
        others = sum(1 for p in eco.patch_of.values() if p in there)
        return crowding(crew, max(0, others - (crew if away else 0)), len(there))

    def _new_line(self, nexus: Unit) -> Line:
        bot = self.bot
        if self._walk is None:
            self._walk = _walk_grid(bot)
        self._fields[nexus.tag] = walk_distance(self._walk, nexus.position)     # 6 ms, once per base
        fields = [r.position for r in bot.mineral_field.closer_than(10, nexus)]
        fields += [r.position for r in bot.vespene_geyser.closer_than(10, nexus)]
        return Line(nexus=(nexus.position.x, nexus.position.y), spots=[(p.x, p.y) for p in fields],
                    height=bot.get_terrain_z_height(nexus.position))

    def _way_out(self, tag: int, halls: dict[int, Unit]) -> tuple[float, bool, float, bool]:
        """(seconds to walk to the best place to go to, do raiders stand on the way, minerals of probes they shoot there, do
        the probes only wait at that place)."""
        plan = self._ways_now(halls)
        way = None if plan is None else plan.way(halls[tag].position)
        if way is not None:
            return way.seconds, False, way.shot, way.goal is None
        roads = [self._road(halls[tag].position, t) for t in halls if t != tag]
        walk, past = min(roads, key=lambda r: shelter_seconds(r[0], 0.0, r[1]), default=(60.0 * PROBE_SPEED, False))
        return walk / PROBE_SPEED, past, 0.0, False

    def _distance(self, pos: Point2, to: int) -> float:
        dist = self._fields.get(to)
        c = None if dist is None else nearest_walkable(self._walk, (int(pos.x), int(pos.y)), radius=8)
        return 200.0 if c is None or math.isinf(dist[c[1]][c[0]]) else dist[c[1]][c[0]]

    def detour(self, where: Point2, nexus: int) -> float:
        """How much longer the walk from this nexus is than the straight line: around a cliff, up a ramp. 0 if we don't know."""
        hall = self.bot.townhalls.find_by_tag(nexus)
        walk = self._distance(where, nexus)
        return 0.0 if hall is None or walk >= 200.0 else max(0.0, walk - hall.distance_to(where))

    def _find_homes(self, halls: dict[int, Unit]) -> None:
        """Which base every mining probe belongs to, from the assignments of the last step."""
        bot, eco = self.bot, self.bot.economy
        gas_base = {}
        for g in bot.gas_buildings.ready:
            tag, d = min(((t, h.distance_to(g)) for t, h in halls.items()), key=lambda x: x[1], default=(None, 99.0))
            if d < 10:
                gas_base[g.tag] = tag
        self._home = {w: eco.base_of(p) for w, p in eco.patch_of.items() if eco.base_of(p) in halls}
        self._home.update({w: gas_base[g] for w, g in eco.gas_of.items() if g in gas_base})

    def _line_at(self, pos: Point2) -> Line | None:
        """The base a probe is at. Not the base it works for: one that ducks belongs to the next base already."""
        best, best_dist = None, 13.0
        for line in self.lines.values():
            dist = math.dist(pos, line.nexus)
            if dist < best_dist:
                best, best_dist = line, dist
        return best

    def _hurt(self) -> list[Unit]:
        """Mining probes that lost shields or health since the last look."""
        now, before, out = self.bot.time, self._probes, []
        self._probes = {}
        there: Counter[int] = Counter()
        for w in self.bot.workers:
            hp = w.health + w.shield
            self._probes[w.tag] = (hp, w.position)
            there[id(self._line_at(w.position))] += 1
            if hp < before.get(w.tag, (hp, None))[0] - 0.5:
                line = self._line_at(w.position)
                if line is not None:
                    line.hit_at = now
                if w.tag in self._home and w.tag not in self.bot.reserved_workers:
                    out.append(w)
        for line in self.lines.values():
            if there[id(line)] < config.LEAVE_MIN_CREW / 2:
                line.manned_since = now
        return out

    def on_probe_lost(self, tag: int) -> None:
        _, pos = self._probes.pop(tag, (0.0, None))
        self._home.pop(tag, None)
        line = None if pos is None else self._line_at(pos)
        if line is not None:
            now = self.bot.time
            line.hit_at = now
            line.lost += 1
            line.deaths = [t for t in line.deaths if now - t < config.RAID_EVIDENCE_SECONDS] + [now]

    def on_unit_destroyed(self, tag: int) -> None:
        self._last_seen.pop(tag, None)
        self._fallen += self._foe_hp.pop(tag, 0.0)
        for line in self.lines.values():
            line.raiders.discard(tag)

    # ------------------------------------------------------------- raiders --
    def _learn(self, now: float) -> None:
        """Do raiders come after the probes that left? What a unit type did once in this game, it will do again."""
        for f in list(self._flights):
            still = {u.tag for u in self.raiders.get(f.base, ())}
            for base, units in self.raiders.items():
                if base != f.base:
                    f.followed |= {f.raiders[u.tag] for u in units if u.tag in f.raiders and u.tag not in still}
            for kind in f.followed:
                self.follow[kind] = 1.0
            if now - f.at > config.FOLLOW_SECONDS:
                for kind in set(f.raiders.values()) - f.followed:
                    self.follow[kind] = self._follow(kind) / 2
                self._flights.remove(f)

    def _follow(self, kind: U) -> float:
        return self.follow.get(kind, config.FOLLOW_HUNTERS if kind in HUNTERS else config.FOLLOW_OTHERS)

    def _raiders_near(self, halls: dict[int, Unit]) -> list[tuple[Unit, float, float]]:
        """Enemies near our bases that kill probes: (unit, how far they reach within a second, dps)."""
        out = []
        spots = [(h.position.x, h.position.y) for h in halls.values()]
        spots += {(w.position.x // 8 * 8 + 4, w.position.y // 8 * 8 + 4) for w in self.bot.workers if w.tag in self.steered}
        for u in self.bot.enemy_units:
            if u.is_hallucination or u.type_id in WORKERS or _only_remembered(u):
                continue
            x, y = u.position
            if all(abs(x - hx) > 32 or abs(y - hy) > 32 for hx, hy in spots):
                continue
            dps = self._dps(u)
            if dps <= 0:
                continue
            reach = RAID_REACH.get(u.type_id, u.ground_range) + u.radius + 0.375
            lead = min(config.RAID_LEAD_MAX, config.RAID_LEAD_SECONDS * u.movement_speed * GAME_SPEED)
            out.append((u, reach + lead, dps))
        for lurker in map(HiddenLurker, self.bot.buried.hidden()):
            if any(lurker.distance_to(h) < 32 for h in halls.values()):
                out.append((lurker, lurker.ground_range + lurker.radius + 0.375, self._dps(lurker)))
        return out

    def _dps(self, u: Unit) -> float:
        kind = u.type_id
        if kind not in self._weapon_dps:
            flat = RAID_DPS.get(kind)
            self._weapon_dps[kind] = weapon_dps(u._weapons) * DPS_FACTOR.get(kind, 1.0) if flat is None else flat
        return self._weapon_dps[kind]

    def _in_reach(self, line: Line, near: list[tuple[Unit, float, float]], margin: float) -> list[Unit]:
        out = []
        for u, reach, _ in near:
            x, y = u.position
            if min((math.hypot(x - sx, y - sy) for sx, sy in line.spots), default=99.0) > reach + margin:
                continue
            if not u.is_flying and u.ground_range < 2 and abs(self.bot.get_terrain_z_height(u.position) - line.height) > 1:
                continue      # melee units below the cliff
            out.append(u)
        return out

    def _overrun(self, halls: dict[int, Unit], near: list[tuple[Unit, float, float]]) -> dict[int, list[Unit]]:
        """Bases where a big group will be in a few seconds that our units there can't stop: nexus tag -> that group.

        In eight big waves of practice games 70 probes died at five bases with hardly any of our units left. The probes ran
        when the first enemies stood in the mineral line, 6 to 15 seconds after we could see them come.
        """
        now = self.bot.time
        if not config.LEAVE_EARLY or now < config.OVERRUN_FROM or len(near) < config.OVERRUN_UNITS:
            return {}
        if now - self._were_at > config.OVERRUN_WATCH:
            self._were, self._are, self._were_at = self._are, {u.tag: u.position for u, _, _ in near}, now
        out = {}
        for tag, hall in halls.items():
            reach = config.OVERRUN_REACH + (config.RAID_MARGIN if tag in self.bot.economy.closed else 0.0)
            group, closer = [], 0
            for u, _, _ in near:
                if u.is_flying or u.distance_to(hall) > 40:
                    continue
                walk = self._distance(u.position, tag) - reach - u.ground_range
                if walk > config.OVERRUN_SECONDS * self._pace(u):
                    continue
                group.append(u)
                before = self._were.get(u.tag)
                closer += walk <= 0 or before is None or before.distance_to(hall) - u.distance_to(hall) > config.OVERRUN_CLOSER
            if len(group) < config.OVERRUN_UNITS or closer < len(group) / 2:
                continue
            ours = [o for o in self.bot.units if o.type_id in FIGHTERS and not o.is_hallucination and o.distance_to(hall) < config.OVERRUN_HOME]
            army = self.bot.army
            if strength_ratio(army._side(ours, group), army._side(group, ours or list(self.bot.workers[:1]))) < config.OVERRUN_RATIO:
                out[tag] = group
        return out

    def _pace(self, u: Unit) -> float:
        """Cells a second. The game does not say who has the zergling speed upgrade, but by now everyone does."""
        return max(u.movement_speed * GAME_SPEED, ZERGLING_SPEED if u.type_id == U.ZERGLING else 0.0)

    def _judge(self, line: Line, close: list[Unit], is_closed: bool) -> tuple[float, float, float, float]:
        """(worth of the probes these raiders kill per second, share of it done by fast ones, chance that they come after
        fleeing probes, how long it will go on)."""
        if not close:
            return 0.0, 0.0, 0.0, 0.0
        now = self.bot.time
        worth = config.PROBE_WORTH / PROBE_HP
        dps = {u.tag: self._dps(u) for u in close}
        killed, watched = self._evidence(line, line.closed_at if is_closed else now)
        if sum(dps.values()) * worth < config.RAID_MIN_RATE and killed < config.RAID_WEAK_KILLS:
            return 0.0, 0.0, 0.0, 0.0        # too weak to stop a base: only ducking
        hit = self._hits_probes(line, now)

        def theory(units: list[Unit]) -> float:
            """Tanks, liberators and the like mostly shoot at something else: they count once probes do get hit."""
            return worth * sum(dps[u.tag] for u in units
                               if hit or RAID_REACH.get(u.type_id, u.ground_range) < config.RAID_FAR_REACH)

        total = theory(close)
        if not is_closed:
            line.theory = total
        else:
            # Nobody has been there to be shot at since the line closed: go by what they did before, and how many are left.
            killed *= min(1.0, total / line.theory) if line.theory else 0.0
        rate = kill_rate(total, killed, watched)
        # Without a gun, about as fast is not enough: they run behind the probes and hardly ever get to strike.
        fast = theory([u for u in close if u.movement_speed * GAME_SPEED > PROBE_SPEED * (0.95 if u.ground_range > 2 else 1.1)])
        follow = sum(dps[u.tag] * self._follow(u.type_id) for u in close) / sum(dps.values())
        seconds = config.RAID_SECONDS if line.overrun else self._raid_lasts(line, close)
        return rate, fast / total if total else 0.0, follow, seconds

    def _raid_lasts(self, line: Line, close: list[Unit], probes_help: bool = True) -> float:
        """How long these raiders will go on, from what we have there or on its way there."""
        ours = self._defenders(close, probes_help)

        def theory(units: list[Unit]) -> float:
            return config.PROBE_WORTH / PROBE_HP * sum(self._dps(u) for u in units
                                                       if hit or RAID_REACH.get(u.type_id, u.ground_range) < config.RAID_FAR_REACH)

        now = self.bot.time
        hit = self._hits_probes(line, now)
        seen = [u for u in close if u.can_be_attacked and any(_can_shoot(o, u) for o, _ in ours)]
        tags = {u.tag for u in seen}
        if theory([u for u in close if not u.can_be_attacked]) >= config.RAID_MIN_RATE:
            seconds = config.HIDDEN_SECONDS          # we cannot even see them, and until we can nobody stops them
        elif theory([u for u in close if u.tag not in tags]) >= config.RAID_MIN_RATE:
            seconds = config.RAID_SECONDS            # part of it cannot be stopped by what we have there
        else:
            army = self.bot.army
            them = army._side(seen, [o for o, _ in ours])
            us = [(arrives, side.dps * GAME_SPEED, side.hp) for o, arrives in ours if (side := army._side([o], seen)).dps > 0]
            seconds = min(config.RAID_SECONDS, config.FIGHT_DRAGS_ON * seconds_to_win(us, them.dps * GAME_SPEED, them.hp))
        # The longer it has been going on, the longer it will: fights take longer than the plain numbers say.
        return max(seconds, min(config.RAID_SECONDS, (now - line.since) * config.RAID_GOES_ON))

    @staticmethod
    def _hits_probes(line: Line, now: float) -> bool:
        """Was a probe hurt here a moment ago? Where they left: a moment before that, for as long as they stay away. It used to
        count from now: they came back to the same Liberator or tank every ten seconds, until it had hit the next one."""
        return (line.closed_at if line.closed else now) - line.hit_at < config.RAID_EVIDENCE_SECONDS

    @staticmethod
    def _evidence(line: Line, at: float) -> tuple[float, float]:
        """(probes killed here in the last few seconds before `at`, how many seconds that is). Seconds without probes
        to kill say nothing."""
        seconds = max(1.0, min(config.RAID_EVIDENCE_SECONDS, at - max(line.since, line.manned_since)))
        return sum(1 for t in line.deaths if at - seconds <= t <= at), seconds

    def _defenders(self, close: list[Unit], probes_help: bool = True) -> list[tuple[Unit, float]]:
        """(unit of ours, seconds until it can shoot at the closest raider), for everyone who can be here soon.

        probes_help=False: who would come if the probes did nothing. Units with enemies of their own to fight don't.
        """
        bot = self.bot
        ours = [u for u in bot.units if u.type_id in FIGHTERS and not u.is_hallucination]
        if probes_help:
            ours += [w for w in bot.workers if w.tag in bot.army.worker_defenders]
        else:
            tags = {r.tag for r in close}
            elsewhere = [e for e in self._armed if e.tag not in tags]
            ours = [u for u in ours if all(u.distance_to(e) > config.STAND_BUSY for e in elsewhere)]
        out = []
        for u in ours:
            gap = min(u.distance_to(r) - (u.air_range if r.is_flying else u.ground_range) for r in close) - 1.0
            if gap > config.RAID_HELP_DISTANCE:
                continue
            speed = max(1.0, u.movement_speed) * GAME_SPEED
            # Further away than a fight's width: they walk around things, and need a moment to notice.
            out.append((u, max(0.0, gap) / speed if gap < 6 else 1.0 + 1.2 * gap / speed))
        return out

    # --------------------------------------------------------- where to go --
    def shelter(self, pos: Point2, leave: int | None = None) -> int | None:
        """The patch for a probe that has to go: at the quiet base it reaches soonest, a crowded one counting as further."""
        eco = self.bot.economy
        patches: dict[int, list[int]] = {}
        for patch, nexus in eco.patches_open().items():
            if nexus != leave and nexus not in eco.raided:
                patches.setdefault(nexus, []).append(patch)
        if not patches:
            return None
        counts = eco._patch_counts()
        guarded = self._guarded()

        def cost(tag: int) -> float:
            load = sum(counts.get(p, 0) for p in patches[tag]) / len(patches[tag])
            walk, risky = self._road(pos, tag)
            return shelter_seconds(walk, load, risky, tag in guarded)

        best = min(patches, key=cost)
        return min(patches[best], key=lambda p: (counts.get(p, 0), p))

    def _guarded(self) -> set[int]:
        """Bases where a part of our army stands. Looked up once per check."""
        if self._guards is None:
            army = self.bot.army.units()
            self._guards = {h.tag for h in self.bot.townhalls.ready if army.closer_than(13, h).amount >= config.GUARD_UNITS}
        return self._guards

    def _road(self, pos: Point2, to: int) -> tuple[float, bool]:
        """(cells to walk to that nexus, do raiders stand on the way). Looked up once per check and 6x6 area."""
        key = (int(pos.x // 6) * 1000 + int(pos.y // 6), to)
        if key not in self._roads:
            if key not in self._paths:
                walk, cells = self._path(pos, to)
                self._paths[key] = walk, [c for c in cells[::3] if math.dist(c, pos) > 6]
            walk, road = self._paths[key]
            self._roads[key] = (walk, self._under_fire(road))
        return self._roads[key]

    @staticmethod
    def _gun(u: Unit, dps: float) -> tuple[float, float, float, float]:
        reach = RAID_REACH.get(u.type_id, u.ground_range) + u.radius + 0.375 + config.ROAD_MARGIN
        return u.position.x, u.position.y, min(max(5.0, reach), config.ROAD_REACH_MAX), dps * config.PROBE_WORTH / PROBE_HP

    def _guns_around(self, near: list[tuple[Unit, float, float]], now: float) -> list[tuple[float, float, float, float]]:
        """Every raider we see, and those we just lost sight of: when a nexus falls, its killers are still there."""
        for u, _, dps in near:
            self._last_seen[u.tag] = now, self._gun(u, dps)
        visible = {u.tag for u in self.bot.enemy_units}
        for tag, (at, gun) in list(self._last_seen.items()):
            if at < now and (tag in visible or now - at > config.ROAD_MEMORY or self.bot.is_visible(Point2(gun[:2]))):
                del self._last_seen[tag]      # it is somewhere else, or it has been too long
        return [gun for _, gun in self._last_seen.values()]

    def _under_fire(self, road: list[tuple[int, int]], least: float = config.ROAD_MIN_RATE) -> bool:
        """Can raiders that are worth running from shoot at any part of this road?"""
        rate = 0.0
        for x, y, reach, worth in self._guns:
            if any(abs(cx - x) < reach and abs(cy - y) < reach and math.hypot(cx - x, cy - y) < reach for cx, cy in road):
                rate += worth
                if rate >= least:
                    return True
        return False

    def way_is_safe(self, pos: Point2, to: int) -> bool:
        """Can a probe walk from there to that nexus without passing raiders?"""
        return not (config.SAFE_WAYS and self._guns and to in self._fields and self._road(pos, to)[1])

    def can_build(self, start: Point2, where: Point2) -> bool:
        """Can a probe walk from there to a building place without being shot on the way or while it is there?"""
        if not (config.SAFE_WAYS and self._guns) or self._walk is None:
            return True
        key = int(where.x), int(where.y)
        if key not in self._fields:
            places = [k for k in self._fields if isinstance(k, tuple)]
            if len(places) >= 30:
                del self._fields[places[0]]
                self._paths = {k: v for k, v in self._paths.items() if k[1] != places[0]}
            self._fields[key] = walk_distance(self._walk, where)
        _, cells = self._path(start, key)
        return not self._under_fire([key] + [c for c in cells[::3] if math.dist(c, start) > 6], config.BUILDER_MIN_RATE)

    def _learn_minerals(self) -> None:
        """Walking distances to one more base spot of the map: 6 ms each, all done in the first seconds."""
        if config.SAFE_WAYS and self._walk is not None:
            spot = next((p for p in self.bot.expansion_locations_list if (p.x, p.y) not in self._to_minerals), None)
            if spot is not None:
                self._to_minerals[spot.x, spot.y] = walk_distance(self._walk, spot)

    # ------------------------------------------------- around the raiders --
    def _ways_now(self, halls: dict[int, Unit], wait: bool = True) -> Plan | None:
        """The best way from everywhere to a base without a raid, or to a quiet spot. Searched once per check, 4 ms."""
        if wait not in self._plans and config.SAFE_WAYS and self._guns:
            bot, eco = self.bot, self.bot.economy
            if self._ways is None:
                self._ways = SafeWays(self._walk, bot.start_location)
            guns = [(x, y, reach, rate * config.WAY_SHARE) for x, y, reach, rate in self._guns]
            counts, patches = eco._patch_counts(), {}
            for patch, nexus in eco.patches_open().items():
                if self._quiet.get(nexus):
                    patches.setdefault(nexus, []).append(patch)
            guarded = self._guarded()
            bases = {t: (halls[t].position, shelter_seconds(0.0, sum(counts.get(p, 0) for p in ps) / len(ps), False, t in guarded)
                         + config.GUARD_BONUS) for t, ps in patches.items() if t in halls}
            fleeing = len(self.steered) + sum(1 for h in self._home.values() if not self._quiet.get(h, True))
            outermost = max((self._ways.seconds_home(h.position) for h in halls.values()), default=0.0)
            self._plans[wait] = self._ways.plan(guns, bases, max(config.LEAVE_MIN_CREW // 2, min(20, fleeing)), wait, outermost)
        return self._plans.get(wait)

    def _steer(self, halls: dict[int, Unit]) -> None:
        """Orders for the probes that cannot simply walk to work: from closed bases, and on a road that raiders reach now."""
        bot, eco, now = self.bot, self.bot.economy, self.bot.time
        workers = {w.tag: w for w in bot.workers if w.tag not in bot.reserved_workers}
        self.steered = {t: s for t, s in self.steered.items() if t in workers}
        if not self._guns:
            if self.steered and (now - self._guns_at > config.QUIET_SECONDS or not eco.closed):
                for tag in list(self.steered):
                    self._to_work(workers[tag], eco._best_patch(workers[tag].position))
            return
        self._guns_at = now
        for tag, w in workers.items():
            if tag not in self.steered:
                to = self._bound_for(w, halls)
                if to is None or to not in eco.closed and (w.distance_to(halls[to]) < config.ROAD_FAR
                                                           or self.way_is_safe(w.position, to)):
                    continue
                patch = self.shelter(w.position) if to in eco.closed else None
                if patch is not None and self.way_is_safe(w.position, eco.base_of(patch)):
                    eco.send(w, patch)       # another base is simply a walk away
                    continue
            self._send_off(w, halls)
        for w in bot.workers:
            where = _building_at(w, bot)
            if where is not None and not self.can_build(w.position, where):
                self._to_work(w, eco._best_patch(w.position))      # it would not get there. The next try is safer

    def _bound_for(self, w: Unit, halls: dict[int, Unit]) -> int | None:
        """The base a mining probe walks to or works at."""
        if not _mines(w):
            return None
        home = self._home.get(w.tag)
        if home not in halls and halls:      # its base fell: the game sends it to the next nexus by itself
            home = min(halls, key=lambda t: halls[t].distance_to(w))
        return home if home in halls else None

    def _send_off(self, w: Unit, halls: dict[int, Unit]) -> None:
        """One probe takes its next steps to safety, or goes back to work if it has arrived."""
        eco, plan = self.bot.economy, self._ways_now(halls)
        way = None if plan is None else plan.way(w.position)
        if way is None:              # nowhere to go: the economy finds something
            if w.tag in self.steered:
                self._to_work(w, eco._best_patch(w.position))
            return
        now, before = self.bot.time, self.steered.get(w.tag)
        since = now if before is None else before.since
        if way.goal is None and now - since > config.HIDE_LONGEST:
            work = self._ways_now(halls, wait=False).way(w.position)
            if work is not None and work.shot < config.HIDE_RISK:
                way = work
        if way.goal is not None:
            patch = self._patch_at(way.goal, w.tag)
            if patch is None:
                return
            if w.distance_to(halls[way.goal]) < config.ROAD_FAR or self.way_is_safe(w.position, way.goal):
                if before is None:
                    eco.send(w, patch)
                else:
                    self._to_work(w, patch)
                return
            eco.send(w, patch)
        else:
            eco.patch_of.pop(w.tag, None)
            eco.gas_of.pop(w.tag, None)
            if before is None or before.goal is not None:
                self.hid += 1
        if len(way.cells) < 2:
            if before is None or before.stop is not None:
                w.stop()
            self.steered[w.tag] = Steered(way.goal, None, since)
            return
        field = self._field_beyond(plan, way, None if before is None else before.field)
        if field is not None:
            # Probes on their way to mine walk through other units. With a move order they got stuck in the fight.
            stop = way.cells[-1]
            if before is None or before.field != field.tag or not w.orders:
                w.gather(field)
        else:
            stop = plan.next_stop(way)
            if before is None or before.stop is None or before.field or math.dist(before.stop, stop) > 2 or not w.orders:
                w.move(Point2(stop))
            else:
                stop = before.stop
        self.steered[w.tag] = Steered(way.goal, stop, since, None if field is None else field.tag)

    def _field_beyond(self, plan: Plan, way: Way, now: int | None = None) -> Unit | None:
        """A mineral field somewhere on the map that a probe reaches by walking the next part of this way first. now: the
        one it was sent to last."""
        if len(way.cells) <= config.GHOST_BRAKE:
            return None                # nearly there. It would run on
        ahead, found = way.cells[:config.GHOST_AHEAD + 1], []
        walked = sum(math.dist(a, b) for a, b in zip(ahead, ahead[1:]))
        (x, y), (ax, ay) = ahead[0], ahead[-1]
        for spot, dist in self._to_minerals.items():
            if not config.GHOST_AHEAD + 6 < dist[y][x] < math.inf or walked + dist[ay][ax] - dist[y][x] > 1.0 + 0.1 * walked:
                continue               # not there yet, or another way: a quick look, the next one takes longer
            key = x // 2, y // 2, spot
            if key not in self._headings:
                self._headings[key] = self._ways.heading(dist, (x, y))
            if plan.same_way(way, self._headings[key]) and (field := self._minerals_at(spot)) is not None:
                if field.tag == now:
                    return field
                found.append(field)
        return found[0] if found else None

    def _minerals_at(self, spot: tuple[float, float]) -> Unit | None:
        """Any mineral field of that base spot. They get new tags when they go out of sight, so this is looked up again."""
        if spot not in self._field_at:
            field = self.bot.mineral_field.closest_to(Point2(spot)) if self.bot.mineral_field else None
            self._field_at[spot] = field if field is not None and field.distance_to(Point2(spot)) < 10 else None
        return self._field_at[spot]

    def _patch_at(self, nexus: int, probe: int) -> int | None:
        """The patch this probe has at that base, or the emptiest one."""
        eco = self.bot.economy
        mine = eco.patch_of.get(probe)
        there = [p for p, n in eco.patches_open().items() if n == nexus]
        if mine in there:
            return mine
        counts = eco._patch_counts()
        return min(there, key=lambda p: (counts.get(p, 0), p), default=None)

    def _to_work(self, w: Unit, patch: int | None) -> None:
        """A steered probe is back in the hands of the economy."""
        eco = self.bot.economy
        self.steered.pop(w.tag, None)
        if patch is None:
            w.stop()
            return
        eco.send(w, patch)
        if w.is_carrying_resource:
            w(AbilityId.SMART, eco._base_of_patch[patch])
        else:
            w.gather(eco._minerals[patch])

    def _path(self, pos: Point2, to: int) -> tuple[float, list[tuple[int, int]]]:
        """Walking distance to that nexus, and the cells on the way."""
        far = self._distance(pos, to)
        if far >= 200.0:
            return far, []
        dist = self._fields[to]
        (x, y), h, w = nearest_walkable(self._walk, (int(pos.x), int(pos.y)), radius=8), len(dist), len(dist[0])
        cells = [(x, y)]
        while dist[y][x] > 0:
            nx, ny = min(((x + dx, y + dy) for dx, dy, _ in STEPS if 0 <= x + dx < w and 0 <= y + dy < h),
                         key=lambda n: dist[n[1]][n[0]])
            if dist[ny][nx] >= dist[y][x]:
                break
            x, y = nx, ny
            cells.append((x, y))
        return far, cells

    # ---------------------------------------------------------------- duck --
    def _duck(self, w: Unit, home: int) -> None:
        """One probe is being shot at: it goes to mine somewhere else, the rest carry on."""
        eco = self.bot.economy
        patch = self.shelter(w.position, leave=home)
        if patch is None:
            patch = self._far_patch(w, home)
        if patch is not None:
            self.ducked += 1
            eco.send(w, patch)

    def _far_patch(self, w: Unit, home: int) -> int | None:
        """No other base: the patch of this one that is furthest from the raiders, if they don't reach it."""
        eco = self.bot.economy
        raiders = self.raiders.get(home) or []
        best, best_gap = None, 1.0
        for patch, nexus in eco.patches_open().items():
            if nexus != home:
                continue
            p = eco.patch_position(patch)
            gap = min(p.distance_to(u) - RAID_REACH.get(u.type_id, u.ground_range) - u.radius for u in raiders)
            if gap > best_gap:
                best, best_gap = patch, gap
        return best

    # ----------------------------------------------------------------- log --
    def _log_close(self, tag: int, nexus: Unit, crew: int, stay: float, leave: float) -> None:
        line = self.lines[tag]
        kinds: dict[str, int] = {}
        for u in self.raiders[tag] or self.coming.get(tag, ()):
            kinds[u.type_id.name.lower()] = kinds.get(u.type_id.name.lower(), 0) + 1
        line.closed_at, line.lost, line.why = self.bot.time, 0, ", ".join(f"{n} {k}" for k, n in sorted(kinds.items()))
        if not self.raiders[tag] and tag in self.coming:
            line.why += " on the way"
        if crew:
            self.left += 1
            if self.raiders[tag]:
                self._flights.append(Flight(self.bot.time, tag, {u.tag: u.type_id for u in self.raiders[tag]}))
        log.info("[%s] %d probes leave the base at (%.0f, %.0f): %s would cost %.0f minerals, leaving %.0f",
                 self.bot.time_formatted, crew, *nexus.position, line.why or "a raid", stay, leave)

    def _log_open(self, tag: int, nexus: Unit) -> None:
        line = self.lines[tag]
        seconds = self.bot.time - line.closed_at
        self.history.append({"t": round(line.closed_at), "seconds": round(seconds, 1), "probes": line.crew,
                             "lost": line.lost, "why": line.why})
        log.info("[%s] probes go back to the base at (%.0f, %.0f) after %.0f s", self.bot.time_formatted, *nexus.position, seconds)


def _is_swarm(foes: list[Unit]) -> bool:
    """So many zerglings or zealots that all probes of the base have to fight them, or none."""
    return config.STAND_SWARM and sum(u.ground_range < 2 for u in foes) >= config.SWARM_FROM


class HiddenLurker(Point2):
    """A burrowed lurker that the game doesn't list (bot/buried.py), with what this file asks of a raider."""

    type_id = U.LURKERMPBURROWED
    is_flying = can_be_attacked = False
    radius, movement_speed = LURKER_RADIUS, 0.0

    def __new__(cls, spot: Spot) -> HiddenLurker:
        lurker = super().__new__(cls, spot.position)
        lurker.tag, lurker.ground_range = ("lurker", *spot.position), spot.reach
        return lurker


def _only_remembered(u: Unit) -> bool:
    """Is this where we last saw it, not where it is?

    Unit.is_snapshot does not tell: on the ladder's game version it asks whether we see the ground below the unit. That
    dropped a cloaked Banshee behind our mineral line for its first six seconds, and it killed three probes in them.
    """
    return u._proto.display_type == SNAPSHOT


def _mines(w: Unit) -> bool:
    """Is it on its way to or from work, or without orders? Not on its way to build something."""
    orders = [o.ability.id for o in w.orders]
    harvest = {AbilityId.HARVEST_GATHER, AbilityId.HARVEST_RETURN}
    return (not orders or orders[0] in harvest
            or orders[0] == AbilityId.MOVE and len(orders) > 1 and orders[1] in harvest | {AbilityId.SMART})


def _building_at(w: Unit, bot: BulwarkBot) -> Point2 | None:
    """Where this probe is about to build something."""
    if not w.orders or not w.orders[0].ability.id.name.startswith("PROTOSSBUILD"):
        return None
    where = w.orders[0].target
    if isinstance(where, int):        # an assimilator is ordered on its geyser
        geyser = bot.vespene_geyser.find_by_tag(where)
        return None if geyser is None else geyser.position
    return where


def _can_shoot(ours: Unit, enemy: Unit) -> bool:
    if enemy.is_flying:
        return ours.can_attack_air or ours.type_id == U.VOIDRAY
    return ours.can_attack_ground or ours.type_id == U.VOIDRAY
