"""Stand-ins that several test files need."""

from types import SimpleNamespace

# bot/drops.py in a game without transports.
NO_DROPS = SimpleNamespace(coming=lambda: [], landings=lambda: [], inside=lambda units: 0.0, menace=lambda e: 0.0,
                           is_drop=lambda group: False, brings=lambda e: False, goal=lambda group: None, on_unit_destroyed=lambda tag: None)

# bot/gate.py while our natural is open.
OPEN_GATE = SimpleNamespace(cut_off=lambda: set(), shut=False)
