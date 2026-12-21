"""Army: gateway production, defending, attrition fights and unit micro.

Plan: sit in front of our newest base, next to cannons and batteries, and
take fights there. Away from home the army only fights when it is clearly
stronger and walks back the moment a fight turns. It pushes out only when
(nearly) maxed or far ahead, so trades happen on our terms.

Micro:
- Stalkers shoot the weakest target in range, step back while their weapon
  reloads, and blink out when shields are gone and health is low.
- Zealots run at the closest ground unit.
- Sentries stay behind the army, cast Guardian Shield against ranged armies,
  and keep energy for hallucinated phoenix scouts when idle.
- Early on, probes are pulled against worker rushes, small ling/zealot
  pokes and proxy cannons/pylons near our bases.
"""

from __future__ import annotations

import logging
from enum import Enum
from typing import TYPE_CHECKING

from sc2.ids.ability_id import AbilityId
from sc2.ids.buff_id import BuffId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.ids.upgrade_id import UpgradeId as Up
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.build_read import WORKERS

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)

ARMY_TYPES = {U.ZEALOT, U.STALKER, U.SENTRY, U.IMMORTAL, U.COLOSSUS}
WARP_ABILITY = {
    U.ZEALOT: AbilityId.WARPGATETRAIN_ZEALOT,
    U.STALKER: AbilityId.WARPGATETRAIN_STALKER,
    U.SENTRY: AbilityId.WARPGATETRAIN_SENTRY,
}
MIX_KEYS = {"zealot": U.ZEALOT, "stalker": U.STALKER, "sentry": U.SENTRY}
HARMLESS = {
    U.LARVA, U.EGG, U.OVERLORD, U.OVERLORDCOCOON, U.OVERSEER, U.OBSERVER, U.OBSERVERSIEGEMODE,
    U.CHANGELING, U.CHANGELINGMARINE, U.CHANGELINGMARINESHIELD, U.CHANGELINGZEALOT,
    U.CHANGELINGZERGLING, U.CHANGELINGZERGLINGWINGS, U.MULE, U.ADEPTPHASESHIFT,
}
DANGEROUS_NO_WEAPON = {
    U.BANELING, U.WIDOWMINE, U.WIDOWMINEBURROWED, U.DISRUPTOR, U.INFESTOR, U.HIGHTEMPLAR,
    U.RAVEN, U.VIPER, U.SWARMHOSTMP, U.CARRIER, U.BATTLECRUISER, U.LURKERMPBURROWED,
}
PROXY_TARGETS = {U.PYLON, U.PHOTONCANNON, U.BUNKER, U.SPINECRAWLER, U.GATEWAY, U.BARRACKS}


class Mode(Enum):
    DEFEND = "defend"
    ATTACK = "attack"


