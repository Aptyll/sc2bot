"""Films one stretch of a replay: python tools/youtube/render.py job.json part-number

job.json is written by film.py. The game draws every game step, the numbers go on top, and the pictures run
straight into ffmpeg, so nothing large lands on the disk.
"""

from __future__ import annotations

import asyncio
import gzip
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

from client import open_replay, sc
from hud import H, W, Hud, brighten

INTRO = 90        # pictures the names stay on the screen
ENDING = 112      # pictures of the result card


def encoder(path: str) -> subprocess.Popen:
    return subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", "112/5",
         "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-threads", "2", "-g", "45",
         "-pix_fmt", "yuv420p", "-vf", "scale=out_color_matrix=bt709:out_range=tv",
         "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", path],
        stdin=subprocess.PIPE)


async def render(job: dict, part: int) -> None:
    with gzip.open(job["scan"], "rt") as f:
        scan = json.load(f)
    shots = np.load(job["shots"])
    first, last = job["parts"][part]
    hud = Hud(scan, {int(k): v for k, v in job["names"].items()}, {int(k): v for k, v in job["races"].items()}, job["us"])
    options = sc.InterfaceOptions()
    options.render.resolution.x, options.render.resolution.y = W, H
    options.render.minimap_resolution.x = options.render.minimap_resolution.y = 16
    began = time.time()
    async with open_replay(Path(job["replay"]), options, render=True) as call:
        async def look_at(step: int, place: tuple[float, float, float] | None = None) -> None:
            action = sc.RequestObserverAction()
            move = action.actions.add().camera_move
            move.world_pos.x, move.world_pos.y, move.distance = map(float, place or shots[min(step, len(shots) - 1)])
            await call(obs_action=action)

        def still(reply: sc.Response) -> Image.Image | None:
            drawn = reply.observation.observation.render_data.map
            return Image.frombytes("RGB", (drawn.size.x, drawn.size.y), drawn.data) if drawn.size.x else None

        close_step, *close_place = job.get("closeup") or (-1, 0, 0)

        done = 0
        while done < first - 3:  # short hops, so that a slow machine never waits too long for one answer
            hop = min(1000, first - 3 - done)
            await call(step=sc.RequestStep(count=hop))
            await call(observation=sc.RequestObservation())
            done += hop
        await look_at(first)
        if first > done:
            await call(step=sc.RequestStep(count=first - done))
        ready = time.time()
        out, picture = encoder(job["out"] % part), None
        for step in range(first, last):
            reply = await call(observation=sc.RequestObservation())
            game = still(reply)
            if step == close_step + 1 and game:  # this one is the close-up for the thumbnail: the film shows the last one again
                game.save(job["still"])
            elif game:
                picture = hud.draw(brighten(game), step, shots[step])
                if step < INTRO:
                    picture = hud.intro(picture, step / INTRO)
            if picture is None:
                raise RuntimeError(f"the game drew nothing at step {step}")
            out.stdin.write(picture.tobytes())
            if reply.observation.player_result:
                break
            await look_at(step + 1, (*close_place, 8.0) if step == close_step else None)
            await call(step=sc.RequestStep(count=1))
            if (step - first) % 500 == 499:
                print(f"part {part}: {step + 1 - first}/{last - first}, {(step + 1 - first) / (time.time() - ready):.1f} a second", flush=True)
        if last >= scan["loops"]:
            for n in range(ENDING):
                out.stdin.write(hud.ending(picture, n / 10).tobytes())
        out.stdin.close()
        if out.wait():
            raise RuntimeError("ffmpeg failed")
    print(f"part {part} done: {ready - began:.0f} s to get there, {time.time() - ready:.0f} s of filming", flush=True)


if __name__ == "__main__":
    asyncio.run(render(json.loads(Path(sys.argv[1]).read_text()), int(sys.argv[2])))
