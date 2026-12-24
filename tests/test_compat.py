import math
from types import SimpleNamespace

import pytest
from s2clientprotocol import common_pb2, raw_pb2, sc2api_pb2
from sc2.bot_ai import BotAI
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


def test_distance_to_a_unit_we_only_remember():
    bot = BotAI()
    bot._distances_override_functions(bot.distance_calculation_method)

    def look(frame: int, *places: tuple[float, float]) -> list[Unit]:
        bot.state = SimpleNamespace(game_loop=frame)
        units = [Unit(raw_pb2.Unit(unit_type=UnitTypeId.STALKER.value, tag=i + 1, pos=common_pb2.Point(x=x, y=y)), bot,
                      distance_calculation_index=i) for i, (x, y) in enumerate(places)]
        bot.all_units = units
        return units

    remembered = look(1, (0, 0), (10, 0), (50, 0))[2]
    ours, other = look(3, (47, 4), (0, 0))
    assert ours.distance_to(remembered) == remembered.distance_to(ours) == 5      # there are only two units in this list now
    assert ours.distance_to(other) == pytest.approx(math.hypot(47, 4))


def _army(*kinds):
    from types import SimpleNamespace

    from sc2.units import Units

    return Units([SimpleNamespace(type_id=k, tag=i) for i, k in enumerate(kinds)], None)


def test_units_by_type_are_the_same_as_before():
    from sc2.ids.unit_typeid import UnitTypeId as U

    army = _army(U.ZEALOT, U.STALKER, U.SENTRY, U.STALKER, U.ZEALOT, U.PROBE)
    for asked in (U.STALKER, {U.STALKER}, [U.ZEALOT, U.STALKER], {U.PROBE, U.SENTRY, U.ZEALOT}, frozenset({U.COLOSSUS}), U.COLOSSUS, set()):
        kinds = {asked} if isinstance(asked, U) else set(asked)
        for _ in range(3):      # the second time from the kept list, in the same order
            assert [u.tag for u in army.of_type(asked)] == [u.tag for u in list(army) if u.type_id in kinds]
    assert not _army()(U.STALKER)


def test_units_by_type_after_a_change():
    from sc2.ids.unit_typeid import UnitTypeId as U

    army = _army(U.ZEALOT, U.STALKER, U.SENTRY)
    assert len(army(U.STALKER)) == len(army(U.STALKER)) == 1
    army(U.STALKER).clear()                                     # what we got is ours
    assert len(army(U.STALKER)) == 1
    army.append(_army(U.STALKER)[0])
    assert len(army(U.STALKER)) == len(army(U.STALKER)) == 2
    army.pop()
    army.append(_army(U.COLOSSUS)[0])                           # as many as before
    assert len(army(U.STALKER)) == 1 and len(army(U.COLOSSUS)) == 1


def test_two_lists_of_units_together():
    from sc2.ids.unit_typeid import UnitTypeId as U

    army = _army(U.ZEALOT, U.STALKER, U.SENTRY, U.STALKER)
    assert [u.tag for u in army.of_type({U.SENTRY, U.STALKER}) + army.of_type({U.ZEALOT, U.STALKER})] == [1, 2, 3, 0]
    assert [u.tag for u in army + _army()] == [u.tag for u in _army() + army] == [0, 1, 2, 3]
