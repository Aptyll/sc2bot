"""A cannon rush: look around our natural at once, kill what is not finished yet, then take the natural.

Why this exists (2026-12-24, practice games on three maps, research/early-rushes.md): our scout saw their forge and no gateway at
0:58. Nobody looked at our own natural. The first pylon stood there since 0:57, five cannons by 2:00. "Their main is too empty"
held our second nexus until 3:30, after that the cannons did, and it was started between 5:08 and 5:50. We had 25 probes at 5:00.

- **The read.** A Protoss forge started before 1:30, or a pylon or cannon beside our natural (bot/build_read.py, Signal.CANNONS).
  None of 22 Protoss opponents on the ladder did either, so it raises no false alarm there.
- **The look.** One probe walks around our natural until the nexus stands, one around the dark parts of our main for a while.
- **The strike.** A cannon starts with 30 of its 300 hit points and needs 29 s to finish. Right after it was placed eight
  probes kill it in two seconds, half finished in seven, and a finished pylon in fourteen. So eight go as soon as their first
  pylon is seen and are there when the first cannon is placed. `plan` picks the order in which they stand under fire for the
  shortest time, and nobody goes when that is too long.
- **Then only for cannons.** A pylon alone shoots at nobody. Going for each new one cost us 200 minerals of mining and them 100.
- **The natural** is started as soon as we have looked around there and no cannon is left, finished or not. The Cybernetics
  Core and a zealot come before it. With the nexus first (1:40 instead of 2:40) they had nobody to fear: on two of three maps
  five cannons were finished around it, 18 probes died there in one game, and we had 24 probes at 6:30 instead of 49.
- **The probe that looks** stays until the nexus is finished. A building that warps in sees hardly anything.
- **Units** do the same sums. Killing the pylon that powers three cannons is quicker than killing three cannons.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.build_read import PYLON_BESIDE_US, WORKERS, Signal, cannon_rush
from bot.layout import main_ground
from bot.per_step import per_step
from bot.wall import nearest_walkable

if TYPE_CHECKING:
    from bot.rush import RushDefense

log = logging.getLogger(__name__)

SECONDS = {U.PYLON: 18.0, U.PHOTONCANNON: 29.0}     # to warp in
HP = {U.PYLON: 400.0, U.PHOTONCANNON: 300.0}        # with shields; a new building has a tenth of it
POWER = 6.5                                         # from a pylon to the middle of what it powers
GUN_REACH = 8.6                                     # from the middle of a cannon to the middle of who it shoots at: range 7
GUN_DPS = 22.4
PROBE_DPS = 3.6                                     # on a building: 4.7 on paper, less for armor and for walking around it
PROBE_SPEED = 3.94
ZEALOT_SPEED = 3.15


# ------------------------------------------------------------------ pure --
@dataclass(frozen=True)
class Piece:
    """A pylon or a cannon of theirs next to us."""
    kind: U
    place: Point2
    hp: float                                       # now, with shields
    left: float = 0.0                               # seconds until it is finished
    dark: bool = False                              # a finished cannon without power: it shoots once a pylon is finished there

    @property
    def gun(self) -> bool:
        return self.kind == U.PHOTONCANNON

    @property
    def growth(self) -> float:
        """Hit points a second while it warps in."""
        return 0.9 * HP[self.kind] / SECONDS[self.kind] if self.left > 0 else 0.0


def dead_at(p: Piece, start: float, rate: float) -> float:
    """When it is gone if we do this much damage a second to it from `start` on. All times in seconds from now."""
    hp = p.hp + p.growth * min(start, p.left)
    left = max(0.0, p.left - start)
    net = rate - p.growth
    if left > 0:
        if net * left >= hp:
            return start + hp / net
        start, hp = start + left, hp - net * left   # it finishes first
    return start + hp / max(rate, 0.1)


def under_fire(order: Sequence[Piece], rate: float, walk: float, home: Point2 | None = None, gap: float = 6.0, pace: float = 0.0) -> float:
    """For how many seconds cannons shoot at us, summed over the cannons, if we kill these one after the other.

    A cannon shoots at who it can reach, once it is finished and as long as a finished pylon beside it stands. When we know of
    none, it is one that we have not seen. Probes stand beside their target, units with a `home` on that side of it, this `gap` away.
    pace: seconds a cell for those who have to walk up to each of them, through the reach of the cannons.
    """
    now, spans, dead, at = walk, [], {}, None
    for p in order:
        stand = p.place if home is None else p.place.towards(home, gap)
        dead[p] = dead_at(p, now + pace * (GUN_REACH - gap if at is None else at.distance_to(stand)), rate)
        spans.append((stand, now, dead[p]))
        now, at = dead[p], stand
    total = 0.0
    for gun in (p for p in order if p.gun):
        power = [p for p in order if not p.gun and p.place.distance_to(gun.place) <= POWER]
        if gun.dark and not power:
            continue
        since = max(gun.left, min((p.left for p in power), default=0.0))
        until = min(dead[gun], max((dead[p] for p in power), default=dead[gun]))
        total += sum(max(0.0, min(end, until) - max(start, since)) for stand, start, end in spans
                     if gun.place.distance_to(stand) <= GUN_REACH)
    return total


def plan(pieces: Sequence[Piece], rate: float, walk: float, home: Point2 | None = None, gap: float = 6.0,
         pace: float = 0.0) -> tuple[list[Piece], float]:
    """In which order to kill them, and for how many seconds their cannons will shoot at us meanwhile.

    Cannons first, the one that is finished first before the others: they are weakest now. Unless another order spares us
    some fire, for example the pylon that powers all of them.
    """
    guns = sorted((p for p in pieces if p.gun), key=lambda p: p.left)
    pylons = sorted((p for p in pieces if not p.gun), key=lambda p: (-sum(g.place.distance_to(p.place) <= POWER for g in guns), p.left))
    orders = [guns + pylons, pylons + guns]
    for first in guns + pylons:
        orders += [[first] + [p for p in rest if p is not first] for rest in orders[:2]]
    costs = [under_fire(order, rate, walk, home, gap, pace) for order in orders]
    best = min(range(len(orders)), key=lambda i: round(costs[i]))
    return orders[best], costs[best]


# -------------------------------------------------------------- the bot's --
class CannonWatch:
    def __init__(self, rush: RushDefense) -> None:
        self.rush = rush
        self.bot = rush.bot
        self.watchers: dict[str, int] = {}          # "natural" and "main": the probe that walks around there
        self.rounds: dict[str, list[Point2]] = {}
        self.ended = False
        self.strikes = 0                            # how often the probes went and came back
        self.goal: Unit | None = None               # what they, or units, are killing in this step
        self._at_it = {"probes": False, "units": False}    # who was at something in the step before...
        self._now = {"probes": False, "units": False}      # ...and who is in this one
        self._stop: dict[str, tuple[int, float]] = {}   # which stop of its round a watcher walks to, and since when
        self._sent: dict[str, int] = {}             # how many watchers went there: a dead one is replaced once
        self._ground: tuple[np.ndarray, np.ndarray] | None = None   # the building ground around our natural: xs, ys
        self._seen_at = np.zeros(0)                 # when each of those cells was last in view
        self._known: dict[tuple[int, int], tuple[float, Piece]] = {}    # place: when we last saw it, and how it was
        self._next_look = 0.0
        self._piece_at = -999.0                     # last time something of theirs stood there

    @property
    def rushed(self) -> bool:
        return config.CANNON_WATCH and self.bot.scouting.read.has(Signal.CANNONS)

    @property
    def only_a_pylon(self) -> bool:
        """We know of no forge and no cannon: maybe it is just there to be in the way of our nexus."""
        return self.rushed and cannon_rush(self.bot.scouting.snapshot()) == PYLON_BESIDE_US

    def step(self) -> None:
        """Once per step: remember what we see of theirs, and keep the watchers walking."""
        bot = self.bot
        self._at_it, self._now, self.goal = self._now, {"probes": False, "units": False}, None
        if not config.CANNON_WATCH or self.ended or bot.scouting.scout.walk is None:
            return
        self._note()
        if not self.rushed:
            self._send_home("natural", "main")
            self.ended = bot.time > config.CANNON_UNTIL
            return
        self._mark_seen()
        if bot.townhalls.ready.amount < 2:
            self._walk_round("natural")
        else:
            self._send_home("natural")
        if bot.time < config.CANNON_MAIN_UNTIL and not self.pieces():
            self._walk_round("main")
        else:
            self._send_home("main")

    # ------------------------------------------------------------ looking --
    def _note(self) -> None:
        """What is in view: the game tells no hit points, progress or power of what we only remember."""
        for s in self.bot.enemy_structures:
            if s.type_id in SECONDS and not s.is_snapshot:
                left = (1.0 - s.build_progress) * SECONDS[s.type_id]
                self._known[s.position.rounded] = (self.bot.time, Piece(
                    s.type_id, s.position, s.health + s.shield, left, s.type_id == U.PHOTONCANNON and s.is_ready and not s.is_powered))

    def _mark_seen(self) -> None:
        bot = self.bot
        if bot.natural is None or bot.time < self._next_look:
            return
        self._next_look = bot.time + 0.35
        if self._ground is None:                    # where a pylon or cannon can stand around our natural
            scout = bot.scouting.scout
            near = scout.distances(bot.natural)
            ys, xs = np.nonzero(scout.place & (near >= 0) & (near <= config.CANNON_LOOK))
            self._ground = xs, ys
            self._seen_at = np.full(len(xs), -999.0)
        xs, ys = self._ground
        self._seen_at[bot.state.visibility.data_numpy[ys, xs] == 2] = bot.time

    def _plan_round(self, name: str) -> list[Point2]:
        from bot.early_scout import tour

        bot = self.bot
        scout = bot.scouting.scout
        if name == "natural":
            if bot.natural is None or self._ground is None:
                return []
            center, ground = bot.natural, set(zip(*(a.tolist() for a in self._ground)))
        else:
            center = bot.start_location
            dark = bot.state.visibility.data_numpy != 2
            ground = {c for c in main_ground(scout.place, tuple(center)) if dark[c[1], c[0]]}
        near = scout.distances(center)
        walk = scout.walk & (near >= 0) & (near <= config.CANNON_LOOK + 30)
        start = nearest_walkable(walk, (int(center.x), int(center.y)), radius=8)
        return tour(walk, ground, start, share=0.95, most=8, least=6) if start is not None else []

    def _walk_round(self, name: str) -> None:
        bot = self.bot
        scout = bot.scouting.scout
        if name not in self.rounds:
            self.rounds[name] = self._plan_round(name)
        stops = self.rounds[name]
        probe = bot.workers.find_by_tag(self.watchers.get(name, -1))
        if probe is None:
            bot.reserved_workers.discard(self.watchers.pop(name, -1))
            if not stops or self._sent.get(name, 0) >= 2:
                return
            probe = bot.economy.pick_worker(stops[0])
            if probe is None:
                return
            self.watchers[name] = probe.tag
            bot.reserved_workers.add(probe.tag)
            self._sent[name] = self._sent.get(name, 0) + 1
            self._stop[name] = (0, bot.time + probe.distance_to(stops[0]) / PROBE_SPEED)
            log.info("[%s] cannon rush: a probe looks around our %s, %d stops", bot.time_formatted, name, len(stops))
        at, since = self._stop[name]
        if probe.distance_to(stops[at]) < 1.5 or bot.time - since > config.CANNON_STOP_SECONDS:
            at = (at + 1) % len(stops)
            self._stop[name] = (at, bot.time)
        scout.drive(probe, stops[at], scout.threats(probe))

    def _send_home(self, *names: str) -> None:
        for name in names:
            tag = self.watchers.pop(name, None)
            self.bot.reserved_workers.discard(tag)
            probe = self.bot.workers.find_by_tag(tag) if tag is not None else None
            if probe is not None:
                probe.stop()                        # back to mining in the next step

    # ------------------------------------------------------- what is there --
    def _beside_us(self, where: Point2) -> bool:
        bot = self.bot
        if any(n.distance_to(where) < config.CANNON_NEAR_BASE for n in bot.townhalls):
            return True
        return bot.natural is not None and where.distance_to(bot.natural) < config.CANNON_NEAR_NATURAL

    @per_step
    def pieces(self) -> list[tuple[Unit, Piece]]:
        """Their pylons and cannons next to our bases and our natural, whether we have taken it or not, as they must be now."""
        now, out = self.bot.time, []
        for s in self.bot.enemy_structures.of_type(set(SECONDS)):
            if self._beside_us(s.position):
                at, p = self._known.get(s.position.rounded, (now, Piece(s.type_id, s.position, HP[s.type_id])))
                hp = min(HP[p.kind], p.hp + p.growth * min(now - at, p.left))
                out.append((s, Piece(p.kind, p.place, hp, max(0.0, p.left - (now - at)), p.dark)))
        return out

    def natural_is_free(self) -> bool:
        """We have just looked around our natural, and no cannon of theirs stands beside us, finished or not, or we are killing
        the last ones. Waiting for a moment without any cost us a minute: one builder placed the next for as long as he had money.
        """
        if self.goal is None and any(p.gun and not self._up_in_our_main(p.place) for _, p in self.pieces()):
            return False
        return (len(self._seen_at) > 0
                and float((self._seen_at >= self.bot.time - config.CANNON_LOOK_FRESH).mean()) >= config.CANNON_LOOK_SHARE)

    def _up_in_our_main(self, where: Point2) -> bool:
        """And too far from our natural to shoot at a nexus there. With cannons in our main a second base is what we live from."""
        bot = self.bot
        if not config.CANNON_NEST or bot.natural is None or where.distance_to(bot.natural) < config.GUN_REACH_NEXUS + 2:
            return False
        return abs(bot.get_terrain_z_height(where) - bot.get_terrain_z_height(bot.start_location)) < 1

    def bases_under_fire(self) -> set[int]:
        """Our nexuses where finished cannons reach part of the mineral line. The probes work elsewhere: nobody ran from cannons,
        and 18 of 24 died at a natural that was finished before them."""
        bot = self.bot
        guns = [p.place for _, p in self.pieces() if p.gun and p.left <= 0 and not p.dark] if self.rushed else []
        out = set()
        for nexus in bot.townhalls.ready if guns else ():
            fields = [m.position.towards(nexus, 1.5) for m in bot.mineral_field.closer_than(10, nexus)]
            hit = sum(any(g.distance_to(f) < GUN_REACH for g in guns) for f in fields)
            if fields and hit >= config.CANNON_LINE * len(fields):
                out.add(nexus.tag)
        return out

    def _guarded(self, spot: Point2) -> bool:
        """By units, not only by cannons."""
        return self.rush.army.enemy_fighters().exclude_type(WORKERS).closer_than(8, spot).amount >= 2

    # ------------------------------------------------------- killing it --
    def jobs(self, room: int) -> list[tuple[Unit, int]]:
        """What the probes go for, and how many of them. Nobody if their cannons would shoot at them for too long."""
        order, fire, probes = self._probe_plan(room)
        before = self._at_it["probes"]
        if not order or fire > (config.CANNON_FIRE_ON if before else config.CANNON_FIRE) or self._guarded(order[0].place):
            if before:
                self.strikes += 1
                log.info("[%s] cannon rush: the probes go back to work, %d buildings left there", self.bot.time_formatted, len(self.pieces()))
            return []
        if not before:
            log.info("[%s] cannon rush: %d probes go for %d buildings, a %s first, %.0f s under fire", self.bot.time_formatted, probes,
                     len(order), order[0].kind.name, fire)
        self._now["probes"] = True
        self.goal = next(s for s, p in self.pieces() if p is order[0])
        builders = self.bot.enemy_units.of_type(WORKERS).closer_than(9, self.goal) if probes >= config.CANNON_PROBES_FIRST else None
        if builders:                                # one keeps the builder running
            return [(self.goal, probes - 1), (builders.closest_to(self.goal), 1)]
        return [(self.goal, probes)]

    def _probe_plan(self, room: int) -> tuple[list[Piece], float, int]:
        """The order, the seconds under fire, and how many probes: as few as get it done without being shot at."""
        bot, army = self.bot, self.rush.army
        there = [p for _, p in self.pieces()]
        members = bot.workers.tags_in(army.worker_defenders)
        if not there or room < config.CANNON_PROBES_LEAST or not bot.townhalls:
            return [], 0.0, 0
        middle = Point2.center([p.place for p in there])
        units = sum(u.ground_dps for u in army.units().closer_than(10, middle))
        least = config.CANNON_PROBES_LEAST
        if not any(p.gun for p in there):
            # Only pylons. The first time cannons are about to follow. Later on only one that is in the way of our nexus, or that
            # the probes who are already there can finish quickly.
            blocks = bot.macro.bases < 2 and any(p.place.distance_to(bot.natural or middle) < 4 for p in there)
            quick = self._at_it["probes"] and dead_at(min(there, key=lambda p: p.hp), 0.0, members.amount * PROBE_DPS + units) <= config.CANNON_FINISH
            if self.strikes and not blocks and not quick:
                return [], 0.0, 0
            least = min(room, config.CANNON_PROBES_FIRST)
        if self._at_it["probes"]:                   # who is there stays until it is over: half of them needed three times as long
            least = max(least, min(room, members.amount))
        walk = max(0.0, (members or bot.townhalls).closest_distance_to(middle) - 3.0) / PROBE_SPEED
        best = None
        for n in range(least, max(least, min(room, config.CANNON_PROBES)) + 1, 2):
            order, fire = plan(there, n * PROBE_DPS + units, walk)
            if best is None or fire < best[1] - 0.5:
                best = order, fire, n
            if fire <= 0.5:
                break
        return best

    def units_go(self, army: Units) -> bool:
        """Units help the probes, or kill alone what those leave standing, as long as that costs little. True if they do."""
        if self.goal is not None:
            self._now["units"] = self._at_it["units"]
            self._send(army)
            return bool(army)
        before = self._at_it["units"]
        there = self.pieces() if self.rushed else []
        army = army.filter(lambda u: u.ground_dps > 0)
        if not there or not army:
            return False
        middle = Point2.center([p.place for _, p in there])
        # Zealots walk up to it, and between two pylons only a few find room beside it. Counted like Stalkers, eight of them against three
        # cannons looked like 15 s under fire. They killed one, and all of them died.
        melee = sorted((u.ground_dps for u in army if u.ground_range < 3), reverse=True)
        rate = 0.9 * (sum(u.ground_dps for u in army if u.ground_range >= 3) + sum(melee[:config.CANNON_ROOM]))
        gap, pace = (1.5, 1 / ZEALOT_SPEED) if melee else (6.0, 0.0)
        order, fire = plan([p for _, p in there], rate, army.center.distance_to(middle) / 4.0, army.center, gap, pace)
        health = sum(u.health + u.shield for u in army)
        if not self.rush.nest.storming and (fire * GUN_DPS > (config.CANNON_UNITS_ON if before else config.CANNON_UNITS) * health
                                            or self._guarded(order[0].place)):
            # Nobody leaves one that falls in a moment: three Stalkers without a scratch walked away from a cannon with 7 hit points, and
            # it had its shields back when they came again.
            order = [p for p in order if before and p.hp < config.CANNON_LAST_BLOW * rate]
            if not order:
                return False
        if not before:
            log.info("[%s] cannon rush: %d units go for %d buildings, a %s first, %.0f s under fire", self.bot.time_formatted, army.amount,
                     len(there), order[0].kind.name, fire)
        self._now["units"] = True
        self.goal = next(s for s, p in there if p is order[0])
        self._send(army)
        return True

    def _send(self, army: Units) -> None:
        """Everybody for that building, and for those of their units who are in reach on the way. But who shoots takes the worker that places
        them once he is near: he sat between his own pylons where no probe reached him and placed 14 cannons in two minutes, and ten of our
        probes did nothing else but kill those."""
        builders = self.bot.enemy_units.of_type(WORKERS).closer_than(9, self.goal)
        foes = [e for e in self.rush.army.enemy_fighters() if e.type_id not in WORKERS and e.can_be_attacked and not e.is_flying]

        def gap(u: Unit, e: Unit) -> float:
            return u.distance_to(e) - u.radius - e.radius - u.ground_range

        for u in army:
            shoots = u.ground_range > 2
            near = [e for e in foes if gap(u, e) < (0.0 if shoots else config.CANNON_MELEE_STEP)]
            near = near or [b for b in builders if shoots and gap(u, b) < config.CANNON_BUILDER_STEP]
            u.attack(min(near, key=u.distance_to) if near else self.goal)

    def among_themselves(self, threats: Units, army: Units) -> bool:
        """The only enemies near are a few beside those buildings: our units deal with them on the way. Otherwise a Stalker with 3 hit points
        between their pylons turned seven of ours round five times: seen, too far from our place, back, out of sight, forward again."""
        there = [p.place for _, p in self.pieces()] if self.rushed else []
        return (all(any(e.position.distance_to(p) < config.CANNON_AMONG for p in there) for e in threats)
                and self.rush.army.value(threats) < config.CANNON_FEW * self.rush.army.value(army))
