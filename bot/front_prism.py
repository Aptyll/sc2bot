"""The warp prism flies with our attack, and new units arrive right there.

Our big attacks fight about 64 cells from home. In 27 of them on the ladder 10 to 12 gateways stood ready behind a bank that grew while units
died, and up to 57 units were warped in at home meanwhile: each of them walks 20 seconds or more, after waiting for seven others. In the field
of a prism a unit is ready 3.6 seconds after the order (measured in the 4.10 client).

The prism follows 8 cells behind the middle of the attack. When a fight or a base is reached it opens, on ground from which units get to the
fight, out of reach of everything that shoots up. It folds when the attack moves on, or when it is hit. That costs nothing: units that are
still being warped in vanish, the game gives their price back and the gateways are ready again (measured).

We attack with full supply, so every unit that dies makes room for the next one. The gateways used that room at home within a second: in
three games 2 to 5 units arrived at the front and 60 at home. So they wait until the prism is open, 5 seconds at most.

Home comes first. Nothing arrives at the front while a raid is at our bases, or while fewer units are at home than an attack leaves there.
"""

from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING

import numpy as np
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit

from bot import config
from bot.airsupport import reach_up
from bot.strike import Phase, _middle, group_size

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)
Pos = tuple[float, float]

FIELD = 3.75            # radius of the power field
MORPH_SECONDS = 1.4     # opening and folding take 1.1, and a move order in between stops them
TURNS = (0, 30, -30, 60, -60, 90, -90)      # degrees away from straight behind the attack


# ------------------------------------------------------------------ pure --
def places_behind(middle: Pos, enemy: Pos, distances: tuple[float, ...]) -> list[Pos]:
    """Where the prism could hover, best first: straight behind the attack, then more and more to the side."""
    back = math.atan2(middle[1] - enemy[1], middle[0] - enemy[0])
    return [(middle[0] + d * math.cos(back + math.radians(t)), middle[1] + d * math.sin(back + math.radians(t)))
            for t in TURNS for d in distances]


def landing_grid(center: Pos, toward: Pos, reach: float = FIELD - 0.35, gap: float = 1.4) -> list[Pos]:
    """Places for new units in the field, closest to the fight first. No two of them overlap."""
    rows = int(reach / gap) + 1
    grid = [(center[0] + gap * (x + 0.5 * (y % 2)), center[1] + 0.87 * gap * y) for y in range(-rows, rows + 1) for x in range(-rows, rows + 1)]
    return sorted((p for p in grid if math.dist(p, center) <= reach), key=lambda p: math.dist(p, toward))


