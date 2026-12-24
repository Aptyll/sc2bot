"""Several orders for one unit in the same look (no game needed)."""

import asyncio
from types import SimpleNamespace as NS

from sc2.bot_ai import BotAI
from sc2.ids.ability_id import AbilityId as A
from sc2.position import Point2
from sc2.unit_command import UnitCommand

from bot import config
from bot.main import BulwarkBot
from bot.orders import settle

OUT, FOE = Point2((10.0, 20.0)), NS(tag=77)


def unit(tag, doing=None, target=None):
    order = NS(ability=NS(id=doing, exact_id=doing), target=target.tag if hasattr(target, "tag") else target)
    return NS(tag=tag, orders=[order] if doing else [])


def order(who, ability, target=None, queue=False):
    c = UnitCommand.__new__(UnitCommand)
    c.unit, c.ability, c.target, c.queue = who, ability, target, queue
    return c


def test_a_unit_on_its_way_out_of_a_storm_does_not_turn_round():
    leaving, fighting = unit(1, A.MOVE_MOVE, OUT), unit(2, A.ATTACK, FOE)
    attack, leave = order(leaving, A.ATTACK, FOE), order(leaving, A.MOVE_MOVE, OUT)
    assert settle([attack, leave]) == []
    assert settle([leave, attack]) == [attack]                         # told to go back in: it does
    other = order(fighting, A.MOVE_MOVE, OUT)
    assert settle([attack, order(fighting, A.ATTACK, FOE), leave, other]) == [other]


def test_without_this_python_sc2_sends_the_attack():
    leaving = unit(1, A.MOVE_MOVE, OUT)
    attack, leave = order(leaving, A.ATTACK, FOE), order(leaving, A.MOVE_MOVE, OUT)
    assert list(filter(BotAI.prevent_double_actions, [attack, leave])) == [attack]


def test_spells_and_orders_for_later_stay():
    sentry, probe = unit(1, A.MOVE_MOVE, OUT), unit(2, A.MOVE_MOVE, OUT)
    shield = order(sentry, A.GUARDIANSHIELD_GUARDIANSHIELD)
    assert settle([order(sentry, A.ATTACK, FOE), shield, order(sentry, A.MOVE_MOVE, OUT)]) == [shield]
    mine = order(probe, A.HARVEST_GATHER, FOE, queue=True)
    before = order(probe, A.HARVEST_RETURN, queue=True)
    assert settle([before, order(probe, A.MOVE_MOVE, OUT), mine]) == [mine]


def test_the_bot_sends_what_is_left(monkeypatch):
    sent = []
    bot = BulwarkBot()

    async def actions(commands):
        sent.append(list(commands))

    bot.client = NS(actions=actions)
    leaving = unit(1, A.MOVE_MOVE, OUT)
    commands = [order(leaving, A.ATTACK, FOE), order(leaving, A.MOVE_MOVE, OUT)]
    asyncio.run(bot._do_actions(commands))
    assert not sent
    monkeypatch.setattr(config, "LAST_ORDER_COUNTS", False)
    asyncio.run(bot._do_actions(commands))
    assert sent == [commands[:1]]
