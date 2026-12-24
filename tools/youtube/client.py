"""Starting StarCraft II (Linux 4.10, no screen) on a replay. Shared by scan.py and render.py."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

os.environ.setdefault("SC2PATH", str(Path.home() / "StarCraftII"))

import aiohttp  # noqa: E402
from loguru import logger  # noqa: E402
from s2clientprotocol import sc2api_pb2 as sc  # noqa: E402
from sc2.sc2process import SC2Process  # noqa: E402

LOOPS_PER_SECOND = 22.4  # game steps per second at "faster", the speed people play at

logger.remove()
_connect = aiohttp.ClientSession.ws_connect
# A 1080p picture is larger than the 4 MB aiohttp allows by default.
aiohttp.ClientSession.ws_connect = lambda self, url, **kw: _connect(self, url, **{**kw, "max_msg_size": 0})


@asynccontextmanager
async def open_replay(replay: Path, options: sc.InterfaceOptions, render: bool = False):
    """Yields call(**request), with the replay loaded, both players visible and no fog."""
    async with SC2Process(render=render) as controller:
        async def call(**request):
            return await controller._execute(**request)

        reply = await call(start_replay=sc.RequestStartReplay(
            replay_data=Path(replay).read_bytes(), observed_player_id=0, options=options, disable_fog=True))
        if reply.start_replay.HasField("error"):
            raise RuntimeError(f"{replay}: {reply.start_replay}")
        yield call
