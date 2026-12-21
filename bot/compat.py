"""Keep python-sc2 working on game clients newer than its ID tables.

python-sc2 only keeps abilities whose IDs it knows (sc2/ids/ability_id.py). The live Windows client
has newer ones (4115 and up, seen on Base98745), and reading a unit's orders then raised
KeyError in already_pending(), taking out army, macro and production every step. Unknown
abilities now resolve to a placeholder whose id is NULL_NULL, which matches nothing the bot looks for.
"""

from __future__ import annotations

import logging

from s2clientprotocol import data_pb2
from sc2.game_data import AbilityData, GameData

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
