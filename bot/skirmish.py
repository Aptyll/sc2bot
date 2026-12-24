"""Small fights before bot/judge.py decides (6:30): the whole group fights, or the whole group steps back.

Three of ten test matches against the ladder's best bots (2026-12-24) were decided before 6:00 by 4 to 10 units that step back between
their shots: Deimos killed 7,275 of ours for 350, negativeZero 2,600 for 250. Unit by unit it always looked the same. One Stalker
walked up to four of theirs between its shots, "to make room for the ones behind", who were four cells back, and died alone. Then two
Stalkers stood and shot at four, because an enemy was in their range, while the third, a Sentry and two Zealots stood idle 17 cells away,
because none was in theirs.

So here the group decides, and each unit follows:

- FIGHT when those of us who are here are as strong as those of theirs who are here, close to our place or to a building of ours. Everybody
  comes who is needed, and nobody runs after them: they step back to where their new units arrive, and away from where ours do.
- BACK otherwise. Everybody goes to the place where we wait, and nobody stays because he could still shoot somebody. When they are more
  than twice as strong that place is the top of our ramp, where the new units arrive. Whoever has them in the way keeps out of their reach
  instead: ten of ours once walked through a group at our natural to the old place, one after the other, for a single kill.
- Nobody is in front alone. A unit walks up only while most of the others are as close, and steps back while it reloads when more of
  theirs reach it than of ours can shoot back.
- Hurt ones leave the fight until their shields are back, as long as the others are strong enough without them: 17 seconds behind our nexus
  make half a Stalker of one that has 10 health left. Otherwise they shoot from the second row.

`Skirmish.order` is asked once per look by Army._micro and gives the orders of all gateway units and Immortals, or says that nobody is near.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import numpy as np
from sc2.data import Race
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.answer import xy
from bot.build_read import WORKERS
from bot.combat import strength_ratio
from bot.shots import loaded

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)

LINE = {U.STALKER, U.IMMORTAL}                  # they stand in the first row and shoot
OURS = LINE | {U.ZEALOT, U.SENTRY}              # everybody else keeps the usual rules, with our target


# ------------------------------------------------------------------ pure --
def in_front_alone(gap: float, gaps: np.ndarray, share: float = config.SKIRMISH_LINE, slack: float = config.SKIRMISH_SLACK) -> bool:
    """Is a unit this far from the first of them further ahead than most of our line? gaps: of everybody in the line, itself included."""
    if len(gaps) < 2:
        return False
    return float((gaps <= gap + slack).mean()) < share


def decide(fighting: bool, here: float, everyone: float, pressed: bool) -> bool:
    """Are we strong enough? here and everyone: our strength against theirs, counting those who are near and counting all of us.
    pressed: they shoot at a nexus of ours, so waiting costs more than an even fight."""
    bar = config.SKIRMISH_STAY if fighting else config.SKIRMISH_GO
    if pressed:
        bar = min(bar, config.SKIRMISH_PRESSED)
    return here >= bar or fighting and everyone >= config.SKIRMISH_GO and here >= config.SKIRMISH_STAY * bar


def in_reach(fighting: bool, from_place: float, from_buildings: float) -> bool:
    """Is the first of them close enough to go for? Once we fight, a little further, so that nobody turns round at every step of theirs."""
    more = config.SKIRMISH_FOLLOW if fighting else 0.0
    return from_place < config.SKIRMISH_GO_OUT + more or from_buildings < config.SKIRMISH_BUILDINGS + more


def in_the_way(ours: np.ndarray, place: np.ndarray, theirs: np.ndarray, reach: np.ndarray) -> np.ndarray:
    """For whom of ours (n x 2) does the straight way to our place lead into the reach (m) of theirs (m x 2)? Not for those who only leave it."""
    way = np.asarray(place, dtype=float) - ours
    long = np.maximum((way ** 2).sum(axis=1), 1e-6)
    to = theirs[None, :, :] - ours[:, None, :]
    share = np.clip((to * way[:, None, :]).sum(axis=2) / long[:, None], 0.0, 1.0)
    passing = np.hypot(*(to - share[:, :, None] * way[:, None, :]).transpose(2, 0, 1))
    return ((passing < reach[None, :]) & (passing < np.hypot(*to.transpose(2, 0, 1)) - 1.0)).any(axis=1)


# ----------------------------------------------------------------- the group --
class Skirmish:
    def __init__(self, army: Army) -> None:
        self.army, self.bot = army, army.bot
        self.fighting = False
        self.spot: Point2 | None = None     # where the others go: the fight, or our place
        self._near_at = self._changed = -99.0
        self._enough = False
        self._up = False                    # they are far stronger: up our ramp
        self._hurt: set[int] = set()        # with too little health and shields to stand in front
        self._may_rest = False

    def on(self) -> bool:
        """Only against Protoss, whose units shoot as far as ours. Against early Roaches the usual control is better: it shoots and steps
        back out of their shorter range on its own, in front of the base that this rule gives up. Not while we wait on top of our ramp for
        an attack from one base either (bot/two_gates.py): that rule says when we go down, and it was tested with the usual control."""
        macro = self.bot.macro
        return config.SKIRMISH and not self.army.judge.on and macro.enemy_race() is Race.Protoss and not macro.two_gates.above

    def order(self, units: Units, enemies: Units, place: Point2, blink: bool) -> Units | None:
        """While their fighters are near: orders for OURS, and those of us who still need some. None: nobody is near, the usual rules go on.

        place: where we wait."""
        foes = enemies.filter(lambda e: e.type_id not in WORKERS and (e.can_attack or e.ground_dps > 0))
        mine = units.of_type(OURS)
        if not mine or not foes:
            return None
        gaps = np.hypot(*(xy(mine)[:, None, :] - xy(foes)[None, :, :]).transpose(2, 0, 1))
        gaps -= np.array([u.radius for u in mine])[:, None] + np.array([e.radius for e in foes])[None, :]
        now = self.bot.time
        if now - self._near_at > config.SKIRMISH_OVER:
            self.fighting = self._up = False
        near = gaps.min(axis=0) < (config.SKIRMISH_SEES_UP if self._up else config.SKIRMISH_SEES)
        if not near.any() or all(e.is_flying for e, n in zip(foes, near) if n):
            return None
        foes, gaps = Units([e for e, n in zip(foes, near) if n], self.bot), gaps[:, near]
        self._near_at = now
        place = self._place(place, foes)
        self._look_at(mine)
        self._decide(mine, foes, gaps, place)
        self.spot = foes.closest_to(place).position if self.fighting else place
        self._orders(mine, foes, gaps, place, blink)
        return units.tags_not_in(mine.tags)

    # ---------------------------------------------------------- the decision --
    def _place(self, place: Point2, foes: Units) -> Point2:
        """Where everybody goes back to: where we wait, or in front of another base when they are there. Far weaker: up our ramp."""
        bot, halls = self.bot, self.bot.townhalls
        if not halls:
            return place
        if self._up and halls.closest_distance_to(bot.start_location) < 5:
            top = bot.main_base_ramp.top_center.towards(bot.start_location, config.SKIRMISH_TOP)
            if foes.closest_distance_to(bot.start_location) > top.distance_to(bot.start_location):
                return top
        spot = foes.closest_to(place).position
        front = halls.closest_to(spot).position.towards(spot, config.SKIRMISH_FRONT)
        return place if spot.distance_to(place) < spot.distance_to(front) + config.SKIRMISH_OTHER_BASE else front

    def _look_at(self, units: Units) -> None:
        """Who is hurt, and until when."""
        for u in units:
            if u.shield + u.health < config.SKIRMISH_HURT * (u.shield_max + u.health_max):
                self._hurt.add(u.tag)
            elif u.shield >= config.SKIRMISH_HEALED * u.shield_max:
                self._hurt.discard(u.tag)

    def _enemy(self, foes: Units) -> list[Unit]:
        """Those in sight, and those who stood close to them a moment ago: they step out of sight between their shots. From the top of our
        ramp we see only the first few of them, so there we remember them for longer."""
        now, seen, spots = self.bot.time, {e.tag for e in foes}, xy(foes)
        memory, crowd = ((config.SKIRMISH_MEMORY_UP, config.SKIRMISH_CROWD_UP) if self._up
                         else (config.SKIRMISH_MEMORY, config.SKIRMISH_CROWD))
        return list(foes) + [u for tag, (u, at) in self.army._seen.items()
                             if tag not in seen and now - at <= memory and not u.is_flying and u.type_id not in WORKERS
                             and np.hypot(*(spots - np.array(u.position)).T).min() < crowd]

    def _decide(self, units: Units, foes: Units, gaps: np.ndarray, place: Point2) -> None:
        bot, now, side = self.bot, self.bot.time, self.army._side
        here = [u for u, row in zip(units, gaps) if row.min() < config.SKIRMISH_HERE or u.distance_to(place) < config.SKIRMISH_AT_PLACE]
        enemy = self._enemy(foes)

        def strength(group: list[Unit]) -> float:
            return strength_ratio(side(group, enemy), side(enemy, group)) if group else 0.0

        ratio_here, ratio_all = strength(here), strength(list(units))
        self._may_rest = strength([u for u in here if u.tag not in self._hurt]) >= config.SKIRMISH_SPARE
        self._enough = ratio_here >= config.SKIRMISH_ENOUGH
        up = ratio_all < (config.SKIRMISH_DOWN_AGAIN if self._up else config.SKIRMISH_UP)
        if up != self._up:
            log.info("[%s] skirmish: %s the ramp, strength %.2f with everyone", bot.time_formatted, "up" if up else "down", ratio_all)
            self._up = up
        pressed = bool(bot.townhalls) and any(bot.townhalls.closest_distance_to(e.position) < e.ground_range + 3.5 for e in foes)
        out = min(e.position.distance_to(place) for e in foes)
        near = min(bot.structures.closest_distance_to(e.position) for e in foes) if bot.structures else 99.0
        fight = decide(self.fighting, ratio_here, ratio_all, pressed) and in_reach(self.fighting, out, near)
        if fight != self.fighting and now - self._changed > config.SKIRMISH_SECONDS:
            self.fighting, self._changed = fight, now
            log.info("[%s] skirmish: %s, %d of %d here against %d, strength %.2f here, %.2f with everyone, %.0f from our place%s",
                     bot.time_formatted, "fight" if fight else "back", len(here), len(units), len(enemy), ratio_here, ratio_all, out,
                     ", at our nexus" if pressed else "")

    # ------------------------------------------------------------- one unit --
    def _orders(self, units: Units, foes: Units, gaps: np.ndarray, place: Point2, blink: bool) -> None:
        """Fighting: at them. Else back to our place, and whoever is there fights the same way but doesn't walk up to anybody."""
        army, fighting = self.army, self.fighting
        closest = gaps.min(axis=1)
        hurt = self._hurt
        line = np.array([i for i, u in enumerate(units) if u.type_id in LINE and u.tag not in hurt and closest[i] < config.SKIRMISH_HERE], dtype=int)
        front = closest[line] if len(line) else closest
        their_reach = np.array([max(e.ground_range, 1.0) for e in foes])[None, :]
        our_reach = np.array([u.ground_range for u in units])[:, None]
        hit_us = gaps <= their_reach + config.SKIRMISH_MARGIN
        we_hit = gaps <= our_reach + config.SKIRMISH_BACKED
        worth_us, worth_them = np.array([army.value([u]) for u in units]), np.array([army.value([e]) for e in foes])
        met = army._met(units, foes)
        behind = self._behind(place, foes)
        middle = Point2.center([u.position for u in units])
        cut_off = in_the_way(xy(units), np.array(place), xy(foes), their_reach[0] + config.SKIRMISH_AROUND)
        index = {u.tag: i for i, u in enumerate(units)}

        def control(u: Unit) -> None:
            i = index[u.tag]
            nearest = foes[int(gaps[i].argmin())]
            in_range = foes.filter(lambda e: u.target_in_range(e))
            outside = not fighting and u.distance_to(place) > config.SKIRMISH_AT_PLACE
            if cut_off[i] and (not fighting or closest[i] > config.SKIRMISH_HERE and self._enough):
                if loaded(u) and in_range:
                    u.attack(self._target(u, in_range))
                elif closest[i] < max(nearest.ground_range, 1.0) + config.SKIRMISH_KEEP_OFF:
                    self._step_back(u, [nearest], middle, place)
                else:
                    u.hold_position()
                return
            if closest[i] > config.SKIRMISH_HERE and (self._enough or not fighting):     # those who are there do it without this one
                self._wait(u, place)
                return
            if u.type_id == U.SENTRY:
                army._sentry(u, units, foes, nearest.position if fighting else place)
                return
            if u.tag in hurt and self._may_rest and u.type_id != U.ZEALOT:
                spot = army._blink_escape(u, foes) if (blink and u.type_id == U.STALKER and hit_us[i].any() and army.blink_ready(u)) else None
                if spot is not None:
                    u(AbilityId.EFFECT_BLINK_STALKER, spot)
                    army._blink_ready[u.tag] = self.bot.time + config.BLINK_COOLDOWN
                elif loaded(u) and in_range:
                    u.attack(self._target(u, in_range))
                elif closest[i] < config.SKIRMISH_REST_AWAY and u.distance_to(behind) > 2:
                    u.move(behind)
                elif closest[i] < nearest.ground_range + 2:
                    self._step_back(u, [nearest], middle, place)
                else:
                    u.stop()
                return
            if u.type_id == U.ZEALOT:
                self._zealot(u, foes, gaps[i], met, units, line, closest, place)
                return
            if loaded(u) and in_range:      # costs almost no time, also on the way back
                u.attack(self._target(u, in_range))
                return
            if outside:
                u.move(place)
                return
            danger = hit_us[i]
            near = [e for e, d in zip(foes, danger) if d]
            backed = worth_us[we_hit[:, danger].any(axis=1)].sum() if near else 0.0
            exposed = worth_them[danger].sum() > config.SKIRMISH_EXPOSED * backed
            if near and not loaded(u) and (exposed or u.tag in hurt or nearest.ground_range < u.ground_range):
                self._step_back(u, near, middle, place)
            elif in_range:
                u.attack(self._target(u, in_range))     # stand, and shoot as soon as it can
            elif u.tag in hurt or in_front_alone(closest[i], front):
                if near:
                    self._step_back(u, near, middle, place)
                else:
                    u.hold_position()
            elif not fighting:
                self._wait(u, place)
            elif loaded(u):
                u.attack(nearest.position)
            else:
                u.move(nearest.position)

        army._each(units, control, place)

    def _wait(self, u: Unit, place: Point2) -> None:
        if u.distance_to(place) > config.SKIRMISH_AT_PLACE:
            u.move(place)
        else:
            u.hold_position()

    def _zealot(self, u: Unit, foes: Units, gaps: np.ndarray, met: set[int] | None, units: Units, line: np.ndarray, closest: np.ndarray,
                place: Point2) -> None:
        """At whoever two of our shooters reach. Else with the first of the line, whose shots it takes, or back to our place."""
        prey = [(g, e) for g, e in zip(gaps, foes) if not e.is_flying and (
            g < config.PVP_ZEALOT_REACH or (met is None or e.tag in met) and (self.fighting or e.distance_to(place) < config.SKIRMISH_GO_OUT))]
        if prey:
            u.attack(min(prey, key=lambda p: p[0])[1])
        elif not self.fighting:
            self._wait(u, place)
        elif len(line):
            first = units[int(line[closest[line].argmin()])]
            u.move(first.position.towards(foes.closest_to(first), 1.0))
        else:
            u.attack(foes.closest_to(u).position)

    def _target(self, u: Unit, in_range: Units) -> Unit:
        if u.type_id == U.IMMORTAL:
            in_range = in_range.filter(lambda e: e.is_armored) or in_range      # that is what they are for
        return self.army._stalker_target(u, in_range)

    def _behind(self, place: Point2, foes: Units) -> Point2:
        """The far side of the nexus closest to our place, seen from them."""
        halls = self.bot.townhalls
        spot = foes.closest_to(place).position
        return halls.closest_to(place).position.towards(spot, -config.SKIRMISH_BEHIND) if halls else place.towards(spot, -config.SKIRMISH_BEHIND)

    def _step_back(self, u: Unit, danger: list[Unit], middle: Point2, place: Point2) -> None:
        """Out of their reach, rather towards the others than away from them."""
        bot, step = self.bot, config.SKIRMISH_STEP
        best, score = place, -99.0
        for angle in np.arange(12) * (np.pi / 6):
            p = u.position.offset((step * float(np.cos(angle)), step * float(np.sin(angle))))
            if not bot.in_map_bounds(p) or not bot.in_pathing_grid(p):
                continue
            s = min(p.distance_to(e.position) for e in danger) + 0.3 * (u.distance_to(middle) - p.distance_to(middle))
            if s > score:
                best, score = p, s
        u.move(best)
