"""Adepts with Resonating Glaives from two bases: an attack that leaves at 4:20, hunts drones and doesn't stop.

Why this exists (2026-12-24). Against Atlas, the best bot on the ladder, one plan of the Protoss bots worked far better than all others:
Deimos had 14 or more Adepts with Glaives at 5:30 in 16 games of October and November and won 11 of them. With 9 to 12 it won 4 of 19. People play
the same attack against a Zerg who takes three bases and makes nothing but drones and zerglings.

Why it works: an Adept with Glaives does about 20 damage a second to light units, and needs two shots for a zergling or a drone. A Stalker does 10.
In staged fights 10 Adepts beat 36 fast zerglings and 8 of them lived. Stalkers for the same money lost to that many.

What the recordings say about how to do it (research/atlas.md):
- Drones first: from 47 at 5:30 to 24 at 7:00 in the won games. Every wave of zerglings that comes to stop it dies on the way.
- Together: in the lost games the same number of Adepts walked over in groups of one to four. Here 16 leave together, later ones in groups of
  8, and a handful that lost the others goes home and leaves again with the next ones.
- Shades: drones run from Adepts and are faster. They stay near their base and wait ten steps away, all in one place, and there the shades go.
- It never stops: new ones all the time, out of six gateways, and nothing else is bought until 6:00.

Without the Stargate and the Void Ray that Deimos builds first, the Glaives are done a minute sooner, at about 4:15, and 16 Adepts are out at 4:40.

First real match with it (2026-12-24): lost at 12:17. 23 Adepts stood at Atlas's third base when it died at 5:17, with 47 drones and 39 zerglings
left. We called the attack off then, because no other base had been seen yet, and before that the group shot at the hatchery for 20 seconds while
9 drones stood 11 steps away. Later ones that followed in groups of 3 or 4 were hunted down. All of that is repaired here.

The next three matches were won, at 9:46, 9:42 and 9:39. So it is played against others too, but only against a Zerg who has nothing to hold it
with (is_greedy): our probe scout finds three bases, or few zerglings in his main, and no Roach Warren between 2:00 and 3:25. Until then the
normal opening has bought nothing that this attack can't use. Two of three recorded Masters Zergs stand like that at 3:25 (research/human-zergs.md).

How the group walks and fights comes from bot/four_gate.py. Here is what is bought, and whom it goes for.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from sc2.data import Race
from sc2.ids.ability_id import AbilityId
from sc2.ids.buff_id import BuffId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId as Up
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.build_read import WORKERS, EnemySnapshot, Signal
from bot.four_gate import FourGate

if TYPE_CHECKING:
    from bot.main import BulwarkBot


def is_greedy(s: EnemySnapshot, signals: set[Signal]) -> bool:
    """A Zerg with nothing to hold us: few zerglings, no Roaches and no building that makes them. We know that when he has a third base already,
    or when our scout has been through his main to count. It often dies there, with about half of it seen."""
    if s.race != "Zerg" or signals - {Signal.GREEDY} or any(s.structures.get(k) for k in (U.ROACHWARREN, U.BANELINGNEST)):
        return False
    if s.units.get(U.ZERGLING, 0) > config.GLAIVES_GREEDY_LINGS or any(s.units.get(k) for k in (U.ROACH, U.RAVAGER, U.BANELING)):
        return False
    return s.bases >= 3 or s.bases == 2 and s.main_share_since(config.SCOUT_COUNT_FROM) >= config.GLAIVES_GREEDY_SHARE


class Glaives(FourGate):
    NAME = "glaives"

    def __init__(self, bot: BulwarkBot) -> None:
        super().__init__(bot)
        self.keep = self.keep_fast = 0.0       # they are slower than zerglings: they stand and shoot
        self.probes = config.GLAIVES_PROBES
        self.gateways = config.GLAIVES_GATEWAYS
        self.builder_at = 1e9                  # no pylon over there: at home a new unit arrives in 4 seconds instead of 11
        self._been_at: list[Point2] = []       # bases of theirs where we stood and saw no drone any more
        self._gone: set[Point2] = set()
        self._quiet_since: float | None = None
        self._cast: dict[int, float] = {}      # Adept -> when it sent its last shade
        self._jumps: list[dict] = []           # shades on their way: who sent them, where to, when they jump
        self._bold = False                     # few zerglings around: drones first
        self._waits = -99.0                    # when the group last stood still for those behind it
        self._razing: Point2 | None = None     # no drones to hunt: the building that goes down now

    def on_start(self) -> None:
        super().on_start()
        self.steal.over = True

    def lead(self) -> None:
        if not self.on:
            self._look_for_greed()
        super().lead()

    def _look_for_greed(self) -> None:
        """Until the Twilight Council at 3:38 the normal opening buys nothing that this attack can't use, so the choice waits for our scout."""
        bot = self.bot
        if not config.GLAIVES_GREEDY or not config.GLAIVES_GREEDY_FROM <= bot.time <= config.GLAIVES_GREEDY_UNTIL or bot.enemy_race is not Race.Zerg:
            return
        if bot.macro.bases < 2 or not bot.structures(U.CYBERNETICSCORE) or bot.structures({U.ROBOTICSFACILITY, U.STARGATE}):
            return
        if is_greedy(bot.scouting.snapshot(), bot.scouting.read.signals):
            self.on = self.late = self.opening = self.attacking = True
            self._say("he has nothing to hold us with, so we attack early")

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
        return self.opening and u.type_id is U.ADEPT

    def _at_home(self, group: Units) -> list[Unit]:
        """Once no more Adepts are made, those at home stop waiting for a full group: a few of them stay with our army."""
        home = super()._at_home(group)
        if self.opening or not home:
            return home
        if len(home) >= config.GLAIVES_TOO_FEW and self.gone:
            self._sent |= {u.tag for u in home}
            self._say("the last %d leave our base", len(home))
        else:
            for u in home:
                self.bot.army.detached.pop(u.tag, None)
        return []

    def _after(self) -> None:
        self._grow("the attack is over")

    def _over(self, group: Units) -> bool:
        """Also when he has a crowd of Roaches before we have left: these come to us, and Adepts are the wrong army to stop them."""
        roaches = sum(s.type_id in (U.ROACH, U.RAVAGER) for s in self.bot.scouting.army_book.values())
        if not self.gone and roaches >= config.GLAIVES_ROACHES:
            self._say("we stay at home, he has %d Roaches", roaches)
            return True
        return super()._over(group)

    def _enough_to_leave(self) -> tuple[int, int]:
        """How many leave our base together: (the first group, later ones). The first one gets there when the upgrade is done."""
        first = config.GLAIVES_LEAVE if self.bot.time < config.GLAIVES_LEAVE_AT else config.GLAIVES_LEAVE_LATE
        return first if self.glaives() >= config.GLAIVES_LEAVE_WITH else 99, config.GLAIVES_PACK

    def _attack(self, out: list[Unit], all_of_us: int) -> None:
        """A handful that lost the others goes home and leaves again with the next ones: in Deimos's lost games they died in small groups."""
        ball = self._leader_first(out)[0]
        middle = Point2.center([u.position for u in ball])
        if len(ball) < config.GLAIVES_TOO_FEW and self.gone and not self._foes(middle, 15) and len(ball) < all_of_us and self._may_step_back(middle):
            self._say("only %d together at %s, they wait for the others at home", len(ball), middle.rounded)
            self._sent.clear()
            self.gone = False
            return
        if not self._wait_for_the_last(ball, out, middle):
            super()._attack(out, all_of_us)

    def _wait_for_the_last(self, ball: list[Unit], out: list[Unit], middle: Point2) -> bool:
        """Before the first shades go: 16 on a long walk become 12 and 4, and the 4 fight alone while the others jump. They catch up first."""
        now, near = self.bot.time, min((middle.distance_to(p) for p in self._their_bases()), default=0.0)
        if not config.GLAIVES_SHADE_FAR < near < config.GLAIVES_SHADE_FAR + 14 or self._foes(middle, 15):
            return False
        in_it = {u.tag for u in ball}
        late = [u for u in out if u.tag not in in_it and u.distance_to(middle) < 25]
        if not late or config.GLAIVES_WAIT < now - self._waits < 30:
            return False
        if now - self._waits >= 30:
            self._waits = now
            self._say("%d wait for %d behind them", len(ball), len(late))
        for u in ball + late:
            if u.distance_to(middle) > 2:
                u.move(middle)
        return True

    def _may_step_back(self, middle: Point2) -> bool:
        """Not once they are there: they are slower than zerglings, and every second in a mineral line costs drones."""
        return all(middle.distance_to(p) > config.GLAIVES_SHADE_FAR for p in self._their_bases())

    # ------------------------------------------------------------ the drones --
    def _first_base(self) -> Point2:
        """Atlas has 10 to 16 drones at its third base by 5:16. Others have most of theirs in the main and at the natural (config.GLAIVES_DRONES)."""
        return self.natural if self.late else super()._first_base()

    def _drones_at(self, base: Point2) -> float:
        """How many to expect there: a short walk against many drones. Against Atlas the closest base is always the next one."""
        if not self.late:
            return 1.0
        main, natural, other = config.GLAIVES_DRONES
        return main if base == self.bot.enemy_start_locations[0] else natural if base == self.natural else other

    def _crowd(self, where: Point2, reach: float) -> tuple[Point2, int] | None:
        """The place where most of their drones stand, of those that we see this close: its middle and how many."""
        drones = [w.position for w in self.bot.enemy_units.of_type(WORKERS) if w.distance_to(where) < reach]
        if len(drones) < config.GLAIVES_CROWD:
            return None
        head = max(drones, key=lambda p: sum(p.distance_to(q) < 4 for q in drones) - 0.15 * p.distance_to(where))
        near = [p for p in drones if p.distance_to(head) < 4]
        return Point2.center(near), len(near)

    def _spot_at(self, hall: Point2, middle: Point2) -> Point2:
        """To the drones. They don't leave a base when we come, they run ten steps and wait there in a crowd. Without any in sight: the
        mineral line, not the far side of the hatchery."""
        crowd = self._crowd(middle, config.GLAIVES_PREY)
        if crowd is not None:
            return crowd[0]
        if hall == self._razing:
            return hall
        fields = self.bot.mineral_field.closer_than(9, hall)
        return hall.towards(fields.center, 4.5) if fields else hall

    def _pick(self, u: Unit, fighters: list[Unit], drones: list[Unit], halls: list[Unit], buildings: list[Unit], taken: dict[int, float]) -> Unit | None:
        """Drones before zerglings, as long as there are few of these."""
        if self._bold:
            e = super()._pick(u, [], drones, [], [], taken)
            if e is not None:
                return e
        if self._razing is not None:
            halls = [s for s in buildings if s.position.distance_to(self._razing) < 1] or halls
        return super()._pick(u, fighters, drones, halls, buildings, taken)

    def _comes_first(self, e: Unit) -> bool:
        """An Adept needs two shots for a zergling or a drone, and 17 for a Roach."""
        return e.is_light

    # ------------------------------------------------------------ the shades --
    def _control(self, ball: list[Unit], middle: Point2, goal: Point2, foes: list[Unit], back: bool = False) -> None:
        self._bold = self._worth([e for e in foes if self._comes_first(e) and e.distance_to(middle) < 12]) < config.GLAIVES_BOLD * self._ours(ball)
        busy = self._shades(ball, middle, goal, foes) if config.GLAIVES_SHADES and len(ball) >= config.GLAIVES_SHADE_GROUP else set()
        rest = [u for u in ball if u.tag not in busy]
        if rest:
            super()._control(rest, middle, goal, foes, back)

    def _shades(self, ball: list[Unit], middle: Point2, goal: Point2, foes: list[Unit]) -> set[int]:
        """An Adept can send a shade ahead, fights on, and 7 seconds later stands where the shade is. Returns who sends one now.

        The whole group does it at once: into the crowd of drones, which is faster than an Adept but not faster than a shade, into the mineral
        line from the edge of the base, or a few steps out of a crowd of zerglings. In all recorded games that Deimos won it did this."""
        now, tags = self.bot.time, {u.tag for u in ball}
        jump = next((j for j in self._jumps if j["tags"] & tags), None)
        if jump is not None:
            self._steer(jump, ball, middle, goal)
            if now > jump["at"] + 0.3:
                self._jumps.remove(jump)
            return set()
        ready = [u for u in ball if u.type_id == U.ADEPT and now - self._cast.get(u.tag, -99.0) > config.GLAIVES_SHADE_AGAIN]
        if len(ready) < 0.7 * len(ball):
            return set()
        to = self._where_to(middle, goal, foes)
        if to is None:
            return set()
        for u in ready:
            u(AbilityId.ADEPTPHASESHIFT_ADEPTPHASESHIFT, to)
            self._cast[u.tag] = now
        self._jumps.append({"tags": {u.tag for u in ready}, "from": middle, "to": to, "cast": now, "at": now + config.GLAIVES_SHADE_LIFE,
                            "shades": set(), "judged": False})
        return {u.tag for u in ready}

    def _steer(self, jump: dict, ball: list[Unit], middle: Point2, goal: Point2) -> None:
        """A shade can be led while it lives: after the drones. Just before the jump we look at both places, and stay if it is worse there."""
        bot, now = self.bot, self.bot.time
        if now < jump["cast"] + 1:
            others = set().union(*(j["shades"] for j in self._jumps if j is not jump))
            jump["shades"] |= {s.tag for s in bot.units(U.ADEPTPHASESHIFT) if s.tag not in others and s.distance_to(jump["from"]) < 14}
        shades = bot.units(U.ADEPTPHASESHIFT).tags_in(jump["shades"])
        if not shades:
            return
        there = shades.center
        crowd = self._crowd(there, 1 + 5.6 * max(0.5, jump["at"] - now))
        to = crowd[0] if crowd is not None else jump["to"]
        for s in shades:
            if s.distance_to(to) > 1 and not (s.is_moving and isinstance(s.order_target, Point2) and s.order_target.distance_to(to) < 1):
                s.move(to)
        if jump["judged"] or now < jump["at"] - 0.4:
            return
        jump["judged"] = True
        n = len(jump["tags"])
        drones = bot.enemy_units.of_type(WORKERS)
        prey, prey_here = min(n, drones.closer_than(5, there).amount), min(n, drones.closer_than(5, middle).amount)
        over, here = self._worth(self._foes(there, 7)), self._worth(self._foes(middle, 7))
        gain = prey - prey_here + (middle.distance_to(goal) - there.distance_to(goal)) / 20 - 0.25 * (over - here)
        go = gain >= 0 and (over <= here or over < 1.2 * self._ours(ball))
        self._say("%d %s %s: %d drones and %.0f zerglings' worth there, %d and %.0f here", n, "jump to" if go else "don't jump to", there.rounded,
                  prey, over, prey_here, here)
        if not go:
            for u in ball:
                if u.tag in jump["tags"]:
                    u(AbilityId.CANCEL_ADEPTPHASESHIFT)

    def _where_to(self, middle: Point2, goal: Point2, foes: list[Unit]) -> Point2 | None:
        """Where the shades go: to the drones in sight, into the mineral line that we walk to, or away from a crowd of zerglings."""
        bot, ground = self.bot, self.bot.army.posts.ground
        crowd = self._crowd(middle, config.GLAIVES_PREY)
        to = crowd[0] if crowd is not None else goal
        if middle.distance_to(to) < config.GLAIVES_SHADE_FAR:
            walk = ground.walks(tuple(middle), [tuple(to)])[0]
            if (0 if crowd is not None else config.GLAIVES_SHADE_NEAR) < walk < config.GLAIVES_SHADE_FAR:
                return to
        close = [e for e in foes if e.ground_range < 2 and e.distance_to(middle) < config.GLAIVES_SHADE_SEES]
        if len(close) < config.GLAIVES_SHADE_CROWD:
            return None
        best, most = None, -1e9
        walks = ground.walks_from(tuple(middle))
        for k in range(16):
            p = middle + Point2((math.cos(k * math.pi / 8), math.sin(k * math.pi / 8))) * config.GLAIVES_SHADE_STEP
            if not bot.in_pathing_grid(p) or walks(tuple(p)) > 1.5 * config.GLAIVES_SHADE_STEP:
                continue
            score = sum(min(p.distance_to(e), 20.0) for e in close) / len(close) - 0.15 * p.distance_to(goal)
            if score > most:
                best, most = p, score
        return best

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
        """Those we saw, and those that every Zerg has, until we looked and nothing stands there. When all of these are dead: the places close to
        them, one after the other."""
        bot = self.bot
        first, others = (self.thirds[0], self.natural, bot.enemy_start_locations[0]), self.thirds[1:config.GLAIVES_SEARCH]
        for p in (*first, *others):
            if p not in self._gone and bot.is_visible(p) and all(p.distance_to(q) > 5 for q in self._hall_spots):
                self._gone.add(p)
        guessed = [p for p in first if p not in self._gone]
        known = guessed + [q for q in self._hall_spots if all(q.distance_to(p) > 5 for p in guessed)]
        return known or [p for p in others if p not in self._gone]

    def _no_base_left(self) -> bool:
        return not self._their_bases()

    def _next_hall(self, middle: Point2) -> Point2 | None:
        """Where the drones are: their third base or their natural first, and on to the next one when no crowd of them is in sight any more. Before
        we leave their main it is the pool's turn, without it there are no more zerglings. Once we have been everywhere, one hatchery after the
        other goes down."""
        now, ground = self.bot.time, self.bot.army.posts.ground
        bases = self._their_bases()
        if not bases:
            return None
        if self.target in bases and self._razing is None:
            here = self.target
            if self._crowd(middle, config.GLAIVES_PREY) is not None or middle.distance_to(here) > 10:
                self._quiet_since = None
                return here
            self._quiet_since = self._quiet_since or now
            if now - self._quiet_since < config.GLAIVES_QUIET:
                return here
            self._been_at.append(here)
        self._quiet_since = None
        fresh = [p for p in bases if p not in self._been_at]
        pools = [s.position for s in self.bot.enemy_structures if s.type_id == U.SPAWNINGPOOL]
        if self._razing in pools + bases and middle.distance_to(self._razing) < 10:
            return self._razing         # this one to its end
        near = [p for p, walk in zip(pools, ground.walks(tuple(middle), [tuple(p) for p in pools])) if walk < config.GLAIVES_POOL]
        if near or not fresh:
            return self._raze(middle, near or bases)
        self._razing = None
        if self.target is None and self._first_base() in fresh:
            self.target = self._first_base()
            return self.target
        walks = ground.walks(tuple(middle), [tuple(p) for p in fresh])
        self.target = min((walk / self._drones_at(p), p) for walk, p in zip(walks, fresh))[1]
        self._say("on to %s", self.target.rounded)
        return self.target

    def _raze(self, middle: Point2, places: list[Point2]) -> Point2:
        """The closest one, until it is gone."""
        if self._razing not in places:
            walks = self.bot.army.posts.ground.walks(tuple(middle), [tuple(p) for p in places])
            self._razing = min(zip(walks, places))[1]
            self._say("no drones here, now their building at %s", self._razing.rounded)
        return self._razing
