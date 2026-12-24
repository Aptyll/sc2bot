"""Keep python-sc2 working on game clients newer than its ID tables.

python-sc2 only keeps abilities whose IDs it knows (sc2/ids/ability_id.py). The live Windows client
has newer ones (4115 and up, seen on Base98745), and reading a unit's orders then raised
KeyError in already_pending(), taking out army, macro and production every step. Unknown
abilities now resolve to a placeholder whose id is NULL_NULL, which matches nothing the bot looks for. Unit types, upgrades
and effects without a name get one that means nothing as well. For units and upgrades python-sc2 reads them before our own
step starts, where one error ends the game.

And keep it fast: a unit looks its type up only once (it did so every time it was asked, a quarter of our computing time).

And right: the distance between two units also when one of them is an enemy we only remember.
"""

from __future__ import annotations

import logging
from functools import cached_property

from s2clientprotocol import data_pb2
from sc2.bot_ai_internal import BotAIInternal
from sc2.game_data import AbilityData, GameData
from sc2.ids.effect_id import EffectId
from sc2.ids.unit_typeid import UnitTypeId
from sc2.ids.upgrade_id import UpgradeId
from sc2.unit import Unit

log = logging.getLogger(__name__)


class _TolerantAbilities(dict):
    def __init__(self, game_data: GameData, known: dict) -> None:
        super().__init__(known)
        self._game_data = game_data

    def __missing__(self, ability_id: int) -> AbilityData:
        placeholder = AbilityData.__new__(AbilityData)
        placeholder._game_data = self._game_data
        placeholder._proto = data_pb2.AbilityData(ability_id=ability_id)
        self[ability_id] = placeholder
        log.info("unknown ability id %d from the game client (newer than python-sc2): ignored", ability_id)
        return placeholder


def harden_game_data(game_data: GameData) -> None:
    if not isinstance(game_data.abilities, _TolerantAbilities):
        game_data.abilities = _TolerantAbilities(game_data, game_data.abilities)


def tolerate_unknown_ids() -> None:
    for ids, nothing in ((UnitTypeId, UnitTypeId.NOTAUNIT), (UpgradeId, UpgradeId.NULL), (EffectId, EffectId.NULL)):
        ids._missing_ = classmethod(lambda cls, value, nothing=nothing: nothing)


def _type_id(self: Unit) -> UnitTypeId:
    """UnitTypeId found in sc2/ids/unit_typeid."""
    unit_type = self._proto.unit_type
    return self.class_cache.retrieve_and_set(unit_type, lambda: UnitTypeId(unit_type))


def remember_unit_types() -> None:
    """Units are made anew every step, so an answer kept in the unit is never out of date."""
    kept = cached_property(_type_id)
    kept.__set_name__(Unit, "type_id")
    Unit.type_id = kept


def _distance_squared(self: BotAIInternal, a: Unit, b: Unit) -> float:
    """python-sc2 looks it up by the places of both units in this step's list. A unit we remember has its place in an old list, so
    we got the distance to some other unit, or an IndexError that stopped the whole army for a step."""
    now = self.state.game_loop
    if a.game_loop == now == b.game_loop:
        return self._cdist[a.distance_calculation_index, b.distance_calculation_index]
    return self.distance_math_hypot_squared(a.position_tuple, b.position_tuple)


def measure_remembered_units() -> None:
    BotAIInternal._distance_squared_unit_to_unit_method2 = _distance_squared      # the one python-sc2 uses unless told otherwise


tolerate_unknown_ids()
remember_unit_types()
measure_remembered_units()
