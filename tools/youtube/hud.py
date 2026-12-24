"""What the picture from the game lacks: names, supply, workers, army, losses, clock and minimap.

Sized for a phone: the smallest text is about 1/36 of the picture's height.
"""

from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1920, 1080
FONT = "/usr/share/fonts/opentype/inter/InterDisplay-%s.otf"  # Debian/Ubuntu package fonts-inter
WHITE, SOFT, DARK, GOLD, RED = (246, 248, 250), (176, 186, 198), (9, 12, 17), (255, 205, 64), (255, 92, 72)
TEAM = {1: (255, 84, 76), 2: (74, 148, 255)}  # the colors the game gives player 1 and player 2
BAR = 104          # height of the bar at the top
MAP = 300          # longest side of the minimap


@lru_cache(None)
def font(size: int, weight: str = "ExtraBold") -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT % weight, size)


def brighten(im: Image.Image) -> Image.Image:
    """The game renders dark without its own lighting pass; phones outdoors need more."""
    return im.point(_GAMMA).convert("RGB", _COLOR)


_GAMMA = [min(255, int(255 * (v / 255) ** 0.72 * 1.05)) for v in range(256)] * 3
_S = 1.25  # saturation
_COLOR = tuple(v for row in range(3) for v in
               [(1 - _S) * g + (_S if col == row else 0) for col, g in enumerate((0.299, 0.587, 0.114))] + [0])


def short(value: int) -> str:
    """10625 -> 10.6k, so that neighbours never touch."""
    return f"{value:,}" if value < 10000 else f"{value / 1000:.1f}k"


def tally(scan: dict) -> list[dict]:
    """For every look, per player: supply, workers, army value, value lost so far."""
    kinds = scan["kinds"]
    lost, deaths, rows = {1: 0, 2: 0}, sorted(scan["deaths"]), []
    n = 0
    for loop, units in scan["looks"]:
        while n < len(deaths) and deaths[n][0] <= loop:
            _, owner, kind, _, _ = deaths[n]
            k = kinds[str(kind)]
            # Buildings count too, but not eggs, larvae, broodlings and other things nobody paid for.
            lost[owner] += k["cost"] if (k["food"] > 0 or k["building"]) and "PhaseShift" not in k["name"] else 0
            n += 1
        row = {p: {"supply": 0.0, "workers": 0, "army": 0, "lost": lost[p]} for p in (1, 2)}
        for _, owner, kind, _, _, _, built in units:
            k = kinds[str(kind)]
            if built < 1 or k["building"] or "PhaseShift" in k["name"]:  # an Adept's shade is not a unit
                continue
            row[owner]["supply"] += k["food"]
            if k["worker"]:
                row[owner]["workers"] += 1
            elif k["food"] > 0:
                row[owner]["army"] += k["cost"]
        rows.append(row)
    return rows


