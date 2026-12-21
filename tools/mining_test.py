"""Measure mining income with speed mining on and off, nothing else running.

    SC2PATH=~/StarCraftII python tools/mining_test.py --workers 16 --speed-mining 1

The bot only trains probes up to --workers (one pylon for supply), every probe mines minerals,
and minerals collected between --from and --to game seconds are reported per worker per minute.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sc2 import maps  # noqa: E402
from sc2.data import Difficulty, Race  # noqa: E402
from sc2.ids.unit_typeid import UnitTypeId as U  # noqa: E402
from sc2.main import run_game  # noqa: E402
from sc2.player import Bot, Computer  # noqa: E402

from bot.main import BulwarkBot  # noqa: E402


class MiningBot(BulwarkBot):
    def __init__(self, workers: int, speed: bool, t0: float, t1: float) -> None:
        super().__init__()
        self.target_workers = workers
        self.speed = speed
        self.t0, self.t1 = t0, t1
        self.m0: float | None = None
        self.result: dict | None = None

    async def on_step(self, iteration: int) -> None:
        self.economy.speed_mining = self.speed
        self.economy.gas_workers_wanted = 0
        self.economy.step()
        nexus = self.townhalls.first
        if self.workers.amount + self.already_pending(U.PROBE) < self.target_workers and nexus.is_idle \
                and self.can_afford(U.PROBE) and self.supply_left > 0:
            nexus.train(U.PROBE)
        if self.supply_left < 3 and not self.already_pending(U.PYLON) and self.can_afford(U.PYLON) and self.supply_cap < 23:
            spot = nexus.position.towards(self.game_info.map_center, 8)
            pos = await self.find_placement(U.PYLON, spot, placement_step=1)
            worker = self.workers.closest_to(pos) if pos else None
            if worker:
                worker.build(U.PYLON, pos)
        collected = self.state.score.collected_minerals
        if self.m0 is None and self.time >= self.t0:
            self.m0 = collected
            self.workers_at_t0 = self.workers.amount
        if self.result is None and self.time >= self.t1 and self.m0 is not None:
            minutes = (self.t1 - self.t0) / 60
            self.result = {
                "speed_mining": self.speed, "workers": self.workers.amount, "workers_at_start": self.workers_at_t0,
                "minerals": collected - self.m0, "per_worker_per_min": (collected - self.m0) / self.workers.amount / minutes,
                "commands": self.economy.speed_mine_commands, "map": self.game_info.map_name,
            }
            print("RESULT " + json.dumps(self.result), flush=True)
            await self.client.leave()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", default="AcropolisLE")
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--speed-mining", type=int, default=1)
    ap.add_argument("--from", dest="t0", type=float, default=150)
    ap.add_argument("--to", dest="t1", type=float, default=390)
    args = ap.parse_args()
    bot = MiningBot(args.workers, bool(args.speed_mining), args.t0, args.t1)
    run_game(maps.get(args.map), [Bot(Race.Protoss, bot, name="Bulwark"), Computer(Race.Terran, Difficulty.VeryEasy)],
             realtime=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
