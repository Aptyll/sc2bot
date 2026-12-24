"""Taking the third base that is easiest to hold, and opening the mineral wall in front of it if it has one.

Which base that is comes from bot/wall_planner.py third_base_plan() (fewest and narrowest ways in, no
per-map data). Some of those bases sit behind a row of small mineral patches: there is no path until they
are mined out, so a few probes clear them shortly before we want the nexus.
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

from sc2.ids.ability_id import AbilityId
from sc2.position import Point2

from bot import config
from bot.wall_planner import ThirdBase, third_base_plan

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger("bulwark")


class ThirdBaseTaker:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.plan: list[ThirdBase] = []
        self.crew: set[int] = set()          # probes mining the mineral wall
        self._started = -1.0
        self._gave_up = False
        self._next_path_check = 0.0
        self._path_open = False

    def on_start(self) -> None:
        if not config.CHOOSE_THIRD_BASE:
            return
        t0 = time.perf_counter()
        self.plan = third_base_plan(self.bot)
        if self.plan:
            best = self.plan[0]
            log.info("third base: %s, ways in %s, mineral wall %d patches (%.0f ms)", best.position,
                     [round(o.width, 1) for o in best.openings], len(best.mineral_wall), (time.perf_counter() - t0) * 1000)

    @property
    def path_open(self) -> bool:
        """The mineral wall has been mined away."""
        return self._path_open

    # -------------------------------------------------------------- choice --
    def next_base(self) -> Point2 | None:
        """Where the third nexus goes, or None to use the closest expansion (also for every later base)."""
        if self.bot.macro.bases != 2:
            return None
        for base in self.plan:
            if self.bot.townhalls.closer_than(4, base.position) or self._enemy_near(base.position):
                continue
            if base.mineral_wall and not self._path_open:
                continue
            return base.position
        return None

    def _enemy_near(self, p: Point2) -> bool:
        return bool(self.bot.enemy_structures.closer_than(12, p))

    # -------------------------------------------------------- mineral wall --
    def _wanted(self) -> ThirdBase | None:
        """The planned third, if it is behind a mineral wall that should be coming down now."""
        bot = self.bot
        if not self.plan or self._gave_up or self._path_open or bot.macro.bases != 2:
            return None
        base = self.plan[0]
        if not base.mineral_wall or bot.time < config.MINERAL_WALL_TIME or bot.townhalls.ready.amount < 2:
            return None
        if bot.macro.under_threat() or bot.scouting.read.response.hold_expansion or self._enemy_near(base.position):
            return None
        return base

    async def step(self) -> None:
        bot = self.bot
        base = self._wanted()
        if base is None:
            self._release()
            return
        if self._started < 0:
            self._started = bot.time
            log.info("[%s] opening the mineral wall to the third base", bot.time_formatted)
        if bot.time - self._started > config.MINERAL_WALL_TIMEOUT:
            log.info("[%s] mineral wall still standing, taking another third base", bot.time_formatted)
            self._gave_up = True
            self._release()
            return
        patches = [m for m in bot.mineral_field if any(m.position.distance_to(p) < 0.5 for p in base.mineral_wall)]
        if bot.time >= self._next_path_check:
            self._next_path_check = bot.time + 1.0
            # The whole wall comes down, not just a gap one probe fits through: the army uses it too.
            if not patches and await bot.client.query_pathing(bot.natural.towards(base.position, 5), base.position):
                self._path_open = True
                log.info("[%s] mineral wall open after %.0f s", bot.time_formatted, bot.time - self._started)
                self._release()
                return
        self._mine(patches)

    def _mine(self, patches) -> None:
        bot = self.bot
        self.crew &= bot.workers.tags
        want = min(config.MINERAL_WALL_PROBES, len(patches))
        while len(self.crew) < want and patches:
            w = bot.economy.pick_worker(patches[0].position)
            if w is None or w.tag in bot.reserved_workers:
                break
            self.crew.add(w.tag)
            bot.reserved_workers.add(w.tag)
            bot.economy.patch_of.pop(w.tag, None)
        taken: set[int] = set()
        free: list = []
        tags = {m.tag for m in patches}
        for w in bot.workers.tags_in(self.crew):
            if w.is_carrying_resource:
                # Small patches give their minerals in one or two trips; bring them home.
                if not w.is_returning:
                    w.return_resource()
            elif w.orders and w.orders[0].ability.id == AbilityId.HARVEST_GATHER and w.order_target in tags:
                taken.add(w.order_target)
            else:
                free.append(w)
        for w in free:
            left = [m for m in patches if m.tag not in taken]
            if not left:
                break
            m = min(left, key=lambda m: m.distance_to(w))
            taken.add(m.tag)
            w.gather(m)

    def _release(self) -> None:
        self.bot.reserved_workers -= self.crew
        self.crew.clear()
