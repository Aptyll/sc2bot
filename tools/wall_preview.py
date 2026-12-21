"""Render the natural wall plan for every map, from both spawns, without playing a game out.

    SC2PATH=~/StarCraftII python tools/wall_preview.py --maps AcropolisLE ThunderbirdLE --out wall-previews

Starts a game per map, computes the plan from the real pathing/placement grids, saves a PNG
(grey = walkable, dark = cliffs, yellow = choke line, blue = wall buildings, green = pylon, cyan =
battery, white = nexus) and leaves. Needs Pillow.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image
from sc2 import maps
from sc2.bot_ai import BotAI
from sc2.data import Difficulty, Race
from sc2.main import run_game
from sc2.player import Bot, Computer

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bot.wall import _footprint  # noqa: E402
from bot.wall_planner import natural_wall_plan  # noqa: E402

SCALE = 8


class Preview(BotAI):
    def __init__(self, out: Path) -> None:
        super().__init__()
        self.out = out

    async def on_step(self, iteration: int) -> None:
        t0 = time.perf_counter()
        os.environ["BULWARK_WALL_DUMP"] = str(self.out / f"{self.game_info.map_name.replace(' ', '')}-{int(self.start_location.x)}x{int(self.start_location.y)}.npz")
        plan, natural = natural_wall_plan(self)
        ms = (time.perf_counter() - t0) * 1000
        walk = self.game_info.pathing_grid.data_numpy.astype(bool)
        place = self.game_info.placement_grid.data_numpy.astype(bool)
        h, w = walk.shape
        img = np.zeros((h, w, 3), dtype=np.uint8)
        img[walk] = (90, 90, 90)
        img[place] = (130, 130, 130)
        for m in self.mineral_field:
            img[int(m.position.y), int(m.position.x)] = (60, 120, 255)
        if natural is not None:
            for x, y in _footprint((natural.x, natural.y), 5):
                img[y, x] = (255, 255, 255)
        sx, sy = int(self.start_location.x), int(self.start_location.y)
        img[sy - 1:sy + 2, sx - 1:sx + 2] = (255, 0, 255)  # our main
        ramp = self.main_base_ramp.top_center
        img[int(ramp.y), int(ramp.x)] = (255, 120, 0)
        name = f"{self.game_info.map_name.replace(' ', '')}-{int(self.start_location.x)}x{int(self.start_location.y)}"
        if plan is not None:
            for x, y in plan.line:
                img[y, x] = (255, 220, 0)
            for b in plan.buildings:
                for x, y in _footprint(b, 3):
                    img[y, x] = (40, 80, 255)
            if plan.pylon:
                for x, y in _footprint(plan.pylon, 2):
                    img[y, x] = (0, 200, 0)
            if plan.battery:
                for x, y in _footprint(plan.battery, 2):
                    img[y, x] = (0, 230, 230)
            print(f"{name}: choke width {plan.width} at k={plan.k}, {len(plan.buildings)} buildings, "
                  f"gap {len(plan.gap)}, pylon {plan.pylon}, battery {plan.battery}, {ms:.0f} ms", flush=True)
        else:
            print(f"{name}: no plan ({ms:.0f} ms)", flush=True)
        # Crop around the natural for a readable picture.
        if natural is not None:
            cx, cy = int(natural.x), int(natural.y)
            img = img[max(0, cy - 40):cy + 40, max(0, cx - 40):cx + 40]
        img = np.flipud(img)  # y up, like the minimap
        Image.fromarray(img).resize((img.shape[1] * SCALE, img.shape[0] * SCALE), Image.NEAREST).save(self.out / f"{name}.png")
        await self.client.leave()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--maps", nargs="+", required=True)
    ap.add_argument("--out", default="wall-previews")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for m in args.maps:
        for _ in range(2):  # both spawns (random start: run twice, usually covers both)
            try:
                run_game(maps.get(m), [Bot(Race.Protoss, Preview(out)), Computer(Race.Zerg, Difficulty.Easy)], realtime=False)
            except Exception as e:  # noqa: BLE001
                print(f"{m}: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
