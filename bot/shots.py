"""When to give a unit its next target.

An order takes time to arrive: it shows two frames later between two bots, as on the ladder, and two to four frames later
with a human in the game (alone against the computer: one frame). Then the unit still has to turn around if it was
stepping back.
"""

from __future__ import annotations

from sc2.unit import Unit

from bot import config


def loaded(u: Unit) -> bool:
    """Its weapon is ready, or will be by the time the order to shoot arrives."""
    return u.weapon_cooldown <= config.SHOT_LEAD
