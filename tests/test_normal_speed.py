"""Games at normal speed, the way a human plays against us (no game needed)."""

import asyncio
from types import SimpleNamespace

import sc2.main
from sc2.data import Result

from bot import compat, config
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

    monkeypatch.setattr(compat.asyncio, "sleep", sleep)
    assert sc2.main._play_game_human is compat._play_game_human
    assert asyncio.run(sc2.main._play_game_human(Client(), 1, True, None)) == Result.Defeat
    assert len(looks) == 3 and waits == [compat.HUMAN_LOOK_SECONDS] * 2
