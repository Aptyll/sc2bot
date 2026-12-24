"""Adepts with Resonating Glaives from two bases: an attack that leaves at 4:20, hunts drones and doesn't stop.

Why this exists (2026-12-24). Against Atlas, the best bot on the ladder, one plan of the Protoss bots worked far better than all others:
Deimos had 14 or more Adepts with Glaives at 5:30 in 16 games of October and November and won 11 of them. With 9 to 12 it won 4 of 19. People play
the same attack against a Zerg who takes three bases and makes nothing but drones and zerglings.

Why it works: an Adept with Glaives does about 20 damage a second to light units, and needs two shots for a zergling or a drone. A Stalker does 10.
In staged fights 10 Adepts beat 36 fast zerglings and 8 of them lived. Stalkers for the same money lost to that many.

What the recordings say about how to do it (research/atlas.md):
- Drones first: from 47 at 5:30 to 24 at 7:00 in the won games. Every wave of zerglings that comes to stop it dies on the way.
- Together: in the lost games the same number of Adepts walked over in groups of one to four. Here 12 leave together, and a handful that lost
  the others goes home and leaves again with the next ones.
- It never stops: new ones all the time, out of six gateways, and nothing else is bought until 6:00.

Without the Stargate and the Void Ray that Deimos builds first, the Glaives are done a minute sooner, at about 4:15, and 16 Adepts are out at 4:40.

How the group walks and fights comes from bot/four_gate.py. Here is what is bought, and whom it goes for.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sc2.ids.ability_id import AbilityId
from sc2.ids.buff_id import BuffId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId as Up
from sc2.position import Point2
from sc2.unit import Unit

from bot import config
from bot.build_read import WORKERS
from bot.four_gate import FourGate

if TYPE_CHECKING:
    from bot.main import BulwarkBot


class Glaives(FourGate):
    NAME = "glaives"

    def __init__(self, bot: BulwarkBot) -> None:
        super().__init__(bot)
        self.keep = self.keep_fast = 0.0       # they are slower than zerglings: they stand and shoot
        self.probes = config.GLAIVES_PROBES
        self.gateways = config.GLAIVES_GATEWAYS
        self.builder_at = 1e9                  # no pylon over there: at home a new unit arrives in 4 seconds instead of 11
        self._empty: dict[Point2, float] = {}  # base of theirs -> when we stood there and saw no drone any more
        self._gone: set[Point2] = set()
        self._quiet_since: float | None = None

    def on_start(self) -> None:
        super().on_start()
        self.steal.over = True

    # ---------------------------------------------------------------- buying --
    @property
    def chooses(self) -> bool:
        return self.attacking and self.opening

    async def spend(self) -> None:
        if self.bot.time < config.GLAIVES_UNTIL:
            return await super().spend()
        self._grow("it is time to grow")

    def _grow(self, why: str) -> None:
        """From the next step on the normal game: more probes, a third base, tech and our normal mix. The Adepts that we have fight on."""
        if self.opening:
            self.opening = False
            self._say("%s, no more Adepts from here on", why)

    def glaives(self) -> float:
        """0 to 1: how far their upgrade is."""
        return self.bot.already_pending_upgrade(Up.ADEPTPIERCINGATTACK)

    def next_unit(self) -> U | None:
        bot = self.bot
        if not bot.structures(U.CYBERNETICSCORE).ready:
            return None
        if not bot.macro.warpgate_done:
            if self._warpgates_in() < config.FOUR_GATE_LAST_TRAIN:
                return None
            if bot.units(U.ADEPT).amount + bot.already_pending(U.ADEPT) >= config.GLAIVES_FIRST:
                return None                    # gateways and the upgrade come before more of them
        return U.ADEPT

    def _chrono(self) -> None:
        """First probes, then the upgrade and warpgates, then the gates."""
        bot = self.bot
        nexus = next((n for n in bot.townhalls.ready if n.energy >= 50), None)
        if nexus is None:
            return
        council = bot.structures(U.TWILIGHTCOUNCIL).ready.filter(lambda c: bool(c.orders))
        core = bot.structures(U.CYBERNETICSCORE).ready.filter(lambda c: bool(c.orders))
        if bot.time < config.GLAIVES_CHRONO_PROBES:
            targets = [n for n in bot.townhalls.ready if n.orders]
        else:
            targets = list(council) + list(core)
            if bot.macro.warpgate_done:
                targets += sorted(bot.structures(U.WARPGATE).ready, key=lambda g: -bot.army._gate_ready_at.get(g.tag, 0.0))
        for t in targets:
            if not t.has_buff(BuffId.CHRONOBOOSTENERGYCOST):
                nexus(AbilityId.EFFECT_CHRONOBOOSTENERGYCOST, t)
                return

    async def _warpgates(self) -> None:
        """After the Twilight Council: both want the first gas, and the other upgrade decides when we can go."""
        if self.bot.macro.count(U.TWILIGHTCOUNCIL):
            await super()._warpgates()

    async def _buildings(self) -> bool:
        bot, macro = self.bot, self.bot.macro
        gates = macro.count(U.GATEWAY)
        up = bot.structures({U.GATEWAY, U.WARPGATE}).ready
        if self._forward_due():
            if bot.can_afford(U.PYLON):
                return self._forward_pylon()
            macro.saving_for = U.PYLON
            return False
        if self._pylon_due():
            if bot.can_afford(U.PYLON):
                return await macro.build_pylon()
            macro.saving_for = U.PYLON
            return False
        if not bot.structures(U.PYLON).ready:
            return False
        if gates < 1:
            return await self._buy(U.GATEWAY)
        geysers = macro.live_gases() + bot.worker_en_route_to_build(U.ASSIMILATOR)
        if geysers < 1:
            return await self._geyser()
        if macro.count(U.CYBERNETICSCORE) < 1:
            if up:
                return await self._buy(U.CYBERNETICSCORE)
            macro.saving_for = U.CYBERNETICSCORE
            return False
        if macro.bases + bot.worker_en_route_to_build(U.NEXUS) < 2:
            spot, free = await macro.next_base_spot()
            if spot is not None:
                macro._walk_ahead(spot)
                if bot.can_afford(U.NEXUS) and free and macro.expand(spot):
                    return True
            macro.saving_for = U.NEXUS
            return False
        if geysers < 2:
            return await self._geyser()
        if macro.count(U.TWILIGHTCOUNCIL) < 1:
            if bot.structures(U.CYBERNETICSCORE).filter(lambda c: c.build_progress > 0.93):
                return await self._buy(U.TWILIGHTCOUNCIL)
        elif self.glaives() == 0 and bot.structures(U.TWILIGHTCOUNCIL).ready:
            if bot.can_afford(Up.ADEPTPIERCINGATTACK) and bot.research(Up.ADEPTPIERCINGATTACK):
                self._say("the upgrade begins")
                return True
            macro.saving_for = Up.ADEPTPIERCINGATTACK
            return False
        if gates < self.gateways:
            return await self._buy(U.GATEWAY)
        return False

    def _pylon_due(self) -> bool:
        bot, macro = self.bot, self.bot.macro
        pending = bot.already_pending(U.PYLON) + bot.worker_en_route_to_build(U.PYLON)
        if not bot.structures(U.PYLON) and not pending:
            return bot.supply_used >= 14
        gates = bot.structures({U.GATEWAY, U.WARPGATE}).filter(lambda g: g.build_progress > 0.6).amount
        coming = 8 * pending + sum(15 for n in bot.townhalls.not_ready if n.build_progress > 0.7)
        burn = 2 + bot.townhalls.ready.amount * 1.5 + 2 * gates * (0.5 if not macro.warpgate_done else 1.4)
        return bot.supply_left + coming < burn and pending < 3 and bot.supply_cap < 200

    def _geysers_near(self) -> list[Unit]:
        """Those of our main first, then those of the natural."""
        bot = self.bot
        return [g for n in sorted(bot.townhalls.ready, key=lambda n: n.distance_to(bot.start_location)) for g in bot.vespene_geyser.closer_than(10, n)]

    # ------------------------------------------------------------ the attack --
    def _joins(self, u: Unit) -> bool:
        return u.type_id is U.ADEPT if not self.opening else super()._joins(u)

    def _after(self) -> None:
        self._grow("the attack is over")

    def _enough_to_leave(self) -> tuple[int, int]:
        """How many leave our base together: (the first group, later ones). The first one gets there when the upgrade is done."""
        first = config.GLAIVES_LEAVE if self.glaives() >= config.GLAIVES_LEAVE_WITH else 99
        return first, config.GLAIVES_PACK

    def _attack(self, out: list[Unit], all_of_us: int) -> None:
        """A handful that lost the others goes home and leaves again with the next ones: in Deimos's lost games they died in small groups."""
        ball = self._packs(out)[0]
        middle = Point2.center([u.position for u in ball])
        if len(ball) < config.GLAIVES_TOO_FEW and self.gone and not self._foes(middle, 15) and len(ball) < all_of_us:
            self._say("only %d together at %s, they wait for the others at home", len(ball), middle.rounded)
            self._sent.clear()
            self.gone = False
            return
        super()._attack(out, all_of_us)

    def _together(self, ball: list[Unit], out: list[Unit], middle: Point2) -> bool:
        return True                 # they met at home

    def warp_pylon(self) -> Unit | None:
        """At home a new unit arrives in 4 seconds instead of 11, and doesn't stand there alone. Deimos always did it that way."""
        return None

    def _strength_of(self, kind: U) -> float:
        if kind is U.ADEPT:
            return config.GLAIVES_HOLDS if self.glaives() >= 1 else config.GLAIVES_HOLDS_BEFORE
        return super()._strength_of(kind)

    def _holds(self, pack: list[Unit], middle: Point2) -> float:
        return self._ours(pack)

    def _their_bases(self) -> list[Point2]:
        """Those we saw, and those that every Zerg has, until we looked and nothing stands there."""
        bot = self.bot
        for p in (self.thirds[0], self.natural, bot.enemy_start_locations[0]):
            seen = any(p.distance_to(q) < 5 for q in self._hall_spots)
            if not seen and p not in self._gone and bot.is_visible(p):
                self._gone.add(p)
        guessed = [p for p in (self.thirds[0], self.natural, bot.enemy_start_locations[0]) if p not in self._gone]
        return guessed + [q for q in self._hall_spots if all(q.distance_to(p) > 5 for p in guessed)]

    def _next_hall(self, middle: Point2) -> Point2 | None:
        """Where the drones are: their third base first, and on to the next one when nobody is mining there any more."""
        bot, now = self.bot, self.bot.time
        bases = self._their_bases()
        if not bases:
            return None
        if self.target in bases:
            here = self.target
            if middle.distance_to(here) > 10 or any(w.distance_to(here) < 11 for w in bot.enemy_units.of_type(WORKERS)):
                self._quiet_since = None
                return here
            self._quiet_since = self._quiet_since or now
            if now - self._quiet_since < config.GLAIVES_QUIET:
                return here
            self._empty[here] = now
        self._quiet_since = None
        fresh = [p for p in bases if now - self._empty.get(p, -999.0) > config.GLAIVES_EMPTY_FOR] or [min(bases, key=lambda p: self._empty.get(p, -999.0))]
        if self.target is None and self.thirds[0] in fresh:
            self.target = self.thirds[0]
            return self.target
        walks = bot.army.posts.ground.walks(tuple(middle), [tuple(p) for p in fresh])
        self.target = min(zip(walks, fresh))[1]
        self._say("on to %s", self.target.rounded)
        return self.target

    def _spot_at(self, hall: Point2) -> Point2:
        """In their mineral line, not on the far side of the hatchery."""
        fields = self.bot.mineral_field.closer_than(9, hall)
        return hall.towards(fields.center, 4.5) if fields else hall
