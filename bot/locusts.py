"""Locusts: a Swarm Host sends two of them every 43 seconds, and after 18 seconds they are gone.

They cost nothing, so whatever counts in resources here took them for nothing: one single Stalker went to help a base with 24
locusts in it while 29 units stood elsewhere. So

- for the defence of our bases one counts LOCUST_WORTH (bot/answer.py, bot/rush.py), and nobody runs after the last FEW;
- nobody comes home from an attack for them: they are gone before he is there (Answer.total);
- probes leave earlier than for others (bot/probe_safety.py): so many come at once, and they are slow.

In fights away from our bases they stay worth nothing: killing one gains nothing, and stepping back is enough.

Measured with a salvo of 8 to 16 Swarm Hosts every 43 seconds, whatever we do (tools/zerg_lab.py, style salvos): a salvo costs us
a little less, and the first four of a game about a third less. A nexus with 24 of them in front of it still falls within seconds,
and sooner once its probes have left. What beats Swarm Hosts is our attack (style hosts).
"""

from __future__ import annotations

from collections.abc import Iterable

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.unit import Unit

from bot import config

LOCUSTS = {U.LOCUSTMP, U.LOCUSTMPFLYING}     # the second one is in the air for its leap of 6 cells
LIVE = 19.5                                  # seconds, with those in which they come out (measured)
FEW = 4


def worth(units: Iterable[Unit]) -> float:
    """What the locusts among these count for the defence, on top of what the units cost."""
    return config.LOCUST_WORTH * sum(u.type_id in LOCUSTS for u in units)


def only_locusts(units: Iterable[Unit]) -> bool:
    return all(u.type_id in LOCUSTS for u in units)


def last_few(units: list[Unit]) -> bool:
    """The rest of a salvo. Nobody goes for them: in one practice game 14 squads went for one to three locusts, 11 of them out
    of a big fight, and 13 turned round at once."""
    return bool(config.LOCUST_WORTH) and len(units) < FEW and only_locusts(units)
