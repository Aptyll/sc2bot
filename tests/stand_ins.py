"""Stand-ins that several test files need."""

from types import SimpleNamespace

# bot/drops.py in a game without transports.
NO_DROPS = SimpleNamespace(coming=lambda: [], landings=lambda: [], inside=lambda units: 0.0, menace=lambda e: 0.0,
                           is_drop=lambda group: False, brings=lambda e: False, goal=lambda group: None, on_unit_destroyed=lambda tag: None)

# bot/cannon_nest.py in a game without cannons beside us.
NO_NEST = SimpleNamespace(covers=lambda spot: False, sheltered=lambda enemy: False, storming=False, place=lambda: None)

# bot/shipwatch.py in a game without Battlecruisers.
NO_SHIPS = SimpleNamespace(known=lambda: 0, wanted=lambda: 0, short=lambda: 0, void_rays=lambda: 0, meeting=lambda: None,
                           ships=lambda enemies: set(), prey=frozenset(), fights=0, tempests=lambda: 0, next_building=lambda *have: None)

# bot/linewatch.py in a game without Banshees.
NO_LINES = SimpleNamespace(prey=frozenset(), formed=0, known=lambda: 0, at=lambda hall: 0, eyes_wanted=lambda: 0, eyes=lambda observers: observers)

# bot/tempests.py while no Tempests keep their distance from us.
NO_TEMPESTS = SimpleNamespace(prey=frozenset(), hunts=0)

# bot/two_gates.py in a game against somebody who doesn't start two gateways early.
NO_TWO_GATES = SimpleNamespace(on=False, above=False, waited=False, over=lambda: False, most_probes=lambda: 99, sentry_due=lambda: False)

# bot/gate.py while our natural is open.
OPEN_GATE = SimpleNamespace(cut_off=lambda: set(), shut=False)

# bot/four_gate.py in a normal game.
NO_FOUR_GATE = SimpleNamespace(on=False, opening=False, attacking=False, chooses=False)
