"""Stage the minutes after a lost fight, and measure whether we come back from it.

    python tools/stage_comeback.py --map PylonAIE_v4 --race terran --seed 1
    BULWARK_REGROUP=0 python tools/stage_comeback.py ...        # the same with new units joining one by one

Bulwark plays its normal game against a bot that does nothing. At --at seconds all but a quarter of our army
disappears, and an army worth --share of what we had walks from their side to our front base and on from base to base,
with --more (resources per minute) of new units following every 20 seconds.
Four minutes later (or when one side is dead) it prints one JSON line: what is left, what we lost and what we killed.
"""

from __future__ import annotations

import argparse
import json
import logging
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sc2 import maps  # noqa: E402
from sc2.bot_ai import BotAI  # noqa: E402
from sc2.data import Race  # noqa: E402
from sc2.ids.unit_typeid import UnitTypeId as U  # noqa: E402
from sc2.main import run_game  # noqa: E402
from sc2.player import Bot  # noqa: E402
from sc2.position import Point2  # noqa: E402

from bot.main import BulwarkBot  # noqa: E402
from tools.stage_attacks import RACES  # noqa: E402

ARMY = {"terran": {U.MARINE: 14, U.MARAUDER: 6, U.SIEGETANK: 2}, "zerg": {U.ROACH: 12, U.HYDRALISK: 5, U.ZERGLING: 12},
        "protoss": {U.STALKER: 9, U.IMMORTAL: 3, U.ZEALOT: 5}}
IDLE = {U.SCV, U.DRONE, U.PROBE, U.OVERLORD, U.LARVA}
MEASURE = 240


class Shared:
    order: tuple | None = None      # (units, where)
    halls: list = []                # our townhalls, for the attacker to walk to


class Attacker(BotAI):
    async def on_start(self):
        self.client.game_step = 4
        self.sent = False

    async def on_step(self, iteration):
        if Shared.order is not None:
            units, where = Shared.order
            Shared.order, self.sent = None, True
            await self.client.debug_create_unit([[t, n, where, self.player_id] for t, n in units.items()])
        fighters = self.units.exclude_type(IDLE)
        if self.sent and iteration % 8 == 0 and fighters and Shared.halls:
            goal = min(Shared.halls, key=lambda p: p.distance_to(fighters.center))
            for u in fighters:
                if u.is_idle or u.is_attacking and isinstance(u.order_target, Point2) and u.order_target.distance_to(goal) > 2:
                    u.attack(goal)


class Staged(BulwarkBot):
    at, share, more, race_name = 540, 0.8, 1500.0, "terran"

    async def on_start(self):
        await super().on_start()
        self.before = self.score_from = None
        self.reported = False

    def wave(self, value):
        """Units of their mix worth about `value`."""
        piece = ARMY[self.race_name]
        cost = {t: self.calculate_unit_value(t).minerals + self.calculate_unit_value(t).vespene for t in piece}
        each = sum(cost[t] * n for t, n in piece.items())
        return {t: max(1, round(n * value / each)) for t, n in piece.items()}

    async def on_step(self, iteration):
        await super().on_step(iteration)
        Shared.halls = [h.position for h in self.townhalls]
        if self.before is None and self.time >= self.at:
            army = self.army.units()
            worth = sum(c.minerals + c.vespene for c in (self.calculate_unit_value(u.type_id) for u in army))
            gone = sorted(army, key=lambda u: u.tag)[len(army) // 4:]
            await self.client.debug_kill_unit({u.tag for u in gone})
            front = self.army.posts.outer()[0]
            path = self.army.posts.ground.path_to_enemy(front.position)
            self.gate = Point2(path[min(55, len(path) - 1)])
            Shared.order = self.wave(self.share * worth), self.gate
            self.next_wave = self.at + 20
            self.before = None if not army else {"worth": round(worth), "bases": self.townhalls.ready.amount,
                                                "probes": self.workers.amount}
        elif self.before is not None:
            s = self.state.score
            now = {"lost": s.lost_minerals_army + s.lost_vespene_army, "killed": s.killed_minerals_army + s.killed_vespene_army}
            if self.time > self.at + 2 and self.score_from is None:
                self.score_from = now
            if self.time >= self.next_wave and self.more:
                self.next_wave += 20
                Shared.order = self.wave(self.more / 3), self.gate
            if self.time > self.at + MEASURE or not self.townhalls:
                self.report("stopped")
                await self.client.leave()

    async def on_end(self, game_result):
        self.report(game_result.name)      # our strikes sometimes finish the passive opponent

    def report(self, how):
        if self.reported or self.score_from is None:
            return
        self.reported = True
        s = self.state.score
        now = {"lost": s.lost_minerals_army + s.lost_vespene_army, "killed": s.killed_minerals_army + s.killed_vespene_army}
        seen = self.enemy_units.exclude_type(IDLE)
        print("RESULT " + json.dumps({
            "map": self.game_info.map_name, "race": self.race_name, "share": self.share, "regroups": [self.army.regroup.times, round(self.army.regroup.seconds)],
            "bases": f"{self.before['bases']}->{self.townhalls.ready.amount}",
            "probes": f"{self.before['probes']}->{self.workers.amount}", "army_before": self.before["worth"],
            "army_now": round(self.army.value(self.army.units())), "enemy_in_sight": round(self.army.value(seen)),
            "lost": round(now["lost"] - self.score_from["lost"]), "killed": round(now["killed"] - self.score_from["killed"]),
            "ended": round(self.time), "how": how, "errors": self.errors}), flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--map", default="PylonAIE_v4")
    ap.add_argument("--race", default="terran", choices=RACES)
    ap.add_argument("--at", type=int, default=540)
    ap.add_argument("--share", type=float, default=0.8, help="value of their army as a share of ours before the lost fight")
    ap.add_argument("--more", type=float, default=1500.0, help="resources per minute of new units that follow their army")
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    random.seed(args.seed)
    Staged.at, Staged.share, Staged.more, Staged.race_name = args.at, args.share, args.more, args.race
    run_game(maps.get(args.map), [Bot(Race.Protoss, Staged()), Bot(RACES[args.race], Attacker())], realtime=False,
             game_time_limit=args.at + MEASURE + 60, random_seed=args.seed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