class Army:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.mode = Mode.DEFEND
        self.in_combat = False
        self._last_combat = -99.0
        self._attack_start_supply = 0.0
        self._blink_ready: dict[int, float] = {}
        self.worker_defenders: set[int] = set()
        self._attack_cooldown_until = 0.0
        self.waiting_production = 0
        self._closeout = False
        self._hunt_target: dict[int, Point2] = {}
        self.outmatched_at = -999.0  # last time an attack on our bases was bigger than our army
        self.peak_army_supply = 0.0
        # Units on vision duty, kept out of the main army: tag -> role ("tower" or "poke")
        self.detached: dict[int, str] = {}
        self._tower_of: dict[int, int] = {}       # unit tag -> watchtower tag
        self._next_poke = 5 * 60 + 30
        self._poke_started = 0.0

    # ------------------------------------------------------------- queries --
    def units(self) -> Units:
        return self.bot.units(ARMY_TYPES).filter(lambda u: not u.is_hallucination)

    def army_supply(self) -> float:
        supply = sum(self.bot.calculate_supply_cost(u.type_id) for u in self.units())
        self.peak_army_supply = max(self.peak_army_supply, supply)
        return supply

    def value(self, units: Units | list[Unit]) -> float:
        total = 0.0
        for u in units:
            cost = self.bot.calculate_unit_value(u.type_id)
            max_hp = u.health_max + u.shield_max
            frac = (u.health + u.shield) / max_hp if max_hp else 1.0
            total += (cost.minerals + cost.vespene) * (0.3 + 0.7 * frac)
        return total

    def enemy_fighters(self) -> Units:
        return self.bot.enemy_units.filter(
            lambda u: u.type_id not in HARMLESS
            and not u.is_snapshot
            and (u.can_attack or u.type_id in DANGEROUS_NO_WEAPON)
        )

    def rally_point(self) -> Point2:
        bot = self.bot
        enemy = bot.scouting.enemy_main_guess
        bases = bot.townhalls.ready or bot.townhalls
        if bases.amount <= 1:
            return bot.main_base_ramp.top_center.towards(bot.start_location, 2)
        front = bases.closest_to(enemy)
        return front.position.towards(enemy, 7)

    def threats(self) -> Units:
        bot = self.bot
        ours = bot.structures
        if not ours:
            return Units([], bot)
        fighters = self.enemy_fighters()
        workers = fighters.of_type(WORKERS)
        non_workers = fighters.exclude_type(WORKERS)
        threats = non_workers.filter(lambda e: ours.closest_distance_to(e) < config.THREAT_RADIUS)
        # Enemy workers only count when several come together (worker rush) or attack us.
        near_workers = workers.filter(lambda e: ours.closest_distance_to(e) < 12)
        if near_workers.amount >= 3 or bot.scouting.read.response.pull_workers:
            threats = threats + near_workers
        return threats

    # ---------------------------------------------------------------- step --
    async def step(self) -> None:
        bot = self.bot
        self.detached = {t: r for t, r in self.detached.items() if bot.units.find_by_tag(t) is not None}
        threats = self.threats()
        if threats and self.value(threats) > 0.8 * self.value(self.units()):
            self.outmatched_at = bot.time
        self._vision_duty(threats)
        self._hunters()
        army = self.units().tags_not_in(self.detached)
        fighters = self.enemy_fighters()
        self.in_combat = bool(threats) or (bool(fighters) and any(fighters.closer_than(10, u) for u in army))
        if self.in_combat:
            self._last_combat = bot.time

        self._worker_defense(threats, army)
        self._choose_mode(army)

        rally = self.rally_point()
        recall_share = 0.5 if self.closing_out() else 0.25  # closing out: only a real counter-attack recalls
        if self.mode is Mode.ATTACK and threats and self.value(threats) > max(800.0, recall_share * self.value(army)):
            # Defensive identity: a real counter-attack on our bases beats any attack of ours.
            log.info("[%s] bases under attack, army recalled", bot.time_formatted)
            self.mode = Mode.DEFEND
            self._attack_cooldown_until = bot.time + 60
        if self.mode is Mode.ATTACK:
            target = self._attack_target()
            if self._should_retreat(army):
                log.info("[%s] attack called off, back to defense", bot.time_formatted)
                self.mode = Mode.DEFEND
                self._attack_cooldown_until = bot.time + 90
                target = rally
        elif threats:
            home = bot.townhalls.center if bot.townhalls else bot.start_location
            target = threats.closest_to(home).position
            # A poke at a far base is not worth running into a bad fight away from the batteries.
            if not self._can_take_fight(army, target) and bot.structures.closest_distance_to(target) > 8:
                target = rally
        else:
            target = rally

        self._micro(army, target, rally)
        self._observers(army, target)

    # ------------------------------------------------------------- closeout --
    def closing_out(self) -> bool:
        """Far ahead: finish the game instead of trading forever (AI Arena scores a 60-minute tie as nothing).

        On when we have killed at least twice what we lost, after 12:00, with a big army; stays on until
        the army drops below CLOSEOUT_MIN_ARMY.
        """
        bot = self.bot
        sc = bot.state.score
        army = self.army_supply()
        if self._closeout:
            if army < config.CLOSEOUT_MIN_ARMY:
                self._closeout = False
                log.info("[%s] closeout off: army down to %d supply", bot.time_formatted, army)
            return self._closeout
        killed = sc.killed_value_units + sc.killed_value_structures
        lost = sc.lost_minerals_army + sc.lost_vespene_army + sc.lost_minerals_economy + sc.lost_vespene_economy
        if (bot.time > config.CLOSEOUT_EARLIEST and army >= config.CLOSEOUT_START_ARMY
                and killed >= config.CLOSEOUT_KILL_RATIO * max(lost, 1.0)):
            self._closeout = True
            log.info("[%s] closeout: killed %.0f vs lost %.0f, army %d supply: hunting every building",
                     bot.time_formatted, killed, lost, army)
        return self._closeout

    def _hunters(self) -> None:
        """While closing out, a few fast units sweep the stalest places on the map for hidden buildings."""
        bot = self.bot
        hunters = {t for t, r in self.detached.items() if r == "hunt"}
        if not self.closing_out():
            for t in hunters:
                self.detached.pop(t, None)
                self._hunt_target.pop(t, None)
            return
        units = self.units()
        free = units.tags_not_in(self.detached).of_type({U.STALKER, U.ZEALOT})
        while len(hunters) < config.HUNTERS and free:
            pick = (free.of_type(U.STALKER) or free).furthest_to(bot.start_location)
            self.detached[pick.tag] = "hunt"
            hunters.add(pick.tag)
            free = free.tags_not_in({pick.tag})
        taken = {p for t, p in self._hunt_target.items() if t in hunters}
        for tag in hunters:
            u = units.find_by_tag(tag)
            if u is None:
                self.detached.pop(tag, None)
                self._hunt_target.pop(tag, None)
                continue
            target = self._hunt_target.get(tag)
            if target is None or u.distance_to(target) < 3 or bot.is_visible(target):
                options = bot.scouting.stalest_hunt_points(u.position, 1, taken)
                if not options:
                    continue
                target = options[0]
                taken.add(target)
                self._hunt_target[tag] = target
            seen = bot.enemy_structures.closer_than(10, u)
            u.attack(seen.closest_to(u) if seen else target)

    def _choose_mode(self, army: Units) -> None:
        bot = self.bot
        if self.mode is not Mode.ATTACK and self.closing_out() and bot.time >= self._attack_cooldown_until - 40:
            self.mode = Mode.ATTACK
            self._attack_start_supply = self.army_supply()
            log.info("[%s] closeout attack (army supply %d)", bot.time_formatted, self._attack_start_supply)
            return
        if self.mode is Mode.ATTACK or bot.time < 6 * 60 + 30 or bot.time < self._attack_cooldown_until:
            return
        our_value = self.value(army)
        # What we saw recently can be a small part of their army: also use the biggest army we have ever seen.
        # Scouting rarely sees a whole army, so also assume a typical army for the game time
        # (about 1,000 resources per minute after 3:00). Lost to an unseen Terran army without this.
        expected = min(9000.0, max(0.0, (bot.time / 60 - 3) * 1000))
        enemy_value = max(bot.scouting.enemy_army_value(), bot.scouting.peak_enemy_army_value, expected)
        # Maxed out still needs at least an even trade on what we know of their army.
        maxed = bot.supply_used >= config.ATTACK_SUPPLY and our_value >= 1.2 * enemy_value
        far_ahead = (
            enemy_value > 0
            and our_value >= config.ATTACK_ARMY_RATIO * enemy_value
            and bot.supply_used >= 150
        )
        # Attrition: maxed with a bank that rebuilds most of the army is a trade we can always afford.
        # CheatInsane games sat at 200 supply with 20,000+ minerals banked and never moved out.
        remax = bot.supply_used >= 190 and bot.minerals >= 2500 and bot.vespene >= 500
        if maxed or far_ahead or remax:
            self.mode = Mode.ATTACK
            self._attack_start_supply = self.army_supply()
            log.info("[%s] moving out (army supply %d, value %.0f vs %.0f)",
                     bot.time_formatted, self._attack_start_supply, our_value, enemy_value)

    def _should_retreat(self, army: Units) -> bool:
        if self.closing_out():
            return False  # closing_out() itself ends once the army is too small
        if self.army_supply() < 0.5 * self._attack_start_supply:
            return True
        if not army:
            return True
        center = army.center
        local_enemy = self.enemy_fighters().closer_than(14, center)
        if not local_enemy:
            return False
        return self.value(army.closer_than(14, center)) < config.RETREAT_RATIO * self.value(local_enemy)

    def _can_take_fight(self, army: Units, where: Point2) -> bool:
        enemy = self.enemy_fighters().closer_than(14, where)
        if not enemy:
            return True
        defenses = self.bot.structures({U.PHOTONCANNON, U.SHIELDBATTERY}).ready.closer_than(10, where)
        ours = self.value(army) + 250 * defenses.amount
        return ours >= config.ENGAGE_RATIO_AWAY * self.value(enemy)

    def _attack_target(self) -> Point2:
        bot = self.bot
        structures = [s for s in bot.scouting.structures.values()]
        army = self.units()
        origin = army.center if army else bot.start_location
        if structures:
            return min(structures, key=lambda s: s.position.distance_to(origin)).position
        # Nothing known left: hunt. Go to the base location we have not looked at for the longest.
        return bot.scouting.stalest_location(origin)

    # --------------------------------------------------------------- vision --
    def _vision_duty(self, threats: Units) -> None:
        """Use a few units proactively: hold the watchtowers and poke the enemy natural for information."""
        bot = self.bot
        if bot.time < 4 * 60 or threats.amount >= 4:
            # Under real attack everyone fights.
            if threats.amount >= 4:
                self.detached.clear()
                self._tower_of.clear()
            return
        units = self.units()
        enemies = self.enemy_fighters()

        # Watchtowers: the two closest to our front, one cheap unit each.
        rally = self.rally_point()
        towers = bot.watchtowers.sorted_by_distance_to(rally)[:2] if bot.watchtowers else []
        held = set(self._tower_of.values())
        for tower in towers:
            if tower.tag in held:
                continue
            free = units.tags_not_in(self.detached).of_type({U.ZEALOT, U.STALKER})
            if free.amount < 6:
                break
            pick = (free.of_type(U.ZEALOT) or free).closest_to(tower)
            self.detached[pick.tag] = "tower"
            self._tower_of[pick.tag] = tower.tag
        for tag, tower_tag in list(self._tower_of.items()):
            u = units.find_by_tag(tag)
            tower = bot.watchtowers.find_by_tag(tower_tag) if bot.watchtowers else None
            if u is None or tower is None:
                self._tower_of.pop(tag, None)
                self.detached.pop(tag, None)
                continue
            danger = enemies.closer_than(9, u)
            if danger and self.value(danger) > self.value([u]) * 1.5:
                # Outnumbered: give the tower up, rejoin the army, try again later.
                self._tower_of.pop(tag)
                self.detached.pop(tag, None)
                u.move(rally)
                continue
            spot = tower.position.towards(rally, 1.5)
            if u.distance_to(spot) > 1.5:
                u.move(spot)

        # Poke: two stalkers run to the front of the enemy natural, look, and come back.
        pokers = [t for t, r in self.detached.items() if r == "poke"]
        if pokers:
            done = bot.time - self._poke_started > 40
            for tag in pokers:
                u = units.find_by_tag(tag)
                if u is None:
                    continue
                near = enemies.closer_than(10, u)
                hurt = u.shield < u.shield_max * 0.5
                if done or hurt or near.amount >= 3:
                    self.detached.pop(tag, None)
                    u.move(rally)
                    continue
                enat = bot.scouting.enemy_natural() or bot.scouting.enemy_main_guess
                look = enat.towards(rally, 12)
                if near and u.weapon_cooldown > 0:
                    u.move(u.position.towards(near.closest_to(u).position, -3))
                elif near:
                    u.attack(min(near, key=lambda e: e.health + e.shield))
                else:
                    u.move(look)
            return
        if self.mode is Mode.DEFEND and not self.in_combat and bot.time >= self._next_poke:
            stalkers = units.tags_not_in(self.detached).of_type(U.STALKER)
            if stalkers.amount >= 6:
                for u in stalkers.sorted_by_distance_to(bot.scouting.enemy_main_guess)[:2]:
                    self.detached[u.tag] = "poke"
                self._poke_started = bot.time
                self._next_poke = bot.time + 75
                log.info("[%s] poking the enemy natural for information", bot.time_formatted)

    # ---------------------------------------------------------------- micro --
    def _micro(self, army: Units, target: Point2, rally: Point2) -> None:
        bot = self.bot
        enemies = self.enemy_fighters()
        blink = bot.already_pending_upgrade(Up.BLINKTECH) == 1
        idle_home = target == rally and not self.in_combat
        for u in army:
            if idle_home:
                if u.distance_to(rally) > 6 and not u.is_moving:
                    u.move(rally.random_on_distance(3))
                continue
            near = enemies.closer_than(12, u)
            if u.type_id == U.STALKER:
                self._stalker(u, near, target, rally, blink)
            elif u.type_id == U.ZEALOT:
                ground = near.filter(lambda e: not e.is_flying)
                if ground:
                    u.attack(ground.closest_to(u))
                else:
                    u.attack(target)
            elif u.type_id == U.SENTRY:
                self._sentry(u, army, near, target)
            else:
                self._robo_unit(u, near, target)

    def _robo_unit(self, u: Unit, near: Units, target: Point2) -> None:
        """Immortals and colossi: shoot what is in range, otherwise move with the army."""
        ground = near.filter(lambda e: not e.is_flying)
        in_range = ground.filter(lambda e: u.target_in_range(e))
        if in_range and u.weapon_cooldown == 0:
            if u.type_id == U.IMMORTAL:
                # Armored targets first: that is what immortals are for.
                armored = in_range.filter(lambda e: e.is_armored)
                in_range = armored or in_range
            u.attack(min(in_range, key=lambda e: e.health + e.shield))
        elif ground:
            u.attack(ground.closest_to(u))
        else:
            u.attack(target)

    def _stalker(self, u: Unit, near: Units, target: Point2, rally: Point2, blink: bool) -> None:
        bot = self.bot
        if (
            blink
            and near
            and u.shield <= u.shield_max * config.STALKER_BLINK_SHIELD_FRACTION
            and u.health <= u.health_max * config.STALKER_BLINK_HP_FRACTION
            and bot.time >= self._blink_ready.get(u.tag, 0)
        ):
            away = u.position.towards(near.closest_to(u).position, -8)
            u(AbilityId.EFFECT_BLINK_STALKER, away)
            self._blink_ready[u.tag] = bot.time + config.BLINK_COOLDOWN
            return
        in_range = near.filter(lambda e: u.target_in_range(e))
        if u.weapon_cooldown == 0 and in_range:
            # Focus the weakest unit we can hit; it dies fastest and stops shooting.
            u.attack(min(in_range, key=lambda e: e.health + e.shield))
            return
        if near and u.weapon_cooldown > 0:
            closest = near.closest_to(u)
            # Step back from units that are shorter-ranged than us; otherwise hold ground.
            their_range = closest.ground_range if not u.is_flying else closest.air_range
            if their_range < u.ground_range:
                u.move(u.position.towards(closest.position, -2))
                return
        u.attack(target)

    def _sentry(self, u: Unit, army: Units, near: Units, target: Point2) -> None:
        ranged = near.filter(lambda e: max(e.ground_range, e.air_range) > 2)
        shielded = any(s.has_buff(BuffId.GUARDIANSHIELD) for s in army.of_type(U.SENTRY).closer_than(5, u))
        if ranged.amount >= 4 and u.energy >= config.GUARDIAN_SHIELD_ENERGY and not shielded:
            u(AbilityId.GUARDIANSHIELD_GUARDIANSHIELD)
            return
        fighters = army.exclude_type(U.SENTRY)
        if near and fighters:
            # Stay just behind the front line.
            front = fighters.closest_to(near.center)
            u.move(front.position.towards(near.center, -2.5))
        else:
            u.attack(target)

    def _observers(self, army: Units, target: Point2) -> None:
        obs = self.bot.units(U.OBSERVER)
        if not obs:
            return
        rally = self.rally_point()
        enat = self.bot.scouting.enemy_natural() or self.bot.scouting.enemy_main_guess
        # 1st over the army, 2nd halfway to the enemy natural (early warning), 3rd at home (cloak).
        spots = [army.center if army else target, rally.towards(enat, rally.distance_to(enat) * 0.55), rally]
        for o, spot in zip(obs, spots):
            if o.distance_to(spot) > 3:
                o.move(spot)

    # -------------------------------------------------------- worker defense --
    def _worker_defense(self, threats: Units, army: Units) -> None:
        bot = self.bot
        early = bot.time < 6 * 60
        targets = Units([], bot)
        if early and bot.townhalls:
            th = bot.townhalls
            # Probes only fight what they can beat: workers, a few lings, a zealot or two.
            # Against roaches, marines, stalkers... pulled probes just die (lost a game to that).
            close = threats.filter(lambda e: th.closest_distance_to(e) < 10 and not e.is_flying)
            probe_fight = close.of_type(WORKERS | {U.ZERGLING, U.ZEALOT, U.ADEPT})
            small = probe_fight.of_type({U.ZERGLING}).amount <= 8 and probe_fight.of_type({U.ZEALOT, U.ADEPT}).amount <= 2
            if (
                close
                and probe_fight.amount == close.amount
                and small
                and self.value(army.closer_than(15, close.center)) < self.value(close)
            ):
                targets = close
            proxies = bot.enemy_structures.filter(
                lambda s: s.type_id in PROXY_TARGETS and th.closest_distance_to(s) < 25
            )
            if proxies and not targets:
                targets = proxies
        if not targets or targets.amount > 12:
            self._release_defenders()
            return
        wanted = min(bot.workers.amount - 4, 2 * targets.amount + 2 if not targets.structure else 4 * targets.amount)
        defenders = bot.workers.tags_in(self.worker_defenders)
        if defenders.amount < wanted:
            for w in bot.workers.tags_not_in(self.worker_defenders | bot.reserved_workers).sorted_by_distance_to(targets.center):
                if defenders.amount >= wanted:
                    break
                self.worker_defenders.add(w.tag)
                bot.reserved_workers.add(w.tag)
                defenders = bot.workers.tags_in(self.worker_defenders)
        for w in defenders:
            if w.health + w.shield < 12:
                self._release(w)  # hurt probes go back to mining
                continue
            # Proxies: kill the pylon first (it unpowers cannons and gateways).
            if targets.structure:
                pylons = targets.of_type(U.PYLON)
                w.attack((pylons or targets).closest_to(w))
            else:
                w.attack(targets.closest_to(w))

    def _release(self, w: Unit) -> None:
        self.worker_defenders.discard(w.tag)
        self.bot.reserved_workers.discard(w.tag)
        w.stop()

    def _release_defenders(self) -> None:
        for tag in list(self.worker_defenders):
            w = self.bot.workers.find_by_tag(tag)
            self.worker_defenders.discard(tag)
            self.bot.reserved_workers.discard(tag)
            if w is not None:
                w.stop()

    # ----------------------------------------------------------- production --
    def desired_type(self) -> U | None:
        bot = self.bot
        mix = bot.scouting.read.response.mix
        army = self.units()
        total = army.amount + 1
        core = bool(bot.structures(U.CYBERNETICSCORE).ready)
        sentries = army.of_type(U.SENTRY).amount + bot.already_pending(U.SENTRY)
        sentry_cap = min(config.MAX_SENTRIES, 1 + int(self.army_supply() // 30))
        best, best_gap = None, -1.0
        for key, frac in mix.items():
            t = MIX_KEYS[key]
            if t != U.ZEALOT and not core:
                continue
            if t == U.SENTRY and sentries >= sentry_cap:
                continue
            have = army.of_type(t).amount + bot.already_pending(t)
            gap = frac - have / total
            if gap > best_gap:
                best, best_gap = t, gap
        # First sentry early for the hallucination scout.
        if core and sentries == 0 and bot.time > 150:
            best = U.SENTRY
        # Not enough gas: zealots keep the minerals working.
        if best in (U.STALKER, U.SENTRY) and bot.vespene < 50 and bot.minerals > 300:
            best = U.ZEALOT
        # Gas piling up: spend it on stalkers instead of zealots.
        if best == U.ZEALOT and core and bot.vespene > 400:
            best = U.STALKER
        return best

    def _affordable(self, t: U) -> bool:
        return self.bot.can_spend(t)

    async def produce(self) -> None:
        """Spend on gateway units. Also counts gateways left idle for lack of money
        (`waiting_production`): new buildings and static defense wait while that is above zero."""
        bot = self.bot
        self.waiting_production = 0
        if bot.supply_left < 2:
            return
        # Before warpgate: train from gateways.
        idle_gates = bot.structures(U.GATEWAY).ready.idle
        for i, gate in enumerate(idle_gates):
            t = self.desired_type()
            if t is None or not self._affordable(t):
                self.waiting_production = idle_gates.amount - i
                break
            gate.train(t)
        warpgates = bot.structures(U.WARPGATE).ready
        if not warpgates:
            return
        pylon = self._warp_pylon()
        if pylon is None:
            return
        abilities = await bot.get_available_abilities(warpgates)
        for wg, ab in zip(warpgates, abilities):
            t = self.desired_type()
            if t is None or WARP_ABILITY[t] not in ab or bot.supply_left < 2:
                continue
            if not self._affordable(t):
                self.waiting_production += 1
                continue
            pos = await bot.find_placement(WARP_ABILITY[t], pylon.position.random_on_distance(4), placement_step=1)
            if pos is None:
                continue
            wg.warp_in(t, pos)

    def production_starved(self) -> bool:
        """Gateways are sitting idle for lack of money: units come before more buildings.

        Seen vs CheatInsane: 5 gateways and 7 batteries at 4:00-5:00 with 2-8 army supply.
        """
        return self.waiting_production > 0 and self.bot.minerals < 400

    def _warp_pylon(self) -> Unit | None:
        """A ready pylon near the rally point, so new units join the army right away."""
        bot = self.bot
        pylons = bot.structures(U.PYLON).ready
        if not pylons:
            return None
        rally = self.rally_point()
        # Avoid warping into an ongoing fight unless that is all we have.
        safe = pylons.filter(lambda p: not self.enemy_fighters().closer_than(8, p))
        return (safe or pylons).closest_to(rally)