# ------------------------------------------------------------------- bot --
class FrontPrism:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.with_attack = False            # it is flying with one: no time for probes
        self._arrived: set[int] = set()     # units that were made in its field
        self._prism: Unit | None = None     # open, and the next units should come here
        self._fight = Point2((0, 0))        # where they are needed
        self._spot: Point2 | None = None
        self._looked = -99.0
        self._good = False                  # units that arrive at the spot get to the fight
        self._busy_until = -99.0            # opening or folding
        self._before = 0                    # units that had arrived when it opened
        self._needed = False                # units are needed at the front, and may go there
        self._waits_since: float | None = None      # ...but have had no place to arrive since then
        self._full = False                  # units still stand on every place of the open field
        self._hull = 0.0                    # health and shield at the last step
        self._hit_at = -99.0
        self._resting = False               # hurt: it waits at home until its shield is back
        self._was: tuple[Point2, float] | None = None       # where the attack was a moment ago
        self._stands = False                # it is not on the move

    @property
    def brought(self) -> int:
        return len(self._arrived)

    def gone(self) -> None:
        self._prism, self.with_attack, self._needed, self._waits_since = None, False, False, None

    # -------------------------------------------------------------- queries --
    def _attack(self) -> tuple[list[Unit], Point2 | None] | None:
        """(who is out, where they go) of the attack it flies with. They go nowhere while they gather."""
        army = self.bot.army
        strike = army.strike
        if strike.attacking:
            group = list(strike.units())
            return (group, strike.target if strike.phase is Phase.ATTACK else None) if group else None
        if army.attacking():
            group = list(army.units().tags_not_in(army.detached))
            return (group, army.attack_spot) if group else None
        return None

    def can_send(self, out: int) -> bool:
        """New units may go to the front: there are gateways and money for some, and home can spare them."""
        bot, army = self.bot, self.bot.army
        strike = army.strike
        raid = strike.raid_value if strike.attacking else army.guarded[1] if army.guarded else 0.0
        if raid > config.PACK_MAX_RAID or army.regroup.active or army.flak.spot() is not None:
            return False
        if strike.attacking:
            home = army.units().tags_not_in(army.detached).amount
            if group_size(1, home + 1, strike.pressing, out) < 1:
                return False
        least = config.FRONT_PRISM_LEAST
        return bot.structures(U.WARPGATE).ready.amount >= least and bot.minerals >= 100 * least

    def holding(self) -> bool:
        """The gateways wait a moment: their units can soon arrive at the front."""
        now = self.bot.time
        return self._needed and (now < self._busy_until or self._waits_since is not None and now - self._waits_since < config.FRONT_PRISM_WAIT)

    def _shooters(self) -> list[tuple[Point2, float]]:
        """(where, how far it shoots up) of everything that can hit the prism: what we see, and their turrets, spores and cannons.
        The first prism that flew with an attack died to a turret."""
        bot = self.bot
        return bot.recon.air_threats() + [(e.position, reach_up(e) + e.radius) for e in bot.army.enemy_fighters() if reach_up(e) > 0]

    # ----------------------------------------------------------------- step --
    def step(self, prism: Unit) -> bool:
        """Fly with our attack. False: there is none, the prism is free for other work."""
        self._prism = None
        attack = self._attack() if config.FRONT_PRISM else None
        self.with_attack = attack is not None
        is_open = prism.type_id is U.WARPPRISMPHASING
        if attack is None:
            self.gone()
            if is_open:
                prism(AbilityId.MORPH_WARPPRISMTRANSPORTMODE)
            return is_open
        now, army = self.bot.time, self.bot.army
        if self._rest(prism, is_open):
            return True
        group, goal = attack
        middle = _middle(army._body(army.units().tags_in({u.tag for u in group})) or group)
        self._watch(middle)
        foes = [e for e in [*army.enemy_fighters(), *army.forts()] if e.distance_to(middle) < config.FRONT_PRISM_FIGHT]
        self._fight = _middle(foes) if foes else goal or self.bot.scouting.enemy_main_guess
        # At home and on the way nobody waits for new units.
        near = goal is not None and (bool(foes) or middle.distance_to(goal) < config.FRONT_PRISM_FIGHT)
        self._needed = near and prism.distance_to(middle) < config.FRONT_PRISM_LATE and self.can_send(len(group))
        if not self._needed:
            self._waits_since = None
        elif not is_open and self._waits_since is None:
            self._waits_since = now
        shooters = self._shooters()
        hit = now - self._hit_at < 2.0 or any(prism.distance_to(p) < reach + prism.radius for p, reach in shooters)
        if now < self._busy_until and (is_open or not hit):
            return True
        if is_open:
            self._stay_open(prism, middle, hit)
            return True
        self._look(middle, shooters)
        spot = self._spot or middle
        fighting = any(e.distance_to(middle) < config.FRONT_PRISM_CLOSE for e in foes)
        if (self._needed and (fighting or self._stands) and self._good and not hit
                and prism.distance_to(spot) < config.FRONT_PRISM_THERE):
            log.info("[%s] prism opens at (%.0f, %.0f), %.0f behind the attack", self.bot.time_formatted, *prism.position,
                     prism.distance_to(middle))
            prism(AbilityId.MORPH_WARPPRISMPHASINGMODE)
            self._busy_until, self._before = now + MORPH_SECONDS, self.brought
        elif prism.distance_to(spot) > 1.0:
            prism.move(spot)
        return True

    def _rest(self, prism: Unit, is_open: bool) -> bool:
        """Shot at from somewhere? With hardly any shield left it goes home until that is back."""
        hull = prism.health + prism.shield
        if hull < self._hull - 1.0:
            self._hit_at = self.bot.time
        self._hull = hull
        if is_open:
            return False
        self._resting = prism.shield_percentage < (config.FRONT_PRISM_BACK if self._resting else config.FRONT_PRISM_REST)
        if self._resting:
            self.gone()
            self.with_attack = True
            prism.move(self.bot.army.rally_point())
        return self._resting

    def _watch(self, middle: Point2) -> None:
        """Is the attack standing or walking? An open prism is left behind by one that walks."""
        now = self.bot.time
        if self._was is None or now - self._was[1] > 3.0:
            self._was, self._stands = (middle, now), False
        elif now - self._was[1] >= 1.0:
            self._stands = middle.distance_to(self._was[0]) < config.FRONT_PRISM_STANDS * (now - self._was[1])
            self._was = middle, now

    def _stay_open(self, prism: Unit, middle: Point2, hit: bool) -> None:
        if not self._full:
            self._waits_since = None
        here = [u for u in self.bot.army.units() if u.distance_to(prism) < FIELD + 1.0]
        coming = any(not u.is_ready for u in here)
        self._take_in([u for u in here if not u.is_ready and u.tag not in self._arrived])
        far = prism.distance_to(middle) > config.FRONT_PRISM_KEEP
        if hit and prism.shield_percentage < config.FRONT_PRISM_HURT or not coming and (hit or far or not self._needed):
            log.info("[%s] prism folds: %d new units arrived, %d since the start%s", self.bot.time_formatted, self.brought - self._before,
                     self.brought, ", under fire" if hit else ", the attack moved on" if far else "")
            prism(AbilityId.MORPH_WARPPRISMTRANSPORTMODE)
            self._busy_until, self._looked = self.bot.time + MORPH_SECONDS, -99.0
        elif self._needed and not far:
            self._prism = prism

    def _take_in(self, new: list[Unit]) -> None:
        """They belong to the attack from the start. Nobody calls them home, and nobody makes them wait for seven others."""
        army = self.bot.army
        if not new:
            return
        self._arrived |= {u.tag for u in new}
        if army.strike.units():
            army.strike.join(new)
        else:
            army.packs.add({u.tag for u in new})

    def _look(self, middle: Point2, shooters: list[tuple[Point2, float]]) -> None:
        """Choose the place behind the attack, once a second: safe, and with ground from which new units get to the fight."""
        now = self.bot.time
        if now - self._looked < config.FRONT_PRISM_LOOK:
            return
        self._looked = now
        walk = np.array(self.bot.army.posts.ground.map.distance(middle))
        best: tuple[float, Point2, bool] | None = None
        for i, p in enumerate(places_behind(middle, self._fight, config.FRONT_PRISM_BEHIND)):
            safe = min((math.dist(p, at) - reach for at, reach in shooters), default=99.0) - config.FRONT_PRISM_SPARE
            left, low = max(0, int(p[0] - FIELD)), max(0, int(p[1] - FIELD))
            cells = walk[low:int(p[1] + FIELD) + 1, left:int(p[0] + FIELD) + 1]
            y, x = np.ogrid[low:low + cells.shape[0], left:left + cells.shape[1]]
            field = cells[(x + 0.5 - p[0]) ** 2 + (y + 0.5 - p[1]) ** 2 <= FIELD ** 2]
            good = bool(len(field)) and float((field <= config.FRONT_PRISM_WALK).mean()) >= config.FRONT_PRISM_GROUND
            score = 10.0 * good + min(0.0, 4.0 * safe) - 0.1 * i
            if best is None or score > best[0]:
                best = score, Point2(p), good and safe >= 0
        assert best is not None
        self._spot, self._good = best[1], best[2]

    # -------------------------------------------------------------- arrival --
    async def landing_spots(self) -> list[Point2]:
        """Free places for new units in the open field, closest to the fight first. Empty: wait if holding() says so, or warp in at a
        pylon as usual."""
        prism = self._prism
        if prism is None:
            return []
        grid = [Point2(p) for p in landing_grid(prism.position, self._fight)]
        ok = await self.bot.client._query_building_placement_fast(AbilityId.WARPGATETRAIN_STALKER, grid)
        free = [p for p, fits in zip(grid, ok) if fits]
        self._full = not free
        if self._full and self._waits_since is None:
            self._waits_since = self.bot.time       # the ones before them walk away in a moment
        return free
