"""Play Bulwark against a Terran who fights like a person: the big Marine, Marauder and Medivac push.

    python tools/bio_lab.py replays/ladder/5224847.SC2Replay --push 500 --seed 4
    BULWARK_PVT_SPLASH=0 python tools/bio_lab.py replays/ladder/5224847.SC2Replay --push 500 --seed 4     # one switch off

The built-in AI and the copies in ghost.py only attack-move. This one has Stimpack, Combat Shield and infantry upgrades,
steps between two shots, shoots Colossi and hurt units first, walks out of storms, heals with its Medivacs, sieges its
tanks, goes home when it meets twice its number and comes again. Until 2026-12-24 its push at 8:20 to 9:00 beat us in eight
of nine games (research/against-terran.md).

Workers, bases and buildings come from the replay (any game of ours against a Terran, see ghost.py). The army comes from
ARMY below (`--even`: EVEN, `--vikings`: VIKINGS), less when it has fewer workers than the replay. `--push`: the second from which on it leaves home, as soon as
its army is worth `--want` times ours. `--drops 345`: from that second on it also drops Marines into our mineral lines (bio_drops.py).
In most replays the third base is begun by 4:40, also when the push leaves at 5:00: `--bases 2` leaves it out.

Prints a line every 20 s with both armies, what the opponent does, and one RESULT line. Two clients run side by side, about
5 minutes for a game until 10:40 with three at once on 4 cores. Such games are not deterministic: watch how the push is met.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bio_drops import Dropper, OurSide  # noqa: E402
from ghost import FIGHTERS, Ghost, Player, Shared, schedule  # noqa: E402
from sc2 import maps  # noqa: E402
from sc2.data import Race  # noqa: E402
from sc2.ids.ability_id import AbilityId as A  # noqa: E402
from sc2.ids.buff_id import BuffId  # noqa: E402
from sc2.ids.effect_id import EffectId  # noqa: E402
from sc2.ids.unit_typeid import UnitTypeId as U  # noqa: E402
from sc2.ids.upgrade_id import UpgradeId as R  # noqa: E402
from sc2.main import run_game  # noqa: E402
from sc2.paths import Paths  # noqa: E402
from sc2.player import Bot  # noqa: E402
from sc2.position import Point2  # noqa: E402

KINDS = (U.MARINE, U.MARAUDER, U.MEDIVAC, U.SIEGETANK, U.VIKINGFIGHTER)
BIO = {U.MARINE, U.MARAUDER}
# Second, and how many of KINDS it has made by then: a good player who loses no SCVs.
ARMY = [(0, 0, 0, 0, 0), (110, 0, 0, 0, 0), (180, 4, 0, 0, 0), (240, 11, 0, 0, 0), (300, 20, 2, 2, 0), (360, 31, 6, 4, 1),
        (420, 44, 11, 5, 2), (480, 58, 16, 7, 3), (540, 72, 22, 8, 4), (600, 86, 28, 9, 5), (900, 156, 55, 14, 9), (1200, 226, 82, 20, 13)]
# The same resources with nearly as many Marauders as Marines: what most people make against Protoss (--even).
EVEN = [(0, 0, 0, 0, 0), (110, 0, 0, 0, 0), (180, 3, 1, 0, 0), (240, 8, 3, 0, 0), (300, 14, 8, 1, 0), (360, 18, 14, 3, 0),
        (420, 26, 20, 4, 0), (480, 34, 28, 6, 0), (540, 44, 35, 7, 0), (600, 54, 42, 8, 0), (900, 100, 80, 14, 0), (1200, 150, 125, 22, 0)]
# Again the same resources: the Starport makes Vikings once a scan has shown our Robotics Bay (--vikings).
VIKINGS = [(0, 0, 0, 0, 0, 0), (110, 0, 0, 0, 0, 0), (180, 3, 1, 0, 0, 0), (240, 8, 3, 0, 0, 0), (300, 14, 8, 1, 0, 0), (360, 18, 14, 3, 0, 0),
           (420, 24, 16, 4, 0, 2), (480, 32, 22, 4, 0, 6), (540, 40, 27, 5, 0, 8), (600, 48, 33, 6, 0, 9), (900, 92, 64, 12, 0, 14),
           (1200, 140, 103, 20, 0, 18)]
MELEE = {U.ZEALOT, U.ARCHON, U.DARKTEMPLAR}
FIRST = {U.COLOSSUS, U.HIGHTEMPLAR}
REACTION = 0.5          # seconds until it notices a storm


class Bio(Dropper, Ghost):
    push, want, table = 500.0, 0.8, ARMY

    async def on_start(self) -> None:
        await super().on_start()
        self.client.game_step = 3
        self.made = [0.0] * len(KINDS)
        self.made_at = 0.0
        self.doing = "home"
        self.crews: dict[int, set[int]] = {}
        self.researched: set[R] = set()
        self.storms_seen: dict[Point2, float] = {}
        self.events: list[dict] = []
        self.ready_to_drop()

    def note(self, what: str, **more) -> None:
        self.events.append({"t": round(self.time), "what": what, **more})
        print("PERSON", json.dumps(self.events[-1]), flush=True)

    async def on_step(self, iteration: int) -> None:
        await super().on_step(iteration)
        if iteration % 8 == 0 and self.townhalls:
            await self.build_army()
            self.research()

    async def build_army(self) -> None:
        share = min(1.0, self.workers.amount / max(self.replay_workers, 13))
        home = self.townhalls.closest_to(self.start_location).position.towards(self.game_info.map_center, 6)
        times, new = [r[0] for r in self.table], []
        for i, kind in enumerate(KINDS):
            if i + 1 >= len(self.table[0]):
                break
            now, before = (np.interp(t, times, [r[i + 1] for r in self.table]) for t in (self.time, self.made_at))
            self.made[i] += (now - before) * share * self.strength
            n = int(self.made[i])
            if n and self.supply() < 190:
                self.made[i] -= n
                new.append([kind, n, home, self.player_id])
        self.made_at = self.time
        if new:
            await self.client.debug_create_unit(new)

    def research(self) -> None:
        """Real upgrades: three SCVs on each refinery, two tech labs, an Engineering Bay."""
        for r in self.gas_buildings.ready.take(3):
            crew = self.crews.setdefault(r.tag, set())
            crew &= self.workers.tags
            for w in self.workers.tags_not_in(set().union(*self.crews.values())).sorted_by_distance_to(r).take(3 - len(crew)):
                crew.add(w.tag)
                w.gather(r)
            for w in self.workers.tags_in(crew).idle:
                w.gather(r)
        for depot in self.structures(U.SUPPLYDEPOT).ready:
            depot(A.MORPH_SUPPLYDEPOT_LOWER)            # raised ones locked its own army in
        barracks = self.structures(U.BARRACKS).ready.idle.filter(lambda b: not b.has_add_on)
        if self.time > 150 and self.structures(U.BARRACKSTECHLAB).amount < 2 and barracks and self.can_afford(U.BARRACKSTECHLAB):
            barracks.first.build(U.BARRACKSTECHLAB)
        for where, upgrades in ((U.BARRACKSTECHLAB, (R.STIMPACK, R.SHIELDWALL, R.PUNISHERGRENADES)),
                                (U.ENGINEERINGBAY, (R.TERRANINFANTRYWEAPONSLEVEL1, R.TERRANINFANTRYARMORSLEVEL1))):
            for building in self.structures(where).ready.idle:
                up = next((up for up in upgrades if up not in self.researched and self.can_afford(up)), None)
                if up is not None and building.research(up):
                    self.researched.add(up)
                    self.note("research " + up.name)

    # ------------------------------------------------------------- the army --
    def army(self):
        """Without those who fly to a drop."""
        return super().army().tags_not_in(self.dropping())

    def value(self, units) -> float:
        return sum(self.worth(U.SIEGETANK if u.type_id == U.SIEGETANKSIEGED else u.type_id) for u in units)

    def fight(self, iteration: int) -> None:
        self.drops(self.army(), iteration)
        army = self.army()
        if not army:
            return
        body = self.body(army)
        if self.doing == "home":
            near = [p for p in Shared.our_units if self.structures and self.structures.closest_distance_to(p) < 16]
            if len(near) >= 3:
                self.go(army, Point2((sum(p.x for p in near) / len(near), sum(p.y for p in near) / len(near))), iteration)
                return
            if self.time < self.push or self.value(army) <= self.want * max(Shared.our_value, 1):
                for u in army.idle.further_than(9, self.front()):
                    u.attack(self.front())
                return
            self.doing = "push"
            self.waves += 1
            self.note("push leaves home", value=round(self.value(army)), ours=round(Shared.our_value),
                      units=dict(Counter(u.type_id.name for u in army)))
        if self.doing == "push":
            here = self.value(army.closer_than(16, body))
            against = sum(v for p, v in Watched.army_now if p.distance_to(body) < 20)
            if against <= 800 or here >= 0.5 * against:
                halls = Watched.halls or [self.enemy_start_locations[0]]
                self.go(army, min(halls, key=lambda h: h.distance_to(self.start_location)), iteration, body)
                return
            self.doing, self.left_at = "back", self.time
            self.note("push goes home", here=round(here), against=round(against))
        for u in army:
            if u.type_id == U.SIEGETANKSIEGED:
                u(A.UNSIEGE_UNSIEGE)
            elif u.distance_to(self.front()) > 10 and (u.is_idle or iteration % 6 == 0):
                u.move(self.front())
        if self.time - self.left_at > 25:
            self.doing, self.push = "home", self.time + 30

    def body(self, army) -> Point2:
        """The middle of the biggest group. Reinforcements are strung out behind it."""
        bio = army.of_type(BIO)
        if bio.amount <= 6:
            return (bio or army).center
        middle = max(bio.random_group_of(min(12, bio.amount)), key=lambda u: bio.closer_than(10, u).amount)
        return bio.closer_than(10, middle).center

    def storms(self) -> list[Point2]:
        """Storms a person has noticed by now."""
        here = [p for e in self.state.effects if e.id == EffectId.PSISTORMPERSISTENT for p in e.positions]
        self.storms_seen = {p: self.storms_seen.get(p, self.time) for p in here}
        return [p for p, seen in self.storms_seen.items() if self.time - seen >= REACTION]

    def go(self, army, target: Point2, iteration: int, body: Point2 | None = None) -> None:
        storms = self.storms()
        foes = self.enemy_units.filter(lambda e: e.can_be_attacked and not e.is_hallucination
                                       and e.type_id not in (U.OBSERVER, U.PROBE, U.INTERCEPTOR))
        gathered = body is None or army.closer_than(12, body).amount > 0.65 * army.amount
        bio = army.of_type(BIO)
        for u in army:
            storm = next((p for p in storms if u.distance_to(p) < 2.2), None)
            if storm is not None and u.type_id != U.SIEGETANKSIEGED:
                u.move(storm.towards(u.position, 4) if u.distance_to(storm) > 0.1 else u.position.towards(self.start_location, 3))
            elif u.type_id == U.MEDIVAC:
                if iteration % 3 == 0:
                    self.heal(u, bio, body)
            elif u.type_id == U.VIKINGFIGHTER:
                self.snipe(u, foes, body or (bio.center if bio else u.position))
            elif u.type_id == U.SIEGETANKSIEGED:
                if not foes.not_flying.closer_than(14, u):
                    u(A.UNSIEGE_UNSIEGE)
            elif u.type_id == U.SIEGETANK and foes.not_flying.closer_than(12.5, u):
                u(A.SIEGEMODE_SIEGEMODE)
            elif u.type_id in BIO and (close := foes.closer_than(14, u).filter(lambda e: u.type_id == U.MARINE or not e.is_flying)):
                self.shoot(u, close)
            elif near := self.enemy_units(U.PROBE).closer_than(8, u):
                u.attack(near.closest_to(u))
            elif not gathered and u.distance_to(target) < body.distance_to(target) - 3:
                u.move(body)
            elif u.is_idle or iteration % 8 == 0:
                u.attack(target)

    def snipe(self, viking, foes, body: Point2) -> None:
        """Above its own army, shoots Colossi from as far as it can (range 9), and steps back from Stalkers while it reloads."""
        reach = 10.0 + viking.radius
        colossi = foes.of_type(U.COLOSSUS)
        goal = colossi.closest_to(viking) if colossi else None
        hunters = foes.filter(lambda e: e.can_attack_air and e.distance_to(viking) < e.air_range + e.radius + viking.radius + 1.0)
        if goal is not None and viking.distance_to(goal) <= reach and viking.weapon_cooldown <= 2:
            viking.attack(goal)
        elif hunters:
            viking.move(viking.position.towards(hunters.closest_to(viking).position, -3))
        elif goal is not None and viking.distance_to(goal) > reach - 0.5 and goal.distance_to(body) < 17:
            viking.move(viking.position.towards(goal.position, 1.5))
        elif viking.distance_to(body) > 3 and (goal is None or viking.weapon_cooldown <= 2):
            viking.move(body.towards(self.start_location, 2))

    def heal(self, medivac, bio, body: Point2 | None) -> None:
        hurt = bio.closer_than(14, medivac).filter(lambda b: b.health_percentage < 1)
        if hurt and medivac.energy > 5:
            if not medivac.is_using_ability(A.MEDIVACHEAL_HEAL):
                medivac(A.MEDIVACHEAL_HEAL, hurt.closest_to(medivac))
        elif bio and medivac.distance_to(body or bio.center) > 4:
            medivac.move(body or bio.center)

    def shoot(self, u, close) -> None:
        """Stimpack, shoot, and a step between two shots: away from Zealots, towards what is hardly in reach."""
        reach = 5.0 if u.type_id == U.MARINE else 6.0
        gap = lambda e: u.distance_to(e) - u.radius - e.radius
        goal = close.closest_to(u)
        colossi = close(U.COLOSSUS).closer_than(10, u)
        if u.type_id == U.MARAUDER and colossi:
            goal = colossi.closest_to(u)
        stimmed = u.has_buff(BuffId.STIMPACK) or u.has_buff(BuffId.STIMPACKMARAUDER)
        if (R.STIMPACK in self.state.upgrades and not stimmed and gap(goal) < reach + 1.5
                and u.health >= (32 if u.type_id == U.MARINE else 70)):
            u(A.EFFECT_STIM_MARINE if u.type_id == U.MARINE else A.EFFECT_STIM_MARAUDER)
        elif u.weapon_cooldown > 2.4:
            melee = close.of_type(MELEE).closer_than(5, u)
            if melee:
                u.move(u.position.towards(melee.closest_to(u).position, -3))
            elif gap(goal) > reach - 1.0:
                u.move(u.position.towards(goal.position, 1.5))
        else:
            inside = [e for e in close if gap(e) <= reach]
            u.attack(min(inside, key=lambda e: self.time_to_kill(u, e)) if inside else goal)

    @staticmethod
    def time_to_kill(u, e) -> float:
        bonus = 2.0 if u.type_id == U.MARAUDER and e.is_armored else 1.0
        return (e.health + e.shield) / bonus / (4.0 if e.type_id in FIRST else 1.0)


class Watched(Player):
    """Our bot, and what the opponent may know about it."""
    halls: list[Point2] = []
    army_now: list[tuple[Point2, float]] = []
    opponent: Bio
    say = 240.0
    probe_tags: set[int] = set()       # those in an assimilator are not in the list for a moment

    async def on_step(self, iteration: int) -> None:
        await super().on_step(iteration)
        army = self.army.units()
        cost = {t: self.calculate_unit_value(t) for t in {u.type_id for u in army}}
        Watched.halls = [h.position for h in self.townhalls]
        Watched.army_now = [(u.position, cost[u.type_id].minerals + cost[u.type_id].vespene) for u in army]
        OurSide.halls, OurSide.army, OurSide.probes = Watched.halls, Watched.army_now, [w.position for w in self.workers]
        OurSide.dead_probes += len(self.probe_tags & self.state.dead_units)
        self.probe_tags = self.workers.tags | self.probe_tags - self.state.dead_units
        OurSide.look(self.time, self.enemy_units(U.MEDIVAC))
        if self.time < self.say or not self.opponent.units:
            return
        self.say = self.time + 20
        theirs = self.opponent.army()
        print("LINE", json.dumps({
            "t": round(self.time), "army": round(Shared.our_value), "theirs": round(self.opponent.value(theirs)), **self.trade(),
            "probes": self.workers.amount, "dead_probes": OurSide.dead_probes, "bases": self.townhalls.ready.amount,
            "bank": [self.minerals, self.vespene],
            "our_units": dict(Counter(u.name.lower() for u in army).most_common(8)),
            "their_units": dict(Counter(u.name.lower() for u in theirs).most_common(6))}), flush=True)

    def trade(self) -> dict:
        sc = self.state.score
        return {"killed": round(sc.killed_minerals_army + sc.killed_vespene_army),
                "lost": round(sc.lost_minerals_army + sc.lost_vespene_army)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("replay", type=Path, help="a game of ours against a Terran: its economy and buildings are copied")
    ap.add_argument("--map", help="map file name, if it differs from the replay's title")
    ap.add_argument("--push", type=float, default=Bio.push, help="leaves home from this second on")
    ap.add_argument("--want", type=float, default=Bio.want, help="...once its army is worth this share of ours")
    ap.add_argument("--strength", type=float, default=1.0, help="this many times the army in ARMY")
    ap.add_argument("--even", action="store_true", help="nearly as many Marauders as Marines, not mostly Marines")
    ap.add_argument("--vikings", action="store_true", help="like --even, but the Starport makes Vikings against our Colossi")
    ap.add_argument("--drops", type=float, help="from this second on it flies two Medivacs at a time into our mineral lines")
    ap.add_argument("--bases", type=int, help="no more than this many: 2 for an attack that has nothing behind it")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--time-limit", type=int, default=640, help="game seconds")
    ap.add_argument("--debug", action="store_true", help="show the bot's own log")
    ap.add_argument("--save-replay", default=None)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO if args.debug else logging.WARNING, format="%(message)s")
    title, race, Ghost.start_them, rows = schedule(args.replay)
    if race != "Terran":
        ap.error(f"{args.replay.name} is a game against a {race}")
    halls = [r for r in rows if r[1] == "CommandCenter"]
    Ghost.rows = [r for r in rows if r[1] not in FIGHTERS and r[1][0] != "-" and r not in halls[args.bases or 99:]]
    map_name = args.map or next(p.stem for p in Paths.MAPS.rglob("*.SC2Map") if p.stem.startswith(title.replace(" ", "")))
    Player.limit, Ghost.strength, Bio.push, Bio.want = args.time_limit, args.strength, args.push, args.want
    Bio.table, Bio.first_drop = VIKINGS if args.vikings else EVEN if args.even else ARMY, args.drops
    opponent, player = Bio(), Watched()
    Watched.opponent = opponent
    try:
        run_game(maps.get(map_name), [Bot(Race.Protoss, player), Bot(Race.Terran, opponent)], realtime=False,
                 random_seed=args.seed, game_time_limit=args.time_limit + 20, save_replay_as=args.save_replay)
    except AssertionError:
        pass  # python-sc2 sometimes has no result for the side that stayed when the other one left at the time limit
    print("RESULT " + json.dumps({
        "push": args.push, "map": map_name, "seed": args.seed, "strength": args.strength, "time": round(player.time),
        "army": round(Shared.our_value), "theirs": round(opponent.value(opponent.army())), **player.trade(),
        "probes": player.workers.amount, "dead_probes": OurSide.dead_probes, "drops": opponent.sent, "bases": player.townhalls.amount,
        "waves": opponent.waves, "errors": player.errors}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
