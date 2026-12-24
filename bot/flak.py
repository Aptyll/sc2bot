"""Flyers over our probes while the units that can shoot up are somewhere else.

In a ladder win (Reynard, 2026-12-24) two Banshees, not even cloaked, killed 67 probes between 7:30 and 11:00, above 8 to 16 of our
Zealots, Colossi and Immortals. All Stalkers were at his base. The home guard counted the Zealots as enough, and the
gateways made 23 more of them and no Stalker, because the Colossi took the gas.

So whoever asks "is that enough against this raid?" has to count only units that can hit it. What is missing comes from
the gateways first, next to the base that is hit: a Stalker stands there 4 seconds after the order, one that walks back
from the enemy's base needs half a minute.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.per_step import per_step

if TYPE_CHECKING:
    from bot.army import Army

# By type: the game lists no weapon for Void Rays, Carriers and Battlecruisers, and a Liberator has to land its sights first.
RAIDERS = {U.BANSHEE, U.LIBERATOR, U.LIBERATORAG, U.BATTLECRUISER, U.MUTALISK, U.BROODLORD, U.ORACLE, U.VOIDRAY, U.TEMPEST,
           U.CARRIER}
SHOOTERS = {U.STALKER, U.SENTRY, U.ARCHON, U.PHOENIX, U.VOIDRAY, U.TEMPEST, U.CARRIER}
STALKER_VALUE = 175.0


class Flak:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self._since = self._last = -99.0      # flyers hit our bases without a longer break since then, and until then
        self._worst = 0.0                     # value of the biggest such raid so far

    @per_step
    def raiders(self) -> list[Unit]:
        """Flyers at our bases that hurt probes and buildings, and loaded transports."""
        if not config.FLAK:
            return []
        raid = [e for e in self.army.threats() if e.type_id in RAIDERS] + (self.army.drops.coming() if self.army.answer.on else [])
        now = self.bot.time
        if raid:
            if now - self._last > config.FLAK_BREAK:
                self._since = now
            self._last, self._worst = now, max(self._worst, self._worth(raid))
        return raid

    def _worth(self, raid: list[Unit]) -> float:
        return self.army.value(raid) + self.army.drops.inside(raid)

    @per_step
    def _missing(self) -> float:
        raid = self.raiders()
        if not raid:
            return 0.0
        army = self.army
        there = [u for u in army.units() if u.type_id in SHOOTERS and u.is_ready
                 and (army.detached.get(u.tag) in ("homeguard", "airwatch", "shipwatch") or min(u.distance_to(e) for e in raid) < config.FLAK_NEAR)]
        return config.GUARD_RATIO * self._worth(raid) - army.value(there)

    def short(self) -> float:
        """What is missing against them, in resources of units that can shoot up. 0 or less: enough are there or on their way."""
        missing = self._missing()
        return missing - STALKER_VALUE * self.army.pending(U.STALKER) if missing > 0 else missing

    def wanted(self) -> bool:
        """Should the gateways make Stalkers now, whatever the plan says?"""
        return self.short() > 0

    def spot(self) -> Point2 | None:
        """Where they are needed most: at the flyer with the fewest of our units that can shoot it."""
        if not self.wanted():
            return None
        shooters = [u for u in self.army.units() if u.type_id in SHOOTERS]
        return min(self.raiders(), key=lambda e: self.army.value([u for u in shooters if u.distance_to(e) < 10])).position

    def call(self) -> float:
        """What units that are away have to bring back. The gateways get a moment to do it alone."""
        raid = self.raiders()
        return self.short() if raid and self.bot.time - self._since >= config.FLAK_WAIT else 0.0

    def keep(self, home: Units, most: int) -> set[int]:
        """Who of `home` stays when an attack leaves and `most` units stay anyway: some that can shoot up, if we know of
        flyers or they were here before. It used to be Zealots and Immortals, because attacks take the Stalkers first."""
        if not config.FLAK or most <= 0:
            return set()
        known = sum(s.value for s in self.bot.scouting.army_book.values() if s.type_id in RAIDERS)
        need = config.GUARD_RATIO * max(known, self._worst)
        kept: set[int] = set()
        bases = self.bot.townhalls
        for u in sorted(home.of_type({U.STALKER, U.ARCHON}),
                        key=lambda u: bases.closest_distance_to(u) if bases else 0.0)[:most]:
            if need <= 0:
                break
            kept.add(u.tag)
            need -= self.army.value([u])
        return kept
