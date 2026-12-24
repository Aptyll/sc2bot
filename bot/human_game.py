"""A game between a human and the bot: two StarCraft II clients, run by this one program (play.py, run.py --human).

python-sc2 can do that, but three things go wrong there:
- It asks the human's client for everything it sees, again and again without a pause, which takes time from our bot.
- The side that is done first closes both windows. The slower one then lost its result and the program ended with an error.
- A human who leaves the game or closes the window ended the program with an error too, and closing it left no replay.
Here each side closes its own window, and our bot's result and replay count when the human is gone.
"""

from __future__ import annotations

import asyncio
import logging
import signal
from contextlib import suppress

import sc2.main
from sc2.data import Result
from sc2.maps import Map
from sc2.player import Bot, Human
from sc2.portconfig import Portconfig
from sc2.sc2process import SC2Process

log = logging.getLogger(__name__)

LOOK_SECONDS = 0.5               # how often we ask the human's client whether the game is over
SCORE_SCREEN_SECONDS = 10.0      # the human's window stays open this long after the game
OTHER_SIDE_SECONDS = 90.0        # one side is done: the other hears of it at once, or when the game stops waiting for it


def play(game_map: Map, human: Human, bot: Bot, replay: str) -> Result | None:
    """One game at normal speed. Returns the bot's result, or None when neither side got to know it."""
    sc2.main._play_game_human = _watch
    SC2Process.__aexit__ = _close_own_window
    ports, players = Portconfig(), [human, bot]
    try:
        theirs, ours = asyncio.run(both_sides(
            sc2.main._host_game(game_map, players, realtime=True, portconfig=ports, save_replay_as=replay),
            sc2.main._join_game(players, realtime=True, portconfig=ports, save_replay_as=replay)))
    finally:
        signal.signal(signal.SIGINT, signal.default_int_handler)
    if isinstance(ours, Result):
        return ours
    if isinstance(theirs, Result):
        return {Result.Victory: Result.Defeat, Result.Defeat: Result.Victory}.get(theirs, theirs)
    return None


async def both_sides(theirs, ours) -> list[Result | BaseException]:
    """Runs the human's side and the bot's side until both are done. An error before the game began is raised."""
    _Game.began = False
    sides = [asyncio.create_task(theirs), asyncio.create_task(ours)]
    done, late = await asyncio.wait(sides, return_when=asyncio.FIRST_COMPLETED)
    if late and _Game.began:
        _, late = await asyncio.wait(late, timeout=OTHER_SIDE_SECONDS)
    for side in late:
        side.cancel()
    ends = await asyncio.gather(*sides, return_exceptions=True)
    if not _Game.began:
        raise next(side.exception() or RuntimeError("the game did not start") for side in done)
    for name, end in zip(("human", "bot"), ends):
        if not isinstance(end, Result):
            log.info("the %s's side ended without a result: %r", name, end)
    return ends


class _Game:
    began = False


async def _watch(client, player_id: int, realtime: bool, game_time_limit: int | None) -> Result:
    """The human's side of a running game: only wait for its end."""
    _Game.began = True
    while True:
        await client.observation()
        if client._game_result:
            await asyncio.sleep(SCORE_SCREEN_SECONDS)
            return client._game_result[player_id]
        await asyncio.sleep(LOOK_SECONDS)


async def _close_own_window(process: SC2Process, *_args) -> None:
    with suppress(asyncio.TimeoutError):     # a client that never started a game doesn't answer, for two minutes
        await asyncio.wait_for(process._close_connection(), timeout=2.0)
    process._clean(verbose=False)
