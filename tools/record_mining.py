"""Record a short clip of the probes speed mining, with a live command / APM overlay.

    SC2PATH=~/StarCraftII python tools/record_mining.py --out mining.mp4

Runs the bot against an easy AI with StarCraft II's software renderer, points the camera at the
main mineral line at --start seconds and grabs every game frame for --seconds. Each frame shows
how many speed-mining commands the bot issued that frame and the worker APM over the last second.
Needs ffmpeg, Pillow and an EGL library (mesa) for the headless Linux client.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from sc2 import maps  # noqa: E402
from sc2.data import Difficulty, Race  # noqa: E402
from sc2.main import run_game  # noqa: E402
from sc2.player import Bot, Computer  # noqa: E402
from sc2.renderer import Renderer  # noqa: E402

from bot.main import BulwarkBot  # noqa: E402

FRAMES: list[tuple[int, int, bytes]] = []   # (width, height, rgb bytes)
GRAB = {"on": False}


async def _grab(self, observation) -> None:  # replaces Renderer.render: no window, just keep the pixels
    if GRAB["on"]:
        m = observation.observation.render_data.map
        FRAMES.append((m.size.x, m.size.y, bytes(m.data)))


Renderer.render = _grab


class RecordBot(BulwarkBot):
    def __init__(self, start: float, frames: int) -> None:
        super().__init__()
        self.rec_start = start
        self.rec_frames = frames
        self.commands: list[int] = []      # speed-mining commands issued per recorded frame
        self.mining_probes: list[int] = []
        self._last_count = 0
        self.done = False

    async def on_step(self, iteration: int) -> None:
        await super().on_step(iteration)
        if self.done:
            return
        if self.time >= self.rec_start and not GRAB["on"]:
            line = self.mineral_field.closer_than(10, self.start_location)
            await self.client.move_camera(line.center.towards(self.start_location, 2.5))
            self.client.game_step = 1       # every game frame (22.4 per second)
            self._last_count = self.economy.speed_mine_commands
            GRAB["on"] = True
            return
        if GRAB["on"]:
            n = self.economy.speed_mine_commands
            self.commands.append(n - self._last_count)
            self._last_count = n
            self.mining_probes.append(self.workers.filter(lambda w: w.distance_to(self.start_location) < 12).amount)
            if len(self.commands) >= self.rec_frames + 2:
                GRAB["on"] = False
                self.done = True
                await self.client.leave()


def overlay(frames, commands, probes, out: Path, fps: float) -> None:
    font_big = _font(34)
    font = _font(22)
    with tempfile.TemporaryDirectory() as tmp:
        # Frame i is the picture after the commands of step i were sent; skip the first (camera move).
        usable = min(len(frames) - 1, len(commands))
        for i in range(usable):
            w, h, data = frames[i + 1]
            img = Image.frombytes("RGB", (w, h), data)
            d = ImageDraw.Draw(img)
            window = commands[max(0, i - 21): i + 1]        # last second of game time (22.4 frames)
            apm = sum(window) * 60 * 22.4 / max(1, len(window))
            d.rectangle([0, 0, w, 92], fill=(0, 0, 0))
            d.text((16, 8), f"Worker APM: {apm:,.0f}", font=font_big, fill=(120, 230, 255))
            d.text((16, 52), f"commands this frame: {commands[i]:>2}   probes mining: {probes[i]}   "
                             f"t = {i / 22.4:.2f}s", font=font, fill=(230, 230, 230))
            # A flash bar for every command issued this frame.
            for k in range(commands[i]):
                x = w - 24 - k * 14
                d.rectangle([x, 20, x + 9, 72], fill=(255, 210, 60))
            img.save(Path(tmp) / f"{i:04d}.png")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", f"{fps}", "-i", f"{tmp}/%04d.png",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)], check=True)


def _font(size: int):
    for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", default="AcropolisLE")
    ap.add_argument("--start", type=float, default=150, help="game second to start recording")
    ap.add_argument("--seconds", type=float, default=2.0)
    ap.add_argument("--size", default="1280x720")
    ap.add_argument("--out", default="replays/speed-mining.mp4")
    args = ap.parse_args()
    w, h = (int(v) for v in args.size.split("x"))
    frames = round(args.seconds * 22.4)
    bot = RecordBot(args.start, frames)
    run_game(maps.get(args.map), [Bot(Race.Protoss, bot, name="Bulwark"), Computer(Race.Zerg, Difficulty.Easy)],
             realtime=False, rgb_render_config={"window_size": (w, h), "minimap_size": (128, 128)})
    print(f"grabbed {len(FRAMES)} frames, {sum(bot.commands)} commands")
    if len(FRAMES) < 3:
        print("no frames: the renderer did not produce images")
        return 1
    overlay(FRAMES, bot.commands, bot.mining_probes, Path(args.out), 22.4)
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
