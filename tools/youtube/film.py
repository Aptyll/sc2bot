"""Turns a match of Bulwark on AI Arena into a video for YouTube.

    python tools/youtube/film.py 5231586 out/          # out/5231586.mp4, .jpg and .json
    python tools/youtube/film.py 5231586 out/ --plan   # only the camera plan, no filming (seconds after the first time)

Needs Linux with StarCraft II 4.10 (SC2PATH), ffmpeg and the packages in tools/youtube/setup.sh. A 14 minute match
takes about 20 to 30 minutes on 4 cores. Four copies of the game film a quarter each.
"""

from __future__ import annotations

import argparse
import asyncio
import gzip
import json
import math
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from client import LOOPS_PER_SECOND  # noqa: E402  (also sets SC2PATH)
from ladder_status import SITE, Arena, global_id  # noqa: E402

BOT = 1591
SKIPPING = 110  # game steps a second when only stepping through, with 4 copies at once
FILMING = (3.1, 1.8, 18000)  # pictures a second at the start, and from that step on, when armies are large
MATCH = """{node(id:"%s"){... on MatchType{databaseId started map{name downloadLink}
  result{type gameSteps replayFile}
  participant1{databaseId name playsRace{name}} participant2{databaseId name playsRace{name}}}}}"""


def fetch(match: int, work: Path) -> dict:
    """Names, races, replay and map of a match, from AI Arena's public data."""
    arena = Arena()
    node = arena.query(MATCH % global_id("MatchType", match))
    replay = work / f"{match}.SC2Replay"
    if not replay.exists():
        url = node["result"]["replayFile"]
        replay.write_bytes(arena.http.get(url if url.startswith("http") else SITE.rstrip("/") + url, timeout=120).content)
    maps = Path(os.environ["SC2PATH"]) / "Maps"
    game_map = maps / f"{node['map']['name']}.SC2Map"
    if not game_map.exists():
        maps.mkdir(exist_ok=True)
        urllib.request.urlretrieve(node["map"]["downloadLink"], game_map)
    if not (maps.parent / "maps").exists():  # replays ask for the folder in lower case
        (maps.parent / "maps").symlink_to("Maps")
    sides = {1: node["participant1"], 2: node["participant2"]}
    us = 1 if sides[1]["databaseId"] == BOT else 2
    return {
        "match": match, "started": node["started"], "map": node["map"]["name"], "us": us, "replay": str(replay),
        "names": {p: s["name"] for p, s in sides.items()},
        "races": {p: {"P": "Protoss", "T": "Terran", "Z": "Zerg", "R": "Random"}.get(
            s["playsRace"]["name"][0].upper(), s["playsRace"]["name"]) for p, s in sides.items()},
        "opponent_id": sides[3 - us]["databaseId"],
    }


def split(loops: int, copies: int) -> list[tuple[int, int]]:
    """Parts that take equally long. Later ones are shorter: the game first has to play up to them, and draws slower."""
    early, late, full = FILMING
    steps = np.arange(loops)
    cost = np.concatenate([[0], np.cumsum(1 / (early + (late - early) * np.minimum(1, steps / full)))])
    low, high = 0.0, cost[-1] + loops / SKIPPING
    for _ in range(40):
        budget, at, ends = (low + high) / 2, 0, []
        for _ in range(copies):
            at = int(np.searchsorted(cost, cost[at] + max(0.0, budget - at / SKIPPING), "right")) - 1
            ends.append(at)
        low, high = (budget, high) if at < loops else (low, budget)
    ends[-1] = loops
    return [(a, min(b, loops)) for a, b in zip([0, *ends], ends)]


def heat(scan: dict, seconds: int) -> np.ndarray:
    """How much is dying, second by second, between 0 and 1, smoothed."""
    value = np.zeros(seconds + 1)
    for loop, _, kind, _, _ in scan["deaths"]:
        value[min(seconds, int(loop / LOOPS_PER_SECOND))] += scan["kinds"][str(kind)]["cost"]
    bell = np.exp(-0.5 * (np.arange(-8, 9) / 3.5) ** 2)
    return np.minimum(1, np.convolve(value, bell, "same") / 500)


