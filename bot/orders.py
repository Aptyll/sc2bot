"""One unit, several orders in the same look at the game: the last one counts.

The army says "attack", then bot/dodge.py says "out of the storm". Sent in this order the game does what we want. But
python-sc2 leaves out every order that a unit already has. So a unit that was on its way out only got the "attack", turned
round, got "out of the storm" at the next look, and so on: it stood in the storm, or in the reach of lurkers, until it died.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

from sc2.bot_ai_internal import BotAIInternal
from sc2.ids.ability_id import AbilityId as A

if TYPE_CHECKING:
    from sc2.unit_command import UnitCommand

# Orders that end when the next one comes. Spells stay: most of them are done at once and stop nobody.
ENDED_BY_THE_NEXT = {A.MOVE, A.MOVE_MOVE, A.ATTACK, A.ATTACK_ATTACK, A.SCAN_MOVE, A.PATROL, A.HOLDPOSITION, A.STOP, A.SMART,
                     A.HARVEST_GATHER, A.HARVEST_RETURN}


def settle(commands: Iterable[UnitCommand]) -> list[UnitCommand]:
    """What to send: without orders that a unit already has, and then also without what it was told before that."""
    out, goes_on = [], set()
    for c in reversed(list(commands)):
        if c.unit.tag in goes_on and (c.queue or c.ability in ENDED_BY_THE_NEXT):
            continue
        if BotAIInternal.prevent_double_actions(c):
            out.append(c)
        else:
            goes_on.add(c.unit.tag)
    return out[::-1]
