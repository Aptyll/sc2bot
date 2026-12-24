"""Stand-ins that several test files need."""

from types import SimpleNamespace

# bot/drops.py in a game without transports.
NO_DROPS = SimpleNamespace(coming=lambda: [], landings=lambda: [], inside=lambda units: 0.0, menace=lambda e: 0.0,
                           is_drop=lambda group: False, brings=lambda e: False, goal=lambda group: None, on_unit_destroyed=lambda tag: None)

# bot/shipwatch.py in a game without Battlecruisers.
NO_SHIPS = SimpleNamespace(known=lambda: 0, wanted=lambda: 0, short=lambda: 0, void_rays=lambda: 0, meeting=lambda: None,
                           ships=lambda enemies: set(), prey=frozenset(), fights=0)
