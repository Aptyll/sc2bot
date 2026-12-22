"""Play Bulwark against a practice bot that copies an early pool rush we lost to on the ladder (2026-12-22).

    python tools/pool_rush.py --map TorchesAIE_v4 --seed 1

The practice bot starts its spawning pool at ~0:17, makes only zerglings, attacks with the first 12 (they arrive at
~2:25) and goes for the probes. It keeps sending zerglings after that. Prints our probes, units and losses over time.
Two game clients run side by side: at most 2 of these at once on 4 cores. Set PYTHONHASHSEED=0 to compare two
versions of the bot fairly.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sc2 import maps  # noqa: E402
from sc2.bot_ai import BotAI  # noqa: E402
from sc2.data import Race  # noqa: E402
from sc2.ids.unit_typeid import UnitTypeId as U  # noqa: E402
from sc2.main import run_game  # noqa: E402
from sc2.player import Bot  # noqa: E402

from bot.main import BulwarkBot  # noqa: E402

FIRST_WAVE = 12


class PoolRush(BotAI):
    def __init__(self) -> None:
        super().__init__()
        self.attacking = False

    async def on_step(self, iteration: int) -> None:
        if not self.townhalls.ready:
            return
        hatchery = self.townhalls.ready.first
        if not self.structures(U.SPAWNINGPOOL) and not self.already_pending(U.SPAWNINGPOOL):
            if self.can_afford(U.SPAWNINGPOOL):
                await self.build(U.SPAWNINGPOOL, near=hatchery.position.towards(self.game_info.map_center, 6))
            return
        self.train(hatchery)
        if iteration % 8 == 0:
            await self.distribute_workers()
        self.attack(iteration)

    def train(self, hatchery) -> None:
        pool = self.structures(U.SPAWNINGPOOL).ready
        for larva in self.larva:
            if self.supply_left < 2:
                if not self.already_pending(U.OVERLORD) and self.can_afford(U.OVERLORD):
                    larva.train(U.OVERLORD)
                break
            if not pool:
                if self.supply_workers < 14 and self.can_afford(U.DRONE):
                    larva.train(U.DRONE)
                break
            if self.can_afford(U.ZERGLING):
                larva.train(U.ZERGLING)
        queens = self.units(U.QUEEN).amount + self.already_pending(U.QUEEN)
        if pool and hatchery.is_idle and queens < 1 and self.time > 150 and self.can_afford(U.QUEEN):
            hatchery.train(U.QUEEN)

    def attack(self, iteration: int) -> None:
        zerglings = self.units(U.ZERGLING)
        self.attacking = self.attacking or zerglings.amount >= FIRST_WAVE
        if not self.attacking:
            return
        target = self.enemy_start_locations[0]
        probes = self.enemy_units.of_type({U.PROBE})
        for z in zerglings:
            near = self.enemy_units.closer_than(2.0, z)
            if near and z.weapon_cooldown <= 0:
                if not z.is_attacking:
                    z.attack(near.closest_to(z))
            elif probes and z.distance_to(target) < 22:
                if z.is_idle or z.is_moving:
                    z.attack(probes.closest_to(z))
            elif z.is_idle or iteration % 30 == 0:
                if z.distance_to(target) < 12:
                    z.attack(target)
                else:
                    z.move(target)


class Reporter(BulwarkBot):
    """Bulwark, printing a line every 15 s, and leaving at the time limit."""

    def __init__(self, limit: float) -> None:
        super().__init__()
        self.limit = limit
        self.next_line = 120.0

    async def on_step(self, iteration: int) -> None:
        if self.time >= self.limit:
            await self.client.leave()
            return
        await super().on_step(iteration)
        if self.time >= self.next_line:
            self.next_line += 15
            print(f"{self.time_formatted}  probes {self.workers.amount:>2}  probes lost {self.probes_lost:>2}"
                  f"  army units {self.army.units().amount:>2}  gateways {self.macro.count(U.GATEWAY):.0f}"
                  f"  read {self.scouting.read.summary()}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", default="TorchesAIE_v4")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--time-limit", type=int, default=300)
    ap.add_argument("--replay", default=None)
    args = ap.parse_args()
    run_game(maps.get(args.map), [Bot(Race.Protoss, Reporter(args.time_limit)), Bot(Race.Zerg, PoolRush())],
             realtime=False, random_seed=args.seed, game_time_limit=args.time_limit + 10, save_replay_as=args.replay)
    return 0


if __name__ == "__main__":
    sys.exit(main())
