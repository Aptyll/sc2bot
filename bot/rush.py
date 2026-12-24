"""Holding an early rush: notice that we are weaker, buy army first, and fight as one group with the probes.

Why this exists (research/early-rushes.md has the numbers). A zergling flood beat us at 5:59 on the ladder on
2026-12-24, and a practice copy of it beat the bot of that day on every ladder map. Replays showed the same things:

- **We didn't notice.** "Outmatched" compared what armies cost. 21 zerglings cost less than two stalkers and two
  sentries, and beat them easily. So the bot kept buying probes and saved for a third nexus during the attack.
  Now both sides are compared by damage and hp (`strength_ratio`), and units seen far from home count too.
- **We fought in pieces.** Stalkers stepped back from melee units one by one, in every direction, while probes were
  called to fight and sent back to mine every second. Now, while we are weaker, everyone fights around one spot in the
  mineral line, where only a few zerglings can reach each unit, and the probes there join and stay until it is over.

It only acts before config.RUSH_UNTIL and only while the attack is a real match for us: a stronger army fights the
normal way (bot/army.py). Probes that run from a fight they can't win are bot/probe_safety.py's job, not this one's.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.combat import Side, strength_ratio

if TYPE_CHECKING:
    from bot.army import Army

log = logging.getLogger(__name__)

MELEE = {U.ZERGLING, U.ZEALOT}
STAY_HOME = {U.QUEEN, U.SPINECRAWLER, U.SPINECRAWLERUPROOTED}   # seen by a scout, but not on their way to us


# ------------------------------------------------------------------ pure --
def mostly_melee(counts: dict[U, float]) -> bool:
    """counts: what the attackers are worth, by type. True when zerglings and zealots are most of it."""
    total = sum(counts.values())
    return total > 0 and sum(v for t, v in counts.items() if t in MELEE) >= config.RUSH_MELEE_SHARE * total


def group_up(ratio: float, before: bool) -> bool:
    """Fight as one group with the probes? The bar to stop is higher than the bar to start, so nobody turns around
    every second."""
    return ratio < (config.RUSH_GROUP_UNTIL if before else config.RUSH_GROUP_BELOW)


def probes_to_win(army: Side, probe: Side, enemy: Side, available: int, ratio: float) -> int | None:
    """The fewest probes that make the army this much stronger than the attackers, or None if all of them don't."""
    for n in range(0, available + 1):
        if strength_ratio(army.plus(n * probe.dps, n * probe.hp), enemy) >= ratio:
            return n
    return None


