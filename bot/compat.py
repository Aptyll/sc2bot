"""Keep python-sc2 working on game clients newer than its ID tables.

python-sc2 only keeps abilities whose IDs it knows (sc2/ids/ability_id.py). The live Windows client
has newer ones (4115 and up, seen on Base98745), and reading a unit's orders then raised
KeyError in already_pending(), taking out army, macro and production every step. Unknown
abilities now resolve to a placeholder whose id is NULL_NULL, which matches nothing the bot looks for. Unit types, upgrades
and effects without a name get one that means nothing as well. For units and upgrades python-sc2 reads them before our own
step starts, where one error ends the game.

And keep it fast: a unit looks its type up only once (it did so every time it was asked, a quarter of our computing time).

In a game against a human python-sc2 asks the human's client for everything it sees, again and again without a pause, in the
same program as the bot. Twice a second is enough to notice the end of the game.
"""

from __future__ import annotations

import asyncio
import logging
from functools import cached_property

import sc2.main
from s2clientprotocol import data_pb2
from sc2.data import Result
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


HUMAN_LOOK_SECONDS = 0.5


async def _play_game_human(client, player_id: int, realtime: bool, game_time_limit: int | None) -> Result:
    while True:
        state = await client.observation()
        if client._game_result:
            return client._game_result[player_id]
        if game_time_limit and state.observation.observation.game_loop / 22.4 > game_time_limit:
            return Result.Tie
        await (asyncio.sleep(HUMAN_LOOK_SECONDS) if realtime else client.step())


sc2.main._play_game_human = _play_game_human
tolerate_unknown_ids()
remember_unit_types()
