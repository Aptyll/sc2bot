"""Recon: always know where the enemy is, and keep their air off our probes.

Two jobs, both about information:

1. **Hallucinated phoenix rotation.** Sentries cast Hallucination (phoenix) as soon as one has the
   energy, staggered so a fresh phoenix takes over before the last one fades: with three sentries
   that is about one in the air at all times. Each scout picks the most useful place to look
   (where their army was last seen, spots where tanks or a contain would set up on our bases, their
   bases and the bases they are likely to take next, their main), flies in until it gets shot,
   backs out to the edge of their anti-air range and moves on. Everything it sees goes into
   bot/scouting.py memory, which feeds the build read and the army's positioning.

2. **Phoenix guards.** Two real phoenixes patrol our mineral lines and the map edges next to our
   bases (where drops fly in). They chase mutalisks, medivacs, liberators, oracles, warp prisms,
   banshees and overlords near our bases, as long as the enemy anti-air around the target is not
   too much for them, and pull the army over when a drop lands.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.build_read import LIFTED
from bot.build_read import TOWNHALLS as TOWNHALLS_SET
from bot.scouting import SIEGE_UNITS as SIEGE_TYPES

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

# Anti-air that the API does not report as a weapon (the marines are inside), with its effective range.
HIDDEN_AIR_RANGE = {U.BUNKER: 7.0}
# Enemy flyers the guards hunt near our bases. Overlords too: vision, drops and creep for the enemy.
GUARD_TARGETS = {
    U.MUTALISK, U.MEDIVAC, U.LIBERATOR, U.LIBERATORAG, U.ORACLE, U.WARPPRISM, U.WARPPRISMPHASING,
    U.BANSHEE, U.OVERLORD, U.OVERLORDTRANSPORT, U.OVERSEER, U.VIKINGFIGHTER, U.PHOENIX, U.RAVEN,
}
# Air units that beat a couple of phoenixes outright: watch and call the army, don't engage.
GUARD_AVOID = {U.CARRIER, U.BATTLECRUISER, U.TEMPEST, U.THOR, U.THORAP, U.CORRUPTOR, U.VOIDRAY}


@dataclass
class ScoutJob:
    target: Point2
    kind: str
    since: float


class Recon:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.born: dict[int, float] = {}            # hallucination tag -> time first seen
        self.jobs: dict[int, ScoutJob] = {}
        self.role: dict[int, str] = {}              # hallucination tag -> 'recon' (their side) or 'watch' (routes)
        self.last_hp: dict[int, float] = {}
        self.hurt_until: dict[int, float] = {}
        self.poi_seen: dict[tuple[int, int], float] = {}
        self.looks: list[tuple[Point2, float]] = []  # where scouts looked in the last seconds, and when
        self._saw_group = -math.inf                  # when a scout last looked at a group of theirs from close by
        self._main_looks: tuple[Point2, list[Point2]] | None = None  # their main, and where to look at it from
        self._next_freshness = 540.0
        self.last_cast = -math.inf
        self.casts = 0
        self.lifetimes: list[float] = []
        self.coverage_samples = 0                    # steps after the first cast...
        self.covered_samples = 0                     # ...with at least one scout alive
        self.scout_samples = 0                       # scout-steps, and how many of them over the enemy half
        self.scout_enemy_half = 0
        self.target_kinds: dict[str, int] = {}
        self.fresh_samples = self.fresh_bases = self.fresh_army = 0
        # Guards
        self.guard_route: dict[int, list[Point2]] = {}
        self.guard_kills = 0
        self._sky: dict[Point2, float] = {}          # grid over the whole map -> when last seen, to find lifted buildings
        self.alert: Point2 | None = None             # where the guards want the army
        self.alert_until = 0.0

    # ------------------------------------------------------------ queries --
    def hallucinations(self) -> Units:
        return self.bot.units(U.PHOENIX).filter(lambda u: u.is_hallucination)

    def guards(self) -> Units:
        """Real phoenixes on defence. Extra ones belong to the hunting group (bot/hunters.py)."""
        return self.bot.hunters.guards()

    def coverage(self) -> float | None:
        """Share of the time since the first cast that at least one scout was in the air."""
        if not self.coverage_samples:
            return None
        return self.covered_samples / self.coverage_samples

    def on_unit_destroyed(self, tag: int) -> None:
        self.jobs.pop(tag, None)
        self.role.pop(tag, None)
        self.last_hp.pop(tag, None)
        self.hurt_until.pop(tag, None)
        self.guard_route.pop(tag, None)

    def _give_roles(self, scouts: Units) -> None:
        """New hallucinations look at the enemy's side ('recon'). With one already doing that, the next one watches
        the counterattack routes, but only from the 4th sentry on: with three, every second scout was a watcher and
        their main went unseen for up to 100 s at a time."""
        for ph in scouts:
            if ph.tag in self.born:
                continue
            self.born[ph.tag] = self.bot.time
            others = [self.role.get(t) for t in scouts.tags if t != ph.tag]
            spare = not config.MAIN_LOOKS or self.bot.units(U.SENTRY).amount >= config.WATCH_FROM_SENTRIES
            self.role[ph.tag] = "watch" if spare and "recon" in others and "watch" not in others else "recon"

    def step(self) -> None:
        scouts = self.hallucinations()
        now = self.bot.time
        self._give_roles(scouts)
        # Hallucinations that time out may not raise a death event: notice them by absence.
        for tag in [t for t in self.born if t not in scouts.tags]:
            life = now - self.born.pop(tag)
            self.lifetimes.append(life)
            log.info("[%s] hallucination lived %.1fs", self.bot.time_formatted, life)
            self.on_unit_destroyed(tag)
        if self.casts:
            self.coverage_samples += 1
            self.covered_samples += 1 if scouts else 0
        for ph in scouts:
            self.scout_samples += 1
            self.scout_enemy_half += 1 if self.enemy_side(ph.position) else 0
        self._freshness()
        self._cast(scouts)
        for ph in scouts:
            self._scout(ph)
        self._guard()

    def _freshness(self) -> None:
        """From 9:00, once a second: is every known enemy base seen within 60 s and their army within 30 s?
        (What bot/strike.py needs before it launches.)"""
        bot = self.bot
        now = bot.time
        if now < self._next_freshness:
            return
        self._next_freshness = now + 0.95  # by the clock: at normal game speed steps skip loops
        halls = [s for s in bot.scouting.structures.values() if s.type_id in TOWNHALLS_SET]
        self.fresh_samples += 1
        if halls and all(now - s.last_seen <= 60 for s in halls):
            self.fresh_bases += 1
        cluster = bot.scouting.enemy_army_cluster(max_age=600.0)
        if cluster is not None and now - cluster[2] <= 30:
            self.fresh_army += 1

    # -------------------------------------------------------------- casting --
    def _cast(self, scouts: Units) -> None:
        bot = self.bot
        if bot.time < config.HALLUCINATION_FIRST_TIME or bot.gate.saves_energy():
            return
        sentries = bot.units(U.SENTRY).ready.filter(lambda s: not s.is_hallucination)
        if not sentries:
            return
        # Stagger: with n sentries a cast every duration/n keeps one phoenix up and spreads the energy use.
        since = bot.time - self.last_cast
        # Spacing is set by energy, not a timer: n sentries regain 75 energy every 75 / (regen * n) seconds
        # between them, so casting at that rate (as soon as the next one is due) never starves the rotation
        # and never bunches casts up. Shorter than the 43 s lifetime from 2 sentries on: always one up.
        energy_gap = config.HALLUCINATION_ENERGY / (config.SENTRY_ENERGY_REGEN * sentries.amount)
        gap = max(config.HALLUCINATION_MIN_GAP, min(0.85 * config.HALLUCINATION_DURATION, energy_gap))
        if scouts and since < gap:
            return
        if since < config.HALLUCINATION_MIN_GAP:
            return
        # Energy split with Guardian Shield: from 2 sentries on, a cast only happens if another sentry still
        # holds 75 energy (or the caster keeps 75 after casting), so a fight always finds one shield ready.
        # In steady state this costs no scouting: the reserve is built once, then regen pays for the casts.
        # In a fight the caster itself also keeps 75.
        reserve = config.GUARDIAN_SHIELD_ENERGY if bot.army.in_combat else 0
        ready = sentries.filter(lambda s: s.energy >= config.HALLUCINATION_ENERGY + reserve)
        # But not yet for the second look: waiting for that reserve, nobody saw their army from 4:21 to 5:13.
        early = (config.SECOND_SENTRY and bot.time < config.SCOUT_BEFORE_SHIELD_UNTIL and not scouts
                 and not bot.army.in_combat and not bot.macro.under_threat())
        if sentries.amount >= 2 and not early:
            ready = ready.filter(
                lambda c: c.energy >= config.HALLUCINATION_ENERGY + config.GUARDIAN_SHIELD_ENERGY
                or any(o.tag != c.tag and o.energy >= config.GUARDIAN_SHIELD_ENERGY for o in sentries)
            )
        if not ready:
            return
        # The sentry furthest from any fight casts; ties to the one with the most energy.
        enemies = bot.army.enemy_fighters()
        caster = max(ready, key=lambda s: (not enemies.closer_than(10, s), s.energy))
        caster(AbilityId.HALLUCINATION_PHOENIX)
        self.last_cast = bot.time
        self.casts += 1
        log.info("[%s] hallucinated phoenix scout #%d (%d sentries, %d scouts up)",
                 bot.time_formatted, self.casts, sentries.amount, scouts.amount)

    # ------------------------------------------------------- scout targets --
    def _poi_key(self, p: Point2) -> tuple[int, int]:
        return (int(p.x // 4), int(p.y // 4))

    def enemy_side(self, p: Point2) -> bool:
        """Past the halfway line: closer to their main than to ours. Our own half is watched by the
        stalker pickets and the army, so a hallucination's 43 s are spent only over there (Noah, 2026-12-22)."""
        return p.distance_to(self.bot.scouting.enemy_main_guess) <= p.distance_to(self.bot.start_location)

    def main_looks(self) -> list[Point2]:
        """Places that show all of their main between them. The townhall alone shows the near edge: more than half
        of the building ground lies further than 10 cells from it, and that is where the tech stands."""
        main = self.bot.scouting.enemy_main_guess
        if not config.MAIN_LOOKS:
            return [main]
        if self._main_looks is None or self._main_looks[0] != main:
            cells = self.bot.scouting.scout.main_cells(main)
            self._main_looks = (main, spread(cells, config.SCOUT_MAIN_LOOKS, config.SCOUT_MAIN_LOOK_SIGHT) or [main])
        return self._main_looks[1]

    def points_of_interest(self) -> list[tuple[Point2, str, float]]:
        """(place, kind, weight) for every place worth looking at, all on the enemy half of the map.
        Higher weight = look more often."""
        bot = self.bot
        sc = bot.scouting
        main = sc.enemy_main_guess
        enat = sc.enemy_natural() or main
        pois: list[tuple[Point2, str, float]] = []
        # Their army: where it was last seen on their half. If it was last seen on ours (or never), look
        # where it gathers before moving out: in front of their natural, and further along the attack path.
        cluster = sc.enemy_army_cluster(max_age=90.0)
        front = bot.army.rally_point()
        if cluster is not None and self.enemy_side(cluster[0]):
            pois.append((cluster[0], "army", 2.2))
        pois.append((enat.towards(front, 12), "staging", 1.7))
        pois.append((front.towards(main, front.distance_to(main) * 0.6), "path", 1.3))
        # Bases on their half: known ones, and the ones they are likely to take next.
        enemy_halls = [s.position for s in sc.structures.values() if s.type_id in TOWNHALLS_SET]
        for loc in bot.expansion_locations_list:
            if not self.enemy_side(loc) or any(th.distance_to(loc) < 4 for th in bot.townhalls):
                continue
            theirs = any(p.distance_to(loc) < 4 for p in enemy_halls)
            weight = 1.5 if theirs else 1.2
            pois.append((loc, "base", weight))
        # Tanks and other siege units they have shown us: where they sit now.
        for sight in sc.units.values():
            if sight.type_id in SIEGE_TYPES and self.enemy_side(sight.position):
                pois.append((sight.position, "siege", 1.4))
        pois += [(p, "main", config.SCOUT_MAIN_WEIGHT if config.MAIN_LOOKS else 1.0) for p in self.main_looks()]
        return [poi for poi in pois if self.enemy_side(poi[0])]

    def watch_points(self) -> list[tuple[Point2, str, float]]:
        """Counterattack watch: just past the halfway line on the way from their side to each of our bases,
        so a push or a counterattack is seen ~20 s before it arrives, while our army may be away."""
        bot = self.bot
        enat = bot.scouting.enemy_natural() or bot.scouting.enemy_main_guess
        pts: list[tuple[Point2, str, float]] = []
        for th in bot.townhalls:
            d = th.distance_to(enat)
            if d > 20:
                pts.append((th.position.towards(enat, d * 0.55), "route", 1.0))
        cluster = bot.scouting.enemy_army_cluster(max_age=60.0)
        if cluster is not None and self.enemy_side(cluster[0]):
            pts.append((cluster[0], "army", 1.6))  # their army itself is the best counterattack warning
        return [p for p in pts if self.enemy_side(p[0])] or [(enat, "staging", 1.0)]

    def army_looks(self) -> list[Point2]:
        """Where to look for their army, best guess first. Empty while we have seen most of it lately.

        The tour of all places counts "never seen" as long ago. So the second scout (5:10 to 5:55) went round expansions
        that nobody had taken, and from 4:20 to 6:45 we did not know how big their army was. From 5:00 to 7:30 on the ladder
        it stood in front of their natural 41% of the time, 22% on our half, and mostly next to the natural otherwise.
        """
        bot, sc = self.bot, self.bot.scouting
        if (not config.SCOUT_ARMY_FIRST or bot.time < config.SCOUT_ARMY_FROM
                or (sc.army_book and sc.army_located(config.SCOUT_ARMY_EVERY))):
            return []
        main, us = sc.enemy_main_guess, bot.army.rally_point()
        natural = sc.enemy_natural() or main
        group = self._their_group(config.ENEMY_UNIT_MEMORY_SECONDS)
        looks = [group] if group is not None else []
        looks += [natural.towards(us, 12), natural]
        others = [s.position for s in sc.structures.values() if s.type_id in TOWNHALLS_SET]
        looks += sorted((p for p in others if min(p.distance_to(main), p.distance_to(natural)) > 5), key=us.distance_to)
        return [p for p in looks if self.enemy_side(p) and not self._looked_lately(p)]

    def third_looks(self) -> list[Point2]:
        """Where their third base would stand, while we expect an attack from two bases (Macro.holding, against Terran push_expected): one
        that is begun ends the alarm.

        In a practice game our scouts flew past it, and we stayed on two bases and 42 probes until 6:45 for nothing. In another one the scout
        turned around at the first shot, 21 cells from it, and we took ours two minutes after them: these looks go through fire (_scout).
        The first scout looks a moment before the size of their army can start the alarm."""
        bot, sc = self.bot, self.bot.scouting
        early = bot.pvp is not None and config.PVP_HOLD and config.PVP_HOLD_THIRD_FROM <= bot.time < config.PVP_HOLD_COUNT_FROM
        if not early and not bot.macro.holding() and not (bot.time >= config.PVT_THIRD_LOOKS_FROM and bot.macro.push_expected()):
            return []
        main = sc.enemy_main_guess
        natural = sc.enemy_natural() or main
        near = sorted((p for p in bot.expansion_locations_list if min(p.distance_to(main), p.distance_to(natural)) > 5), key=natural.distance_to)
        seen = {p: max(sc.location_seen.get(p, -120.0), self.poi_seen.get(self._poi_key(p), -120.0)) for p in near[:2]}
        return sorted((p for p in seen if self.enemy_side(p) and bot.time - seen[p] > config.PVP_HOLD_THIRD_AGAIN), key=seen.__getitem__)

    def _their_group(self, max_age: float) -> Point2 | None:
        """The middle of their biggest group seen in the last max_age seconds, unless it is only a unit or two of many."""
        sc = self.bot.scouting
        if self.bot.time - self._saw_group <= config.SCOUT_ARMY_EVERY:
            return None         # looked at a moment ago, whoever is missing is somewhere else: don't follow this one around
        group = sc.enemy_army_cluster(max_age=max_age)
        if group is None or group[1] < config.SCOUT_ARMY_SHARE * sum(s.value for s in sc.army_book.values()):
            return None
        return group[0] if self.enemy_side(group[0]) else None

    def _looked_lately(self, p: Point2) -> bool:
        """Also a few steps next to it."""
        return any(self.bot.time - t <= config.SCOUT_ARMY_EVERY and p.distance_to(q) <= config.SCOUT_ARMY_CLOSE
                   for q, t in self.looks)

    def _pick_target(self, ph: Unit) -> ScoutJob:
        bot = self.bot
        now = bot.time
        taken = {self._poi_key(j.target) for t, j in self.jobs.items() if t != ph.tag}
        if self.role.get(ph.tag) != "watch":
            thirds = [p for p in self.third_looks() if self._poi_key(p) not in taken]
            if thirds:
                return ScoutJob(thirds[0], "third", now)
        if self.role.get(ph.tag) != "watch" and not any(j.kind == "find" for t, j in self.jobs.items() if t != ph.tag):
            looks = self.army_looks()
            if looks:
                return ScoutJob(looks[0], "find", now)
        best, best_score = None, -math.inf
        pois = self.watch_points() if self.role.get(ph.tag) == "watch" else self.points_of_interest()
        for p, kind, weight in pois:
            key = self._poi_key(p)
            if key in taken:
                continue
            seen = self.poi_seen.get(key, -120.0)
            if kind == "base":
                seen = max(seen, bot.scouting.location_seen.get(p, -120.0))
            age = min(180.0, now - seen)
            # Phoenixes fly ~5.9/s: a far target costs time that could be spent looking elsewhere.
            score = age * weight - 0.6 * ph.distance_to(p)
            if score > best_score:
                best, best_score = (p, kind), score
        if best is None:
            return ScoutJob(bot.scouting.enemy_main_guess, "main", now)
        return ScoutJob(best[0], best[1], now)

    def _mark_seen(self, p: Point2) -> None:
        self.poi_seen[self._poi_key(p)] = self.bot.time

    def _looked(self, job: ScoutJob) -> None:
        """A scout is done with a place."""
        self._mark_seen(job.target)
        now = self.bot.time
        self.looks = [(p, t) for p, t in self.looks if now - t <= config.SCOUT_ARMY_EVERY] + [(job.target, now)]
        if job.kind == "find":
            group = self._their_group(max_age=1.0)
            if group is not None and group.distance_to(job.target) <= config.SCOUT_ARMY_CLOSE:
                self._saw_group = now
            book = self.bot.scouting.army_book.values()
            log.info("[%s] scout looked for their army at (%.0f, %.0f): saw %.0f of the %.0f we know of",
                     self.bot.time_formatted, job.target.x, job.target.y,
                     sum(s.value for s in book if now - s.last_seen < 5), sum(s.value for s in book))

    # ------------------------------------------------------------ scouting --
    def air_threats(self) -> list[tuple[Point2, float]]:
        """(position, reach) of every enemy that can shoot air: what is visible now plus remembered static AA."""
        bot = self.bot
        out: list[tuple[Point2, float]] = []
        for e in bot.enemy_units:
            if e.can_attack_air:
                out.append((e.position, e.air_range + e.radius))
        for e in bot.enemy_structures:
            reach = HIDDEN_AIR_RANGE.get(e.type_id)
            if reach is None and e.can_attack_air and e.is_ready:
                reach = e.air_range
            if reach is not None:
                out.append((e.position, reach + e.radius))
        return out

    def _scout(self, ph: Unit) -> None:
        bot = self.bot
        now = bot.time
        hp = ph.health + ph.shield
        prev = self.last_hp.get(ph.tag, hp)
        self.last_hp[ph.tag] = hp
        job = self.jobs.get(ph.tag)
        if hp < prev - 0.1 and (job is None or job.kind != "third"):
            # Taking fire: what we came for is in view. Back out, then move on to the next place.
            self.hurt_until[ph.tag] = now + config.SCOUT_RETREAT_SECONDS
            if job is not None:
                self._looked(job)
                self.jobs.pop(ph.tag, None)
                job = None
        if job is not None and job.kind == "find":
            met = self._their_group(max_age=0.5)
            if met is not None:
                job.target = met            # they are here, not where we thought: count them
        if job is None or self._done(ph, job):
            if job is not None:
                self._looked(job)
            job = self._pick_target(ph)
            self.jobs[ph.tag] = job
            self.target_kinds[job.kind] = self.target_kinds.get(job.kind, 0) + 1
        threats = self.air_threats() if job.kind != "third" else []
        careful = hp < config.SCOUT_CAREFUL_HP * (ph.health_max + ph.shield_max)
        retreating = now < self.hurt_until.get(ph.tag, -1.0) and job.kind != "third"
        ph.move(self.scout_step(ph.position, job.target, threats, ph.radius, retreating, careful))

    def _done(self, ph: Unit, job: ScoutJob) -> bool:
        """Has the scout seen what it came for, or tried long enough?"""
        spent = self.bot.time - job.since
        if job.kind == "find":
            return ph.distance_to(job.target) < config.SCOUT_ARMY_CLOSE or spent > config.SCOUT_ARMY_TIMEOUT
        return self.bot.is_visible(job.target) or spent > (config.SCOUT_ARMY_TIMEOUT if job.kind == "third" else config.SCOUT_TARGET_TIMEOUT)

    @staticmethod
    def scout_step(pos: Point2, target: Point2, threats: list[tuple[Point2, float]], radius: float,
                   retreating: bool, careful: bool) -> Point2:
        """Where a scout should move next. Pure geometry, unit tested.

        - Retreating (just took fire): straight out of the nearest threat's reach, plus a margin.
        - Careful (low hp): never enter a threat's reach; slide around its edge towards the target.
        - Otherwise fly at the target and accept a few shots on the way in: that is how we see.
        """
        margin = 1.5
        inside = [(p, r) for p, r in threats if pos.distance_to(p) < r + radius + margin]
        if retreating and inside:
            # Away from the centre of what is shooting, weighted to the closest.
            ax = ay = 0.0
            for p, r in inside:
                d = max(0.5, pos.distance_to(p))
                w = 1.0 / d
                ax += (pos.x - p.x) / d * w
                ay += (pos.y - p.y) / d * w
            norm = math.hypot(ax, ay) or 1.0
            reach = max(r for _, r in inside) + radius + margin + 1
            return Point2((pos.x + ax / norm * reach, pos.y + ay / norm * reach))
        if retreating:
            return pos  # out of reach already: hover at the edge until the retreat window ends
        if careful:
            # Nearest threat that the straight line to the target would cross.
            blocking = None
            for p, r in threats:
                reach = r + radius + margin
                if _segment_distance(pos, target, p) < reach and p.distance_to(target) > 0.5:
                    if blocking is None or pos.distance_to(p) < pos.distance_to(blocking[0]):
                        blocking = (p, reach)
            if blocking is not None:
                p, reach = blocking
                d = pos.distance_to(p)
                if d < reach:
                    return pos.towards(p, -(reach - d + 1.0))
                # Tangent step: orbit around the threat on the side closer to the target.
                ang = math.atan2(pos.y - p.y, pos.x - p.x)
                best = None
                for sign in (1, -1):
                    a = ang + sign * 0.6
                    cand = Point2((p.x + math.cos(a) * (reach + 0.5), p.y + math.sin(a) * (reach + 0.5)))
                    if best is None or cand.distance_to(target) < best.distance_to(target):
                        best = cand
                return best
        return target

    # --------------------------------------------------------------- guards --
    def _guard_patrol_points(self) -> list[Point2]:
        """Behind each mineral line, and the nearest map edge to it (drop paths hug the edges)."""
        bot = self.bot
        area = bot.game_info.playable_area
        pts: list[Point2] = []
        for th in bot.townhalls.ready:
            minerals = bot.mineral_field.closer_than(10, th)
            if not minerals:
                continue
            behind = th.position.towards(minerals.center, th.distance_to(minerals.center) + 4)
            pts.append(behind)
            # Closest edge point, if the edge is near enough to be a drop path.
            edges = [
                Point2((area.x + 3, behind.y)), Point2((area.x + area.width - 3, behind.y)),
                Point2((behind.x, area.y + 3)), Point2((behind.x, area.y + area.height - 3)),
            ]
            edge = min(edges, key=lambda e: e.distance_to(behind))
            if edge.distance_to(behind) < 22:
                pts.append(behind.towards(edge, min(12.0, edge.distance_to(behind))))
        return pts

    def _finish_lifted(self, guards: Units) -> bool:
        """Closing out: Terran buildings lift off and sit over cliffs and corners where no stalker can shoot them.
        The phoenixes can. With no building known at all, they look over the places nobody can walk to."""
        bot = self.bot
        known = bot.scouting.structures
        lifted = [(tag, s.position) for tag, s in known.items() if s.type_id in LIFTED]
        if not lifted and known:
            return False
        if not lifted and not self._sky:
            area = bot.game_info.playable_area
            self._sky = {Point2((x, y)): 0.0 for x in range(area.x + 5, area.x + area.width - 4, 12)
                         for y in range(area.y + 5, area.y + area.height - 4, 12)}
        for p in self._sky:
            if bot.is_visible(p):
                self._sky[p] = bot.time
        taken: set[Point2] = set()
        for g in guards:
            if g.shield < 0.3 * g.shield_max and self.air_threats():
                g.move(bot.start_location)
            elif lifted:
                tag, where = min(lifted, key=lambda s: s[1].distance_to(guards.center))
                g.attack(bot.enemy_structures.find_by_tag(tag) or where)
            else:
                spot = min((p for p in self._sky if p not in taken), key=lambda p: (self._sky[p] // 30, p.distance_to(g)))
                taken.add(spot)
                g.move(spot)
        return True

    def _guard(self) -> None:
        bot = self.bot
        guards = self.guards()
        if not guards or (config.LEAD and bot.army.closing_out() and self._finish_lifted(guards)):
            return
        bases = bot.townhalls
        if not bases:
            return
        intruders = bot.enemy_units.filter(
            lambda e: (e.is_flying or e.type_id in GUARD_TARGETS)
            and bases.closest_distance_to(e) < config.GUARD_ALERT_RADIUS
        )
        # Ground units dropped into a mineral line: the army comes over.
        dropped = bot.enemy_units.filter(
            lambda e: not e.is_flying and e.can_attack_ground
            and bases.closest_distance_to(e) < 9 and e.type_id not in {U.SCV, U.DRONE, U.PROBE}
        )
        serious = {e.tag: e for e in dropped + intruders.filter(lambda e: e.can_attack_ground)}
        huntable = intruders.filter(lambda e: e.type_id in GUARD_TARGETS and e.type_id not in GUARD_AVOID)
        target_pool = huntable
        if target_pool:
            focus = target_pool.closest_to(guards.center)
            if not self._can_hunt(guards, focus):
                if focus.type_id not in {U.OVERLORD, U.OVERSEER}:       # not worth the whole army
                    serious[focus.tag] = focus
                target_pool = Units([], bot)
        if serious:
            self._call_army(worst_place([(e.position, bot.army.value([e])) for e in serious.values()],
                                        [b.position for b in bases], self.alert if bot.time < self.alert_until else None))
        patrol = self._guard_patrol_points()
        for i, g in enumerate(guards):
            if target_pool:
                in_range = target_pool.filter(lambda e: g.target_in_range(e))
                if g.weapon_cooldown == 0 and in_range:
                    g.attack(min(in_range, key=lambda e: e.health + e.shield))
                    continue
                # Step away from flyers that outrange or out-fight us while reloading (phoenix fires on the move).
                danger = [t for t in self.air_threats() if g.distance_to(t[0]) < t[1] + g.radius + 0.5]
                if danger and g.weapon_cooldown > 0:
                    g.move(self.scout_step(g.position, target_pool.closest_to(g).position, danger, g.radius, True, True))
                    continue
                g.attack(target_pool.closest_to(g))
                continue
            # Stay out of enemy anti-air while patrolling (a stalker poke must not eat a guard).
            danger = [t for t in self.air_threats() if g.distance_to(t[0]) < t[1] + g.radius + 1.0]
            if danger:
                g.move(self.scout_step(g.position, bases.closest_to(g).position, danger, g.radius, True, True))
                continue
            if not patrol:
                continue
            route = self.guard_route.get(g.tag)
            if not route:
                # Each guard walks the loop from a different start, so the two cover opposite sides.
                start = (i * len(patrol)) // max(1, guards.amount)
                route = patrol[start:] + patrol[:start]
                self.guard_route[g.tag] = route
            while route and g.distance_to(route[0]) < 3:
                route.pop(0)
            if route:
                g.move(route[0])

    def _can_hunt(self, guards: Units, target: Unit) -> bool:
        """Enough phoenixes for the anti-air around the target (our cannons nearby help)."""
        bot = self.bot
        enemy_aa = bot.enemy_units.filter(
            lambda e: e.can_attack_air and e.distance_to(target) < 9
        )
        ours = bot.army.value(guards)
        support = bot.structures(U.PHOTONCANNON).ready.closer_than(9, target).amount
        mine = bot.army.units().closer_than(10, target)
        ours += 250 * support + 0.5 * bot.army.value(mine)
        return ours >= 1.2 * bot.army.value(enemy_aa)

    def _call_army(self, where: Point2) -> None:
        bot = self.bot
        if self.alert is None or self.alert.distance_to(where) > 6 or bot.time > self.alert_until:
            log.info("[%s] guards: enemy at our base (%.0f, %.0f), calling the army",
                     bot.time_formatted, where.x, where.y)
        self.alert = where
        self.alert_until = bot.time + 8


def worst_place(enemies: list[tuple[Point2, float]], bases: list[Point2], before: Point2 | None = None) -> Point2:
    """Where the army should go: the enemy closest to the base that has the most enemy value near it.

    before: where we called it a moment ago. That base stays the answer until another one is clearly worse: with
    mutalisks at one base and zerglings at the next, the call used to jump between them many times a second.
    """
    near: dict[Point2, list[tuple[Point2, float]]] = {}
    for at, value in enemies:
        near.setdefault(at.closest(bases), []).append((at, value))
    same = before.closest(bases) if before is not None else None
    base = max(near, key=lambda b: sum(v for _, v in near[b]) * (1.3 if b == same else 1.0))
    return base.closest([at for at, _ in near[base]])


def spread(cells: list[tuple[int, int]], count: int, sight: float) -> list[Point2]:
    """Up to `count` of these cells that see as many of the others as possible, the best one first."""
    if not cells:
        return []
    c = np.array(cells, dtype=float) + 0.5
    spots = c[::4]
    sees = np.hypot(spots[:, None, 0] - c[None, :, 0], spots[:, None, 1] - c[None, :, 1]) <= sight
    left = np.ones(len(c), dtype=bool)
    out: list[Point2] = []
    while len(out) < count and left.sum() > 0.03 * len(c):
        gain = (sees & left).sum(axis=1)
        best = int(np.argmax(gain))
        out.append(Point2((float(spots[best][0]), float(spots[best][1]))))
        left &= ~sees[best]
    return out


def _segment_distance(a: Point2, b: Point2, p: Point2) -> float:
    """Distance from p to the segment a-b."""
    ax, ay, bx, by = a.x, a.y, b.x, b.y
    dx, dy = bx - ax, by - ay
    seg = dx * dx + dy * dy
    if seg == 0:
        return p.distance_to(a)
    t = max(0.0, min(1.0, ((p.x - ax) * dx + (p.y - ay) * dy) / seg))
    return math.hypot(ax + t * dx - p.x, ay + t * dy - p.y)

