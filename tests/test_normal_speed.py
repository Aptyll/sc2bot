"""Games at normal speed, the way a human plays against us (no game needed)."""

import asyncio
from types import SimpleNamespace

import pytest
import sc2.main
from sc2.data import Result
from sc2.sc2process import SC2Process

from bot import config, human_game
from bot.main import BulwarkBot


def spender(late):
    """A bot that orders something every time it gets to spend money."""
    bot = BulwarkBot()
    bot.orders_late, spent = late, []
    bot.macro.step = lambda: (spent.append(bot.state.game_loop), bot.actions.append("order"))
    bot.defense.step = bot.army.produce = lambda: None

    def look(loop):
        bot.state = SimpleNamespace(game_loop=loop)
        bot.actions.clear()
        asyncio.run(bot._spend())
    return bot, spent, look


def test_nothing_is_ordered_twice_before_the_first_order_shows():
    bot, spent, look = spender(late=True)
    for loop in range(100, 120, 2):
        look(loop)
    assert spent == list(range(100, 120, config.ORDERS_SHOW_AFTER))


def test_step_by_step_every_look_may_order():
    bot, spent, look = spender(late=False)
    for loop in range(100, 120, 2):
        look(loop)
    assert len(spent) == 10


def test_a_look_without_an_order_needs_no_waiting():
    bot, spent, look = spender(late=True)
    bot.macro.step = lambda: spent.append(bot.state.game_loop)
    for loop in range(100, 110, 2):
        look(loop)
    assert len(spent) == 5


def test_the_human_is_asked_twice_a_second_until_the_game_ends(monkeypatch):
    looks, waits = [], []

    class Client:
        _game_result = None

        async def observation(self):
            looks.append(1)
            if len(looks) == 3:
                self._game_result = {1: Result.Defeat, 2: Result.Victory}

    async def sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(human_game.asyncio, "sleep", sleep)
    assert asyncio.run(human_game._watch(Client(), 1, True, None)) == Result.Defeat
    assert len(looks) == 3 and waits == [human_game.LOOK_SECONDS] * 2 + [human_game.SCORE_SCREEN_SECONDS]


NEVER = "never ends"


@pytest.fixture
def game(monkeypatch):
    """play() with made-up sides instead of two StarCraft II windows. Each side ends with a result or an error."""
    monkeypatch.setattr(sc2.main, "_play_game_human", None)
    monkeypatch.setattr(SC2Process, "__aexit__", None)
    monkeypatch.setattr(human_game, "Portconfig", lambda: None)
    monkeypatch.setattr(human_game, "OTHER_SIDE_SECONDS", 0.05)

    def play(theirs, ours, began=True):
        async def side(end):
            human_game._Game.began = began
            if end is NEVER:
                await asyncio.sleep(60)
            if isinstance(end, Exception):
                raise end
            return end

        monkeypatch.setattr(sc2.main, "_host_game", lambda *_args, **_kwargs: side(theirs))
        monkeypatch.setattr(sc2.main, "_join_game", lambda *_args, **_kwargs: side(ours))
        return human_game.play(None, None, None, "game.SC2Replay")
    return play


def test_the_result_of_a_game_against_a_human(game):
    assert game(Result.Defeat, Result.Victory) == Result.Victory
    assert game(Result.Victory, Result.Defeat) == Result.Defeat


def test_a_human_who_closes_the_window_has_lost(game):
    assert game(ConnectionResetError("closed"), Result.Victory) == Result.Victory
    assert game(NEVER, Result.Victory) == Result.Victory


def test_a_bot_that_crashed_has_lost(game):
    assert game(Result.Victory, RuntimeError("bug")) == Result.Defeat
    assert game(Result.Tie, RuntimeError("bug")) == Result.Tie
    assert game(ConnectionResetError("closed"), RuntimeError("bug")) is None


def test_a_game_that_never_began_ends_with_the_real_error_at_once(game):
    with pytest.raises(RuntimeError, match="no such map"):
        game(RuntimeError("no such map"), NEVER, began=False)