def closeup(scan: dict, us: int) -> list[float]:
    """[game step, x, y] of the thick of the biggest fight, for the thumbnail."""
    kinds, best = scan["kinds"], (0.0, scan["loops"] // 2, *(v / 2 for v in scan["size"]))
    fight = heat(scan, int(scan["loops"] / LOOPS_PER_SECOND) + 1)
    for loop, units in scan["looks"][:-3]:
        army = [[(u[3], u[4], kinds[str(u[2])]["cost"]) for u in units if (u[1] == us) == ours and u[6] >= 1
                 and not kinds[str(u[2])]["building"] and not kinds[str(u[2])]["worker"]] for ours in (True, False)]
        for x, y, _ in army[0]:
            near = [sum(c for a, b, c in side if math.hypot(a - x, b - y) < 5) for side in army]
            value = min(near) * (0.3 + fight[int(loop / LOOPS_PER_SECOND)])
            best = max(best, (value, loop, x, y))
    return list(best[1:])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("match", type=int)
    ap.add_argument("out", type=Path)
    ap.add_argument("--copies", type=int, default=4, help="copies of the game at once; each takes 1 core and 3 GB")
    ap.add_argument("--plan", action="store_true")
    args = ap.parse_args()
    work = (args.out / f"work-{args.match}").resolve()
    work.mkdir(parents=True, exist_ok=True)
    job = fetch(args.match, work)

    from director import cut_list, direct
    from scan import scan as read
    job["scan"] = str(work / "scan.json.gz")
    if not Path(job["scan"]).exists():
        found = asyncio.run(read(Path(job["replay"])))
        with gzip.open(job["scan"], "wt") as f:
            json.dump(found, f)
    with gzip.open(job["scan"], "rt") as f:
        scan = json.load(f)
    shots = direct(scan, job["us"])
    job["shots"] = str(work / "shots.npy")
    np.save(job["shots"], shots)
    loops = scan["loops"]
    cuts = cut_list(shots)
    print(f"{loops} pictures, {len(cuts)} shots, {loops / LOOPS_PER_SECOND / len(cuts):.0f} s each", flush=True)
    job["parts"] = split(loops, args.copies)
    job["out"] = str(work / "part%d.mp4")
    job["closeup"], job["still"] = closeup(scan, job["us"]), str(work / "closeup.png")
    (work / "job.json").write_text(json.dumps(job))
    if args.plan:
        return

    env = {**os.environ, "LP_NUM_THREADS": "1"}  # one core for each copy's drawing
    running = [subprocess.Popen([sys.executable, str(HERE / "render.py"), str(work / "job.json"), str(n)], env=env)
               for n in range(args.copies)]
    if any([p.wait() for p in running]):
        raise SystemExit("filming failed")

    from music import write
    from render import ENDING
    seconds = (loops + ENDING) / LOOPS_PER_SECOND
    write(work / "music.wav", seconds, heat(scan, math.ceil(seconds)))
    (work / "parts.txt").write_text("".join(f"file 'part{n}.mp4'\n" for n in range(args.copies)))
    video = args.out / f"{args.match}.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-i", str(work / "parts.txt"), "-i", str(work / "music.wav"),
                    "-c:v", "copy", "-af", "loudnorm=I=-20:TP=-2", "-ar", "48000", "-c:a", "aac", "-b:a", "160k", "-shortest",
                    "-movflags", "+faststart", str(video)], check=True)
    from thumb import versus_name
    versus_name(job["still"], job["names"][job["us"]], job["names"][3 - job["us"]], args.out / f"{args.match}.jpg")
    facts = {k: job[k] for k in ("match", "started", "map", "us", "names", "races", "opponent_id")}
    facts |= {"seconds": round(loops / LOOPS_PER_SECOND), "result": scan["result"][str(job["us"])]}
    (args.out / f"{args.match}.json").write_text(json.dumps(facts, indent=1))
    print(f"{video}: {video.stat().st_size / 1e6:.0f} MB", flush=True)


if __name__ == "__main__":
    main()
