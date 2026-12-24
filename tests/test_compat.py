from types import SimpleNamespace

from s2clientprotocol import raw_pb2, sc2api_pb2
from sc2.game_data import GameData
from sc2.game_state import EffectData
from sc2.ids.ability_id import AbilityId
from sc2.ids.effect_id import EffectId
from sc2.ids.unit_typeid import UnitTypeId
from sc2.ids.upgrade_id import UpgradeId
from sc2.unit import Unit, UnitOrder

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


def test_a_unit_an_upgrade_or_an_effect_without_a_name_does_not_raise():
    """The live game client may be newer than python-sc2's tables."""
    unknown = 99999
    unit = Unit(raw_pb2.Unit(unit_type=unknown, tag=1), SimpleNamespace(state=SimpleNamespace(game_loop=1)))
    assert unit.type_id == UnitTypeId.NOTAUNIT
    assert UpgradeId(unknown) == UpgradeId.NULL
    assert EffectData(raw_pb2.Effect(effect_id=unknown)).id == EffectId.NULL
    assert UnitTypeId(UnitTypeId.STALKER.value) == UnitTypeId.STALKER       # the known ones stay


def test_a_unit_looks_its_type_up_once():
    unit = Unit(raw_pb2.Unit(unit_type=UnitTypeId.STALKER.value, tag=1), SimpleNamespace(state=SimpleNamespace(game_loop=1)))
    assert unit.type_id is UnitTypeId.STALKER
    assert unit.__dict__["type_id"] is UnitTypeId.STALKER