class Hud:
    def __init__(self, scan: dict, names: dict[int, str], races: dict[int, str], us: int) -> None:
        self.scan, self.names, self.races, self.us = scan, names, races, us
        self.rows = tally(scan)
        self.step = scan["looks"][1][0] - scan["looks"][0][0]
        x0, y0, x1, y1 = scan["area"]
        self.scale = MAP / max(x1 - x0, y1 - y0)
        self.map_size = (round((x1 - x0) * self.scale), round((y1 - y0) * self.scale))
        self.ground = self._terrain()

    def _terrain(self) -> Image.Image:
        width, height = self.scan["size"]
        high = np.array(self.scan["height"], np.uint8).reshape(height, width).astype(float)
        bits, raw = self.scan["paths"]
        walk = np.unpackbits(np.array(raw, np.uint8))[:width * height] if bits == 1 else np.array(raw)
        walk = walk.reshape(height, width) > 0
        x0, y0, x1, y1 = self.scan["area"]
        high, walk = high[y0:y1, x0:x1], walk[y0:y1, x0:x1]
        shade = (high - high.min()) / max(1, np.ptp(high))
        gray = np.where(walk, 46 + 70 * shade, 14)
        rgb = np.stack([gray * .86, gray * .95, gray * 1.1], -1).clip(0, 255).astype(np.uint8)
        return Image.fromarray(rgb[::-1].copy()).resize(self.map_size, Image.BILINEAR)

    def _spot(self, x: float, y: float) -> tuple[float, float]:
        x0, _, _, y1 = self.scan["area"]
        return (x - x0) * self.scale, (y1 - y) * self.scale

    @lru_cache(4)
    def _dots(self, look: int) -> Image.Image:
        im = self.ground.copy()
        d = ImageDraw.Draw(im)
        kinds = self.scan["kinds"]
        units = self.scan["looks"][look][1]
        for buildings in (True, False):
            for _, owner, kind, x, y, _, _ in units:
                k = kinds[str(kind)]
                if k["building"] != buildings or (not buildings and k["food"] <= 0):
                    continue
                r = 3.4 if buildings else 1.5 if k["worker"] else 2.4
                px, py = self._spot(x, y)
                color = TEAM[owner] if buildings or not k["worker"] else tuple(int(c * .75) for c in TEAM[owner])
                d.rectangle([px - r, py - r, px + r, py + r], fill=color)
        return im

    @lru_cache(4)
    def _bar(self, look: int, second: int) -> Image.Image:
        im = Image.new("RGB", (W, BAR), DARK)
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([W // 2 - 108, -20, W // 2 + 108, BAR - 14], 18, fill=(28, 34, 44))
        d.text((W // 2, 45), f"{second // 60}:{second % 60:02d}", font=font(60, "Black"), fill=WHITE, anchor="mm")
        order = (self.us, 3 - self.us)  # our bot is always on the left
        for side, p in enumerate(order):
            flip = (lambda x: x) if side == 0 else (lambda x: W - x)
            near, r = ("l", self.rows[look][p])[0:2] if side == 0 else ("r", self.rows[look][p])
            d.rectangle(sorted_box(flip(0), 0, flip(12), BAR), fill=TEAM[p])
            name = self.names[p]
            size = 46
            while font(size, "Black").getlength(name) > 300:
                size -= 2
            d.text((flip(34), 58), name, font=font(size, "Black"), fill=WHITE, anchor=near + "s")
            d.text((flip(34), 91), self.races[p], font=font(27, "SemiBold"), fill=TEAM[p], anchor=near + "s")
            for n, (label, value, color) in enumerate((
                    ("Supply", f"{math.floor(r['supply'])}", WHITE), ("Workers", f"{r['workers']}", WHITE),
                    ("Army", short(r['army']), WHITE), ("Lost", short(r['lost']), SOFT))):
                x = flip((400, 505, 630, 765)[n])
                d.text((x, 56), value, font=font(42, "ExtraBold"), fill=color, anchor="ms")
                d.text((x, 91), label, font=font(27, "SemiBold"), fill=SOFT, anchor="ms")
        return im

    def draw(self, im: Image.Image, loop: int, camera: np.ndarray) -> Image.Image:
        look = min(len(self.rows) - 1, loop // self.step)
        im.paste(self._bar(look, int(loop / 22.4)), (0, 0))
        small = self._dots(look).copy()
        d = ImageDraw.Draw(small)
        x, y, dist = camera
        px, py = self._spot(x, y)
        # What the camera sees is about 0.98 x 0.6 of its distance.
        dx, dy = dist * .49 * self.scale, dist * .30 * self.scale
        d.rectangle([px - dx, py - dy, px + dx, py + dy], outline=WHITE, width=2)
        left, top = 24, H - 24 - small.height
        im.paste((40, 48, 60), (left - 4, top - 4, left + small.width + 4, top + small.height + 4))
        im.paste(small, (left, top))
        return im

    def intro(self, im: Image.Image, k: float) -> Image.Image:
        """Who plays, over the first seconds. k runs 0..1 over its life."""
        a = min(1, (1 - k) * 5)
        if a <= 0:
            return im
        layer = im.copy()
        d = ImageDraw.Draw(layer)
        d.rectangle([0, 400, W, 720], fill=DARK)
        us, foe = self.us, 3 - self.us
        d.text((W // 2 - 90, 560), self.names[us], font=self._fit(self.names[us]), fill=WHITE, anchor="rs")
        d.text((W // 2 + 90, 560), self.names[foe], font=self._fit(self.names[foe]), fill=WHITE, anchor="ls")
        d.text((W // 2, 552), "vs", font=font(64, "SemiBold"), fill=SOFT, anchor="ms")
        d.text((W // 2 - 90, 640), self.races[us], font=font(46, "SemiBold"), fill=TEAM[us], anchor="rs")
        d.text((W // 2 + 90, 640), self.races[foe], font=font(46, "SemiBold"), fill=TEAM[foe], anchor="ls")
        return Image.blend(im, layer, a * .92)

    @staticmethod
    def _fit(name: str) -> ImageFont.FreeTypeFont:
        size = 120
        while font(size, "Black").getlength(name) > 760:
            size -= 4
        return font(size, "Black")

    def ending(self, im: Image.Image, k: float) -> Image.Image:
        """The replay holds no victory screen, so the result gets a card. k runs 0..1 as it comes in."""
        soft = im.resize((W // 6, H // 6), Image.BILINEAR).filter(ImageFilter.GaussianBlur(4)).resize((W, H), Image.BILINEAR)
        card = Image.blend(soft, Image.new("RGB", (W, H), DARK), .62)
        d = ImageDraw.Draw(card)
        result = self.scan["result"].get(self.us) or self.scan["result"].get(str(self.us))
        text, color = {"Victory": ("wins", GOLD), "Defeat": ("loses", RED)}.get(result, ("ties", WHITE))
        end = self.rows[-1]
        seconds = int(self.scan["loops"] / 22.4)
        d.text((W // 2, 470), f"{self.names[self.us]} {text}", font=font(170, "Black"), fill=color, anchor="ms")
        d.text((W // 2, 590), f"against {self.names[3 - self.us]} in {seconds // 60}:{seconds % 60:02d}",
               font=font(64, "ExtraBold"), fill=WHITE, anchor="ms")
        d.text((W // 2, 700), f"Lost {end[self.us]['lost']:,}   Destroyed {end[3 - self.us]['lost']:,}",
               font=font(48, "SemiBold"), fill=SOFT, anchor="ms")
        return Image.blend(im, card, min(1, k))


def sorted_box(xa: float, ya: float, xb: float, yb: float) -> list[float]:
    return [min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb)]
