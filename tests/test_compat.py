from s2clientprotocol import raw_pb2, sc2api_pb2
from sc2.game_data import GameData
from sc2.ids.ability_id import AbilityId
from sc2.unit import UnitOrder

from bot.compat import harden_game_data


class _Bot:
    def __init__(self, game_data):
        self.game_data = game_data


def test_unknown_ability_in_order_does_not_raise():
    data = sc2api_pb2.ResponseData()
    a = data.abilities.add()
    a.ability_id = AbilityId.MOVE.value
    gd = GameData(data)
    harden_game_data(gd)
    order = UnitOrder.from_proto(raw_pb2.UnitOrder(ability_id=4115), _Bot(gd))
    assert order.ability.id == AbilityId.NULL_NULL
    assert order.ability.exact_id == AbilityId.NULL_NULL
    assert 4115 in gd.abilities and AbilityId.MOVE.value in gd.abilities