# ------------------------------------------------------------------- bot --
class RushDefense:
    def __init__(self, army: Army) -> None:
        self.army = army
        self.bot = army.bot
        self.grouped = False                  # fighting around `stand` with the probes
        self.stand: Point2 | None = None
        self.weaker_at = -999.0               # last time the enemy army we know of was a match for ours
        self.under_attack_at = -999.0         # last time enemy fighters were at our bases
        self._lings_at = -999.0
        self.striking = False                 # everyone goes for them, instead of waiting in the mineral line
        self._gather_since = -999.0

    @property
    def early(self) -> bool:
        return config.RUSH_DEFENSE and self.bot.time < config.RUSH_UNTIL

    # ------------------------------------------------------------ noticing --
    def look(self, threats: Units) -> None:
        """Once per step, before anything is decided: how strong are they, against what we have?"""
        if not self.early:
            return
        bot, army = self.bot, self.army
        if threats:
            self.under_attack_at = bot.time
        known = self.known_enemies()
        lings = sum(1 for e in known if e.type_id == U.ZERGLING)
        if self.flood_read() or (lings >= config.FLOOD_LINGS and mostly_melee(self._worth(known))):
            self._lings_at = bot.time
        if not known:
            return
        ours = list(army.units())
        ratio = strength_ratio(army._side(ours, known), army._side(known, ours)) if ours else 0.0
        worth = sum(self._worth(known).values())
        if worth >= config.RUSH_MIN_WORTH and ratio < config.RUSH_WEAKER_RATIO:
            if bot.time - self.weaker_at > 30:
                log.info("[%s] rush: %d enemy fighters known, worth %.0f, we are at %.2f of what we need",
                         bot.time_formatted, len(known), worth, ratio)
            self.weaker_at = bot.time

    def known_enemies(self) -> list[Unit]:
        """Fighters seen in the last config.RUSH_MEMORY seconds, wherever they were."""
        now = self.bot.time
        return [u for u, at in self.army._seen.values() if now - at < config.RUSH_MEMORY and u.type_id not in STAY_HOME]

    def _worth(self, units: list[Unit]) -> dict[U, float]:
        out: dict[U, float] = {}
        for u in units:
            cost = self.bot.calculate_unit_value(u.type_id)
            out[u.type_id] = out.get(u.type_id, 0.0) + cost.minerals + cost.vespene
        return out

    def flood_read(self) -> bool:
        """The scouting's read of many zerglings on the way (bot/build_read.py)."""
        from bot.build_read import Signal

        flood = getattr(Signal, "LING_FLOOD", None)
        return flood is not None and self.bot.scouting.read.has(flood)

    @property
    def weaker(self) -> bool:
        """Army before economy and tech."""
        return self.early and (self.bot.time - self.weaker_at < config.RUSH_HOLD_SECONDS or self.flood_read())

    @property
    def imminent(self) -> bool:
        """An attack that arrives before or with our first stalker: an early pool or proxied gateways or barracks."""
        from bot.build_read import Signal

        read = self.bot.scouting.read
        return (config.RUSH_DEFENSE and self.bot.time < config.IMMINENT_UNTIL
                and (read.response.rushed or read.has(Signal.PROXY) or read.has(Signal.WORKER_RUSH)))

    def units_first(self) -> U | None:
        """What an idle gateway makes next while a rush is on its way. It comes before any building, warpgate or probe.

        Read as a proxy at 1:40, we used to buy two pylons, two gateways and warpgate until 2:28, and met five zealots
        at 2:45 with one of our own. Without a read this is only the first zealot, while the core builds.
        """
        bot = self.bot
        if not config.RUSH_DEFENSE or bot.supply_left < 2 or not bot.structures(U.GATEWAY).ready.idle:
            return None
        if self.imminent or (bot.time < config.UNITS_FIRST_UNTIL and bot.macro.under_threat()):
            return self.army.desired_type()
        if (not bot.structures(U.CYBERNETICSCORE).ready and self.army.early_zealot_cap() and not bot.units(U.ZEALOT)
                and not bot.already_pending(U.ZEALOT)):
            return U.ZEALOT
        return None

    @property
    def lings(self) -> bool:
        """Many zerglings: zealots beat them for their price, stalkers and sentries don't."""
        return self.early and self.bot.time - self._lings_at < config.FLOOD_HOLD_SECONDS

    @property
    def fighting(self) -> bool:
        """Enemies are at our bases or were a moment ago: no saving for a nexus or tech now."""
        return self.early and self.bot.time - self.under_attack_at < config.RUSH_FIGHT_SECONDS

    def contested(self, spot: Point2) -> bool:
        """Enemy fighters stand where we want to build: the probe would die on its way, again and again."""
        return self.early and bool(self.army.enemy_fighters().closer_than(config.RUSH_NO_BUILDING, spot))

    # ------------------------------------------------------------- fighting --
    def fight(self, army: Units, threats: Units) -> bool:
        """Take over the army for a melee rush we can't simply beat. True if it did.

        If the army and part of the probes beat them clearly, everyone gathers in the mineral line for a few seconds
        and goes for them together. If not, the army stands in the mineral line, the probes keep mining, and all of
        them fight there once the attackers come in.
        """
        bot = self.bot
        ground = threats.filter(lambda e: not e.is_flying)
        if not self.early or not ground or not bot.townhalls or not mostly_melee(self._worth(list(threats))):
            self._stop()
            return False
        base = min(bot.townhalls, key=lambda n: (-min(4, ground.closer_than(14, n).amount), ground.closest_distance_to(n)))
        foes = [e for e in self.army._enemies_around(base.position, 32.0, memory=6.0) if not e.is_flying] or list(ground)
        ours = list(army.closer_than(25, base))
        side, theirs = self.army._side(ours, foes), self.army._side(foes, ours or list(bot.workers[:1]))
        ratio = strength_ratio(side, theirs)
        was = self.grouped
        self.grouped = group_up(ratio, was)
        if not self.grouped:
            self._stop()
            return False
        self.stand = self._stand_at(base)
        if not was:
            self._gather_since = bot.time
            log.info("[%s] rush: %d enemies, ratio %.2f, everyone fights at %s", bot.time_formatted, len(foes), ratio,
                     self.stand.rounded)
        self._probes(base, ground, foes, side, theirs, army)
        for u in army:
            self._unit(u, ground)
        return True

    def _stand_at(self, base: Unit) -> Point2:
        """In the mineral line, between the nexus and the patches."""
        minerals = self.bot.mineral_field.closer_than(10, base)
        return base.position.towards(minerals.center, config.RUSH_STAND) if minerals else base.position

    def _unit(self, u: Unit, foes: Units) -> None:
        reach = config.RUSH_STRIKE_REACH if self.striking else config.RUSH_LEASH
        close = foes.filter(lambda e: e.distance_to(self.stand) < reach or e.distance_to(u) < 2.5)
        if not close:
            if u.distance_to(self.stand) > 3:
                u.move(self.stand)
            return
        if u.type_id in (U.STALKER, U.SENTRY):
            in_range = close.filter(lambda e: u.target_in_range(e))
            if in_range and (u.weapon_cooldown <= 0 or u.type_id == U.SENTRY):
                u.attack(min(in_range, key=lambda e: (e.health + e.shield, e.distance_to(u))))
                return
            if in_range:
                # Reloading. A melee unit on us: a step towards the probes, not away from everyone.
                if min(e.distance_to(u) for e in in_range) < 2 and u.shield < 0.5 * u.shield_max and u.distance_to(self.stand) > 2:
                    u.move(self.stand)
                return
        u.attack(close.closest_to(u))

    def _probes(self, base: Unit, ground: Units, foes: list[Unit], side: Side, theirs: Side, army: Units) -> None:
        """Which probes fight, and whether everyone goes out to meet the attackers."""
        bot = self.bot
        members = self.army.worker_defenders
        here = ground.filter(lambda e: e.distance_to(self.stand) < config.RUSH_PROBE_REACH or e.distance_to(base) < 7)
        free = bot.workers.filter(lambda w: (w.tag in members or w.tag not in bot.reserved_workers)
                                  and w.distance_to(base) < config.RUSH_PROBES_FROM)
        if not free:
            return
        one = free.first
        dps, hp = self.army._side([one], foes).dps, one.health_max + one.shield_max
        need = probes_to_win(side, Side(dps, hp), theirs, free.amount, config.RUSH_STRIKE_RATIO)
        can_win = need is not None and need <= config.RUSH_STRIKE_SHARE * free.amount
        if can_win and not self.striking:
            # Together, not one by one: wait in the mineral line until most of them are there.
            group = free.tags_in(members)
            arrived = group.closer_than(7, self.stand).amount
            if here or arrived >= 0.7 * max(need, 1) or bot.time - self._gather_since > config.RUSH_GATHER_SECONDS:
                self.striking = True
                log.info("[%s] rush: %d units and %d probes strike %d enemies", bot.time_formatted, army.amount, need, len(foes))
        if can_win or self.striking:
            wanted = max(need if need is not None else free.amount, len(members))
        else:
            self._gather_since = bot.time
            local = free.filter(lambda w: w.distance_to(base) < 16)
            best = strength_ratio(side.plus(local.amount * dps, local.amount * hp), theirs)
            wanted = local.amount if here.amount >= (1 if members else 3) and best >= config.RUSH_PROBE_MIN else 0
            if not wanted and not here:
                self._send_back()
        toward = ground.closest_to(base).position if self.striking else self.stand
        for w in free.tags_not_in(members).sorted_by_distance_to(toward):
            if len(members) >= wanted:
                break
            members.add(w.tag)
            bot.reserved_workers.add(w.tag)
        targets = ground.filter(lambda e: e.distance_to(self.stand) < config.RUSH_STRIKE_REACH) if self.striking else here
        for w in free.tags_in(members):
            if w.shield < 1 and w.health <= config.RUSH_PROBE_HURT and self._run(w, base, ground):
                continue
            if targets:
                w.attack(targets.closest_to(w))
            elif w.distance_to(self.stand) > 3:
                w.move(self.stand)

    def _run(self, w: Unit, base: Unit, ground: Units) -> bool:
        """A nearly dead probe leaves for another base: it costs the attackers more time than it could deal damage."""
        safe = self.bot.townhalls.ready.filter(lambda n: n.tag != base.tag and ground.closest_distance_to(n) > 15)
        minerals = self.bot.mineral_field.closer_than(10, safe.closest_to(w)) if safe else None
        if not minerals:
            return False
        self.army.worker_defenders.discard(w.tag)
        self.bot.reserved_workers.discard(w.tag)
        w.move(safe.closest_to(w).position)
        w.gather(minerals.closest_to(w), queue=True)
        return True

    def _send_back(self) -> None:
        self.striking = False
        self.army._release_defenders()

    def _stop(self) -> None:
        if self.grouped:
            self.grouped = False
            self._send_back()
        self.stand = None
