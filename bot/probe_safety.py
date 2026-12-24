"""Probes leave a mineral line that is being shot up, mine at a quiet base, and come back when it is over.

Why: until 2026-12-24 no probe ever left its patch, whatever was shooting at it. In 63 ladder games the enemy killed
2,653 of our probes, and for two out of three another base of ours was quiet at that very moment. One Banshee
killed 28 in 52 seconds. A marine and SCV rush killed all 37 while our stalkers were winning the fight.

There are two answers, and the choice is made in minerals (`raid_cost`):

- Leave: when the raid would kill more than the walk costs, the whole mineral line empties. Everybody mines at the
  quiet base they reach soonest. Three or four probes on a patch earn little, but they live.
- Duck: a lone weak unit must not stop a base. Only the probe it hits runs, the others keep mining.

This module decides which bases are closed and which probes duck. bot/economy.py does the walking, because it owns
the probes' orders. Probes in `bot.reserved_workers` (scouts, builders, probes pulled into a fight) are left alone.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from sc2.constants import IS_LIGHT, IS_MECHANICAL, TARGET_GROUND
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit

from bot import config
from bot.army import DPS_FACTOR
from bot.build_read import WORKERS
from bot.split import STEPS, walk_distance
from bot.wall import nearest_walkable
from bot.wall_planner import _walk_grid

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

PROBE_HP = 40.0                   # 20 shields and 20 health
PROBE_SPEED = 3.94
GAME_SPEED = 1.4                  # the game data counts in "normal" seconds, bot.time in "faster" ones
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
}
RAID_REACH = {
    U.ORACLE: 4.0, U.VOIDRAY: 6.0, U.LIBERATORAG: 12.0, U.BANELING: 2.0, U.WIDOWMINE: 5.0, U.WIDOWMINEBURROWED: 5.0,
    U.DISRUPTOR: 8.0, U.DISRUPTORPHASED: 2.5, U.HIGHTEMPLAR: 8.0,
}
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
    return min(rate * seconds, crew * config.PROBE_WORTH)


def leave_cost(crew: int, rate: float, fast_share: float, seconds: float, walk: float, chased: bool) -> float:
    """What it costs, in minerals, if every probe of a base leaves for another one, `walk` seconds away.

    They mine nothing on the way there and back, and little in between because the other base is full. The raiders
    still get some of them, more if they are faster than a probe (fast_share: how much of `rate` those do).
    `chased`: the probes ran a moment ago and the raiders came after them. Running again only helps for as long as
    they need to catch up.
    """
    mining = max(crew, config.LEAVE_MIN_CREW) * config.PROBE_MINES
    if chased:
        shot = seconds * (config.CHASE_KILLS + (config.CHASE_KILLS_FAST - config.CHASE_KILLS) * fast_share)
        idle = seconds
    else:
        shot = min(seconds, config.EXPOSED_SECONDS + (config.EXPOSED_FAST - config.EXPOSED_SECONDS) * fast_share)
        idle = 2 * min(walk, seconds) + config.CROWDED_LOSS * max(0.0, seconds - walk)
    return mining * idle + min(rate * shot, 0.6 * crew * config.PROBE_WORTH)


def bases_to_close(stay: dict[int, float], leave: dict[int, float], closed: set[int]) -> set[int]:
    """Which mineral lines to empty, given what staying and leaving cost at each base.

    The base where staying is cheapest is always kept: the probes have to go somewhere. A line that is closed
    already opens again at a much lower cost than it takes to close it, or the probes would turn around all the time.
    """
    if len(stay) < 2:
        return set()
    refuge = min(stay, key=lambda b: (stay[b], b in closed))
    out = set()
    for base, cost in stay.items():
        price = leave[base] * (config.REOPEN_SHARE if base in closed else 1.0)
        if base != refuge and cost - stay[refuge] > price:
            out.add(base)
    return out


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
    spots: list[tuple[float, float]] = field(default_factory=list)
    height: float = 0.0
    seen_at: float = -99.0        # a raider was in reach
    since: float = -99.0          # this raid began
    raiders: set[int] = field(default_factory=set)     # tags seen in this raid that did not die
    hit_at: float = -99.0         # a probe working here was hurt
    closed_at: float = -99.0
    crew: int = 0                 # probes working here (when it closed)
    lost: int = 0
    why: str = ""


class ProbeSafety:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.lines: dict[int, Line] = {}
        self._hp: dict[int, float] = {}
        self._walk = None                                    # walkable cells of the map
        self._fields: dict[int, list[list[float]]] = {}      # nexus tag -> walking distance to it from everywhere
        self._roads: dict[tuple[int, int], tuple[float, bool]] = {}
        self._guards: set[int] | None = None
        self._weapon_dps: dict[U, float] = {}
        self._home: dict[int, int] = {}                      # probe tag -> nexus it works at
        self.raiders: dict[int, list[Unit]] = {}             # nexus tag -> enemies in reach of its mineral line
        self._left_at = -99.0
        self.left = 0             # times a mineral line was emptied
        self.ducked = 0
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
        hurt = self._hurt()
        near = self._raiders_near(halls)
        now = bot.time
        self.raiders = {}
        stay: dict[int, float] = {}
        leave: dict[int, float] = {}
        for tag in halls:
            line = self.lines[tag]
            is_closed = tag in eco.closed
            close = self._in_reach(line, near, config.RAID_MARGIN if is_closed else 0.0)
            self.raiders[tag] = close
            if close:
                if now - line.seen_at > config.QUIET_SECONDS:
                    line.since, line.raiders = now, set()
                line.seen_at = now
                line.raiders |= {u.tag for u in close}
            if is_closed:
                self.closed_seconds += config.RAID_CHECK_FRAMES / 22.4
            else:
                line.crew = sum(1 for b in self._home.values() if b == tag)
            rate, fast_share, seconds = self._judge(line, close)
            chased = now - self._left_at < config.CHASE_SECONDS and not is_closed
            stay[tag] = stay_cost(line.crew, rate, seconds)
            leave[tag] = leave_cost(line.crew, rate, fast_share, seconds, self._walk_seconds(tag, halls), chased)
            if is_closed and line.raiders and now - line.seen_at < config.QUIET_SECONDS:
                # Out of sight a moment ago is not gone. Still the better place if everywhere else is worse.
                stay[tag] = max(stay[tag], leave[tag] / 2, config.LEAVE_MIN_CREW * config.PROBE_WORTH / 2)
        closed = bases_to_close(stay, leave, eco.closed & halls.keys())
        for tag in closed - eco.closed:
            self._log_close(tag, halls[tag], stay[tag], leave[tag])
        for tag in (eco.closed & halls.keys()) - closed:
            self._log_open(tag, halls[tag])
        eco.closed = closed
        eco.raided = {t for t in halls if self.raiders[t] and t not in closed}
        self._roads, self._guards = {}, None
        for w in hurt:
            home = self._home.get(w.tag)
            if home in eco.raided:
                self._duck(w, home)

    def _new_line(self, nexus: Unit) -> Line:
        bot = self.bot
        if self._walk is None:
            self._walk = _walk_grid(bot)
        self._fields[nexus.tag] = walk_distance(self._walk, nexus.position)     # about 0.1 s, once per base
        fields = [r.position for r in bot.mineral_field.closer_than(10, nexus)]
        fields += [r.position for r in bot.vespene_geyser.closer_than(10, nexus)]
        return Line(spots=[(p.x, p.y) for p in fields], height=bot.get_terrain_z_height(nexus.position))

    def _walk_seconds(self, tag: int, halls: dict[int, Unit]) -> float:
        """How long the walk to the nearest other base is."""
        others = [self._distance(halls[tag].position, t) for t in halls if t != tag]
        return min(others, default=60.0) / PROBE_SPEED

    def _distance(self, pos: Point2, to: int) -> float:
        dist = self._fields.get(to)
        c = None if dist is None else nearest_walkable(self._walk, (int(pos.x), int(pos.y)), radius=8)
        return 200.0 if c is None or math.isinf(dist[c[1]][c[0]]) else dist[c[1]][c[0]]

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

    def _hurt(self) -> list[Unit]:
        """Mining probes that lost shields or health since the last look."""
        now, before, out = self.bot.time, self._hp, []
        self._hp = {}
        for w in self.bot.workers:
            hp = w.health + w.shield
            self._hp[w.tag] = hp
            home = self._home.get(w.tag)
            if home is not None and hp < before.get(w.tag, hp) - 0.5 and w.tag not in self.bot.reserved_workers:
                self.lines[home].hit_at = now
                out.append(w)
        return out

    def on_probe_lost(self, tag: int) -> None:
        home = self._home.pop(tag, None)
        self._hp.pop(tag, None)
        if home in self.lines:
            self.lines[home].hit_at = self.bot.time
            self.lines[home].lost += 1

    def on_unit_destroyed(self, tag: int) -> None:
        for line in self.lines.values():
            line.raiders.discard(tag)

    # ------------------------------------------------------------- raiders --
    def _raiders_near(self, halls: dict[int, Unit]) -> list[tuple[Unit, float, float]]:
        """Enemies near our bases that kill probes: (unit, how far they reach within a second, dps)."""
        out = []
        spots = [(h.position.x, h.position.y) for h in halls.values()]
        for u in self.bot.enemy_units:
            if u.is_snapshot or u.is_hallucination or u.type_id in WORKERS:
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

    def _judge(self, line: Line, close: list[Unit]) -> tuple[float, float, float]:
        """(worth of the probes these raiders kill per second, share of it done by fast ones, how long it will go on)."""
        if not close:
            return 0.0, 0.0, 0.0
        now = self.bot.time
        worth = config.PROBE_WORTH / PROBE_HP
        dps = {u.tag: self._dps(u) for u in close}
        if sum(dps.values()) * worth < config.RAID_MIN_RATE:
            return 0.0, 0.0, 0.0        # too weak to stop a base: only ducking
        hit = now - line.hit_at < config.RAID_EVIDENCE_SECONDS

        def rate(units: list[Unit]) -> float:
            """Tanks, liberators and the like mostly shoot at something else: they count once they do hit probes."""
            total = 0.0
            for u in units:
                far = RAID_REACH.get(u.type_id, u.ground_range) >= config.RAID_FAR_REACH
                total += dps[u.tag] * (1.0 if hit else 0.0 if far else config.RAID_UNPROVEN)
            return total * worth

        fast = [u for u in close if u.movement_speed * GAME_SPEED > PROBE_SPEED * 1.1]
        ours = self._defenders(close)
        seen = [u for u in close if u.can_be_attacked and any(_can_shoot(o, u) for o, _ in ours)]
        tags = {u.tag for u in seen}
        total = rate(close)
        if rate([u for u in close if u.tag not in tags]) >= config.RAID_MIN_RATE * config.RAID_UNPROVEN:
            seconds = config.RAID_SECONDS            # part of it cannot be stopped by what we have there
        else:
            army = self.bot.army
            them = army._side(seen, [o for o, _ in ours])
            us = [(arrives, side.dps * GAME_SPEED, side.hp) for o, arrives in ours if (side := army._side([o], seen)).dps > 0]
            seconds = min(config.RAID_SECONDS, seconds_to_win(us, them.dps * GAME_SPEED, them.hp))
        # The longer it has been going on, the longer it will: fights take longer than the plain numbers say.
        seconds = max(seconds, min(config.RAID_SECONDS, (now - line.since) / 2))
        return total, rate(fast) / total if total else 0.0, seconds

    def _defenders(self, close: list[Unit]) -> list[tuple[Unit, float]]:
        """(unit of ours, seconds until it can shoot at the closest raider), for everyone who can be here soon."""
        bot = self.bot
        ours = [u for u in bot.units if u.type_id in FIGHTERS and not u.is_hallucination]
        ours += [w for w in bot.workers if w.tag in bot.army.worker_defenders]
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
            walk, cells = self._path(pos, to)
            enemies = [u.position for us in self.raiders.values() for u in us]
            risky = any(math.dist(c, pos) > 6 and min(math.dist(c, e) for e in enemies) < 5 for c in cells[::3]) if enemies else False
            self._roads[key] = (walk, risky)
        return self._roads[key]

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
    def _log_close(self, tag: int, nexus: Unit, stay: float, leave: float) -> None:
        line = self.lines[tag]
        kinds: dict[str, int] = {}
        for u in self.raiders[tag]:
            kinds[u.type_id.name.lower()] = kinds.get(u.type_id.name.lower(), 0) + 1
        line.closed_at, line.lost, line.why = self.bot.time, 0, ", ".join(f"{n} {k}" for k, n in sorted(kinds.items()))
        self.left += 1
        self._left_at = self.bot.time
        log.info("[%s] %d probes leave the base at (%.0f, %.0f): %s would cost %.0f minerals, leaving %.0f",
                 self.bot.time_formatted, line.crew, *nexus.position, line.why or "a raid", stay, leave)

    def _log_open(self, tag: int, nexus: Unit) -> None:
        line = self.lines[tag]
        seconds = self.bot.time - line.closed_at
        self.history.append({"t": round(line.closed_at), "seconds": round(seconds, 1), "probes": line.crew,
                             "lost": line.lost, "why": line.why})
        log.info("[%s] probes go back to the base at (%.0f, %.0f) after %.0f s", self.bot.time_formatted, *nexus.position, seconds)


def _can_shoot(ours: Unit, enemy: Unit) -> bool:
    if enemy.is_flying:
        return ours.can_attack_air or ours.type_id == U.VOIDRAY
    return ours.can_attack_ground or ours.type_id == U.VOIDRAY
