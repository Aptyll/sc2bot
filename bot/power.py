"""Buildings without a pylon."""

from __future__ import annotations

from sc2.unit import Unit
from sc2.units import Units


def can_start(buildings: Units) -> list[Unit]:
    """The finished ones that have nothing to do and would take an order now.

    Without power a building refuses every order. python-sc2 takes the price off this step's money all the same, so one
    dark gateway cost the others a stalker, step after step (144 times in one game). And a dark stargate, bay or robotics
    facility counted as waiting for its next unit: the money was kept for something that could not start.
    """
    return [b for b in buildings.ready.idle if b.is_powered]
