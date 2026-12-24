"""Can Bulwark find and kill the very last buildings? Plays it against a Terran that never fights and hides.

    python tools/finish_lab.py --map UltraloveAIE_v2 --seed 1

The practice Terran gets a small base for free, makes no army, and lifts its Barracks, Factory and Starport off once
we attack: each flies to a place nobody can walk to. A ladder game was tied at 45:00 against 0 workers, two
Refineries and a Starport. Prints when the game ended, or what was still standing at the time limit.
Two game clients run side by side.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sc2 import maps  # noqa: E402
from sc2.bot_ai import BotAI  # noqa: E402
from sc2.data import Race  # noqa: E402
from sc2.ids.ability_id import AbilityId  # noqa: E402
from sc2.ids.unit_typeid import UnitTypeId as U  # noqa: E402
from sc2.main import run_game  # noqa: E402
from sc2.player import Bot  # noqa: E402
from sc2.position import Point2  # noqa: E402

from bot.main import BulwarkBot  # noqa: E402

LIFT = {U.BARRACKS: AbilityId.LIFT_BARRACKS, U.FACTORY: AbilityId.LIFT_FACTORY, U.STARPORT: AbilityId.LIFT_STARPORT}


class Hider(BotAI):
    """Mines, owns a few buildings, and hides what can fly."""

    async def on_start(self) -> None:
        self.client.game_step = 8
        self.spots: dict[int, Point2] = {}
        area = self.game_info.playable_area
        grid = [Point2((x, y)) for x in range(area.x + 3, area.x + area.width - 2, 4)
                for y in range(area.y + 3, area.y + area.height - 2, 4)]
        near = [Point2((dx, dy)) for dx in range(-8, 9, 4) for dy in range(-8, 9, 4)]
        self.hideouts = [p for p in grid if not any(
            self.in_map_bounds(p + d) and self.in_pathing_grid(p + d) for d in near)]
        self.hideouts.sort(key=lambda p: -p.distance_to(self.enemy_start_locations[0]))
        home = self.start_location.towards(self.game_info.map_center, 9)
        for kind in LIFT:
            at = await self.find_placement(kind, home, 25, placement_step=3)
            if at:
                await self.client.debug_create_unit([[kind, 1, at, self.player_id]])
                await self.client.step(2)
                home = home.towards(self.start_location, -4)

    async def on_step(self, iteration: int) -> None:
        if iteration == 40:
            for geyser in self.vespene_geyser.closer_than(12, self.start_location):
                self.workers.random.build_gas(geyser)
        attacked = any(s.health < 0.9 * s.health_max for s in self.structures.ready)
        for s in self.structures:
            if s.type_id in LIFT and attacked and s.is_ready:
                s(LIFT[s.type_id])
            elif s.is_flying and self.hideouts:
                spot = self.spots.setdefault(s.tag, self.hideouts[(len(self.spots) * 7) % len(self.hideouts)])
                if s.distance_to(spot) > 2:
                    s.move(spot)
        if iteration % 40 == 0:
            await self.distribute_workers()


class Reporter(BulwarkBot):
    limit = 1500.0

    async def on_step(self, iteration: int) -> None:
        if self.time >= self.limit:
            print(f"NOT FINISHED at {self.time_formatted}: we know of "
                  f"{[(s.type_id.name, s.position.rounded) for s in self.scouting.structures.values()]}", flush=True)
            await self.client.leave()
            return
        await super().on_step(iteration)

    async def on_end(self, game_result) -> None:
        print(f"Game over: {game_result.name} at {self.time_formatted}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--map", default="UltraloveAIE_v2")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--time-limit", type=int, default=1500, help="game seconds")
    ap.add_argument("--debug", action="store_true", help="print the bot's decisions")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO if args.debug else logging.WARNING, format="%(message)s")
    Reporter.limit = args.time_limit
    run_game(maps.get(args.map), [Bot(Race.Protoss, Reporter()), Bot(Race.Terran, Hider())], realtime=False,
             random_seed=args.seed, game_time_limit=args.time_limit + 20)
    return 0


if __name__ == "__main__":
    sys.exit(main())
