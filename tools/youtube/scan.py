"""Reads a replay without drawing it: where every unit is, what gets hurt, what dies, and what the map looks like.

    python tools/youtube/scan.py match.SC2Replay scan.json.gz

The camera (director.py) and the numbers on the screen (hud.py) both work from this file.
"""

from __future__ import annotations

import asyncio
import gzip
import json
import sys
from pathlib import Path

from client import open_replay, sc

STEP = 16  # game steps between two looks: 0.7 s
WORKERS = {"Probe", "Drone", "SCV", "MULE"}


async def scan(replay: Path) -> dict:
    options = sc.InterfaceOptions(raw=True, show_cloaked=True)
    async with open_replay(replay, options) as call:
        info = (await call(game_info=sc.RequestGameInfo())).game_info
        data = (await call(data=sc.RequestData(unit_type_id=True))).data
        kinds = {u.unit_id: u for u in data.units}
        looks, deaths, last = [], [], {}
        while True:
            reply = (await call(observation=sc.RequestObservation())).observation
            obs = reply.observation
            for tag in obs.raw_data.event.dead_units:
                if tag in last:
                    owner, kind, x, y = last.pop(tag)
                    deaths.append([obs.game_loop, owner, kind, x, y])
            units = []
            for u in obs.raw_data.units:
                if u.owner not in (1, 2) or u.is_hallucination:
                    continue
                x, y = round(u.pos.x, 1), round(u.pos.y, 1)
                last[u.tag] = (u.owner, u.unit_type, x, y)
                units.append([u.tag, u.owner, u.unit_type, x, y, round(u.health + u.shield),
                              round(u.build_progress, 2)])
            looks.append([obs.game_loop, units])
            if reply.player_result:
                result = {p.player_id: sc.Result.Name(p.result) for p in reply.player_result}
                break
            await call(step=sc.RequestStep(count=STEP))
    raw = info.start_raw
    used = {k for _, units in looks for k in {u[2] for u in units}} | {d[2] for d in deaths}
    grid = raw.terrain_height
    area = raw.playable_area
    return {
        "loops": looks[-1][0], "result": result, "map": info.map_name,
        "size": [raw.map_size.x, raw.map_size.y],
        "area": [area.p0.x, area.p0.y, area.p1.x, area.p1.y],
        "height": list(grid.data), "paths": [raw.pathing_grid.bits_per_pixel, list(raw.pathing_grid.data)],
        "kinds": {k: {"name": kinds[k].name, "cost": kinds[k].mineral_cost + kinds[k].vespene_cost,
                      "food": kinds[k].food_required, "building": 8 in kinds[k].attributes,
                      "worker": kinds[k].name in WORKERS} for k in used},
        "looks": looks, "deaths": deaths,
    }


if __name__ == "__main__":
    found = asyncio.run(scan(Path(sys.argv[1])))
    with gzip.open(sys.argv[2], "wt") as f:
        json.dump(found, f)
    print(f"{sys.argv[1]}: {found['loops']} steps, {len(found['deaths'])} deaths, {found['result']}")
