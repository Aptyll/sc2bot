"""Draw the planned main base layout for every saved map grid, without StarCraft II.

    python tools/layout_preview.py --out layout-preview.png [--maps LeyLines Pylon]

Orange = 3x3 buildings, purple = 3x3 spots that only get buildings no unit walks out of, green = pylons,
yellow = the road to the ramp, beige = kept free, red = corners a unit couldn't leave, blue = resources.
Needs Pillow. Grids come from tests/data/walls (tools/wall_preview.py makes new ones).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from bot.layout import plan_layout  # noqa: E402
from bot.wall import _footprint  # noqa: E402
from tests.test_layout import resources  # noqa: E402

SCALE = 6
HALF = 33  # cells shown to each side of the nexus


def draw(path: Path) -> Image.Image:
    z = np.load(path)
    start, natural = tuple(map(float, z["main"])), tuple(map(float, z["natural"]))
    blocked = {tuple(int(v) for v in c) for c in z["blocked"]}
    layout = plan_layout(z["walk"], z["place"], start, natural, *resources(blocked, start), blocked=blocked)
    walk = z["walk"].astype(bool)
    img = np.zeros((*walk.shape, 3), np.uint8)
    img[walk] = (75, 75, 75)
    spots = 0
    if layout is not None:
        spots = len(layout.buildings)
        layers = [(layout.main, (120, 120, 120)), (layout.keep & layout.main, (150, 140, 110)),
                  (layout.pockets, (230, 60, 60)), (layout.road, (230, 200, 80))]
        for cells, colour in layers:
            for x, y in cells:
                img[y, x] = colour
    for x, y in blocked:
        img[y, x] = (60, 120, 255)
    for x, y in _footprint(start, 5):
        img[y, x] = (255, 255, 255)
    big = Image.fromarray(np.repeat(np.repeat(img, SCALE, 0), SCALE, 1))
    pen = ImageDraw.Draw(big)
    for block in layout.blocks if layout else []:
        for spots_of, half, colour in ((block.buildings, 1.5, (230, 120, 40)), (block.pylons, 1.0, (40, 200, 90))):
            for x, y in spots_of:
                fill = (170, 80, 200) if half == 1.5 and (x, y) not in layout.exits else colour
                pen.rectangle([(x - half) * SCALE, (y - half) * SCALE, (x + half) * SCALE - 1, (y + half) * SCALE - 1],
                              fill=fill, outline=(40, 25, 10))
    cx, cy, r = int(start[0] * SCALE), int(start[1] * SCALE), HALF * SCALE
    tile = big.crop((cx - r, cy - r, cx + r, cy + r)).transpose(Image.FLIP_TOP_BOTTOM)  # y up, like the minimap
    ImageDraw.Draw(tile).text((5, 5), f"{path.stem}: {spots} buildings", fill=(255, 255, 0))
    return tile


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--maps", nargs="*", default=[], help="only maps whose name contains one of these")
    ap.add_argument("--out", default="layout-preview.png")
    args = ap.parse_args()
    paths = [p for p in sorted((ROOT / "tests" / "data" / "walls").glob("*.npz"))
             if not args.maps or any(m.lower() in p.stem.lower() for m in args.maps)]
    if not paths:
        print("no saved grid matches")
        return 1
    tiles = [draw(p) for p in paths]
    columns, side = min(6, len(tiles)), tiles[0].width
    sheet = Image.new("RGB", (columns * side, -(-len(tiles) // columns) * side))
    for i, tile in enumerate(tiles):
        sheet.paste(tile, (i % columns * side, i // columns * side))
    sheet.save(args.out)
    print(f"{len(tiles)} maps -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
