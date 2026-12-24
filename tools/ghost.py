"""Play Bulwark against the army and economy of a real ladder opponent, copied from a replay.

    python tools/ghost.py replays/ladder/5227404.SC2Replay --seed 1
    BULWARK_LEAD=0 python tools/ghost.py replays/ladder/5227404.SC2Replay --seed 1     # the same with the switch off
    python tools/ghost.py replays/5224000.SC2Replay --copy Atlas     # from a game of two other bots

The built-in AI does not play like the bots that beat us: this gives the real unit mix, growth and bases of one of them.
The "ghost" gets every building, worker and unit at the time and place the opponent had it. It is a stand-in, not
the opponent: its units only attack-move (no micro, no spells, no upgrades), so compare two versions of our bot
with it, don't read a win as "we would have won". Only Tempests are played the way ArgoBot does it: from three on they fly
to our closest base and shoot from where our units don't reach them.

- Killing its workers hurts: units appear in proportion to the workers it still has, compared with the replay.
- It never goes above 200 supply. It defends together, wherever we attack a base.
- It attacks when its army is worth ATTACK_RATIO times ours, or when it is full. Waiting is punished, like on the ladder.

Prints one JSON line. Two game clients run side by side: at most 2 or 3 of these at once on 4 cores.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from duelist import FLYERS, Duelist  # noqa: E402
from replay_stats import mpyq, versions  # noqa: E402
from sc2 import maps  # noqa: E402
from sc2.bot_ai import BotAI  # noqa: E402
from sc2.data import Race, Result  # noqa: E402
from sc2.ids.unit_typeid import UnitTypeId as U  # noqa: E402
from sc2.main import run_game  # noqa: E402
from sc2.paths import Paths  # noqa: E402
from sc2.player import Bot  # noqa: E402
from sc2.position import Point2  # noqa: E402
from sc2.units import Units  # noqa: E402

from bot.main import BulwarkBot  # noqa: E402

WORKERS = {"Probe": "Protoss", "SCV": "Terran", "Drone": "Zerg"}
HALLS = {U.NEXUS, U.COMMANDCENTER, U.HATCHERY}
FIGHTERS = {
    "Marine", "Marauder", "Reaper", "Ghost", "Hellion", "HellionTank", "WidowMine", "Cyclone", "SiegeTank", "Thor",
    "VikingFighter", "Medivac", "Liberator", "Raven", "Banshee", "Battlecruiser",
    "Zergling", "Baneling", "Roach", "Ravager", "Hydralisk", "LurkerMP", "Infestor", "SwarmHostMP", "Ultralisk",
    "Mutalisk", "Corruptor", "BroodLord", "Viper", "Queen",
    "Zealot", "Stalker", "Sentry", "Adept", "HighTemplar", "DarkTemplar", "Archon", "Immortal", "Colossus", "Disruptor",
    "Phoenix", "VoidRay", "Oracle", "Tempest", "Carrier", "Mothership",
}
BUILDINGS = {
    "Nexus", "Pylon", "Gateway", "CyberneticsCore", "Forge", "PhotonCannon", "ShieldBattery", "RoboticsFacility",
    "TwilightCouncil", "Stargate", "TemplarArchive", "RoboticsBay", "FleetBeacon", "DarkShrine", "Assimilator",
    "CommandCenter", "SupplyDepot", "Barracks", "Factory", "Starport", "EngineeringBay", "Bunker", "MissileTurret",
    "Armory", "FusionCore", "GhostAcademy", "Refinery",
    "Hatchery", "SpawningPool", "RoachWarren", "HydraliskDen", "BanelingNest", "EvolutionChamber", "SpineCrawler",
    "SporeCrawler", "Spire", "InfestationPit", "Extractor", "LurkerDenMP", "UltraliskCavern",
}
SEEN_EARLY = {"Gateway", "Barracks", "Assimilator", "Refinery", "Extractor", "Nexus", "CommandCenter", "Hatchery"}
ATTACK_RATIO = 1.15
STEP = 8


def schedule(path: Path, name: str = "Bulwark", copy: str = "") -> tuple[str, str, Point2, list[tuple[float, str, float, float]]]:
    """(map title, race, their start, (time, type, x, y) of everything the opponent of `name` ever had), or the player `copy`."""
    archive = mpyq.MPQArchive(str(path))
    header = versions.latest().decode_replay_header(archive.header["user_data_header"]["content"])
    protocol = versions.build(header["m_version"]["m_baseBuild"])
    details = protocol.decode_replay_details(archive.read_file("replay.details"))
    names = [p["m_name"].decode() for p in details["m_playerList"]]
    them = 1 if name.lower() in names[1].lower() else 2
    if copy:
        them = next(i for i, n in enumerate(names, 1) if copy.lower() in n.lower())
    rows, building, alive = [], {}, {}
    for e in protocol.decode_replay_tracker_events(archive.read_file("replay.tracker.events")):
        kind, t = e["_event"].rsplit(".", 1)[-1], e["_gameloop"] / 22.4
        key = (e.get("m_unitTagIndex"), e.get("m_unitTagRecycle"))
        if kind == "SUnitDoneEvent" and key in building:
            begun, row = building.pop(key)
            # The first gateway or barracks, gas and new base stand from the moment they were begun: in an empty main our
            # scout read a proxy at 1:17 to 1:37, and we opened with three gateways on one base. All others appear when they
            # were finished, because the scout works out from the progress when a building was begun.
            first = row[0] in SEEN_EARLY and not any(r[1] == row[0] and r[0] > 0 for r in rows)
            rows.append((begun if first else t, *row))
        elif kind == "SUnitDiedEvent" and key in alive:
            rows.append((t, "-" + alive.pop(key), float(e["m_x"]), float(e["m_y"])))
        elif kind == "SUnitTypeChangeEvent" and key in alive and e["m_unitTypeName"].decode() in FIGHTERS:
            alive[key] = e["m_unitTypeName"].decode()
        elif kind in ("SUnitBornEvent", "SUnitInitEvent") and e["m_controlPlayerId"] == them:
            row = (e["m_unitTypeName"].decode(), float(e["m_x"]), float(e["m_y"]))
            if row[0] not in FIGHTERS | BUILDINGS | set(WORKERS):
                continue
            if row[0] in FIGHTERS:
                alive[key] = row[0]
            if kind == "SUnitInitEvent":
                building[key] = t, row
                continue
            if row[0] == "Archon":      # the two templar it was made of are gone
                for i in [i for i, r in enumerate(rows) if r[1] in ("HighTemplar", "DarkTemplar")][-2:][::-1]:
                    del rows[i]
            rows.append((t, *row))
    rows.sort()
    start = next(Point2((x, y)) for t, kind, x, y in rows if t == 0 and kind[0] != "-" and U[kind.upper()] in HALLS)
    race = next(WORKERS[kind] for _, kind, _, _ in rows if kind in WORKERS)
    return details["m_title"].decode(), race, start, rows


class Shared:
    our_value = 0.0
    our_units: list[Point2] = []
    our_bases: list[Point2] = []
    gone: list[int] = []       # units it lost like in the replay: we saw them die there


class Ghost(BotAI):
    rows: list = []
    strength = 1.0
    mirror_losses = False
    start_them: Point2

    async def on_start(self) -> None:
        self.client.game_step = STEP
        self.credit = self.credit_workers = 0.0      # below 1: a unit the replay had, but the ghost can't afford
        self.owed = self.paid = 0.0          # army value the opponent had lost by now, and what this copy has lost
        self.removed: set[int] = set()
        self.attacking = False
        self.waves = 0
        self.replay_workers = 0
        self.duelist = Duelist(self)
        self.i = 0
        mine, center = self.start_location, self.game_info.map_center
        # The maps are symmetric: if we start on the other side, turn or flip everything.
        turns = [lambda p: p,
                 lambda p: Point2((2 * center.x - p.x, 2 * center.y - p.y)),
                 lambda p: Point2((2 * center.x - p.x, p.y)),
                 lambda p: Point2((p.x, 2 * center.y - p.y))]
        self.turn = min(turns, key=lambda f: f(self.start_them).distance_to(mine))
        self.off = self.turn(self.start_them).distance_to(mine)

    def supply(self) -> float:
        return sum(self.calculate_supply_cost(u.type_id) for u in self.units)

    async def on_step(self, iteration: int) -> None:
        spawn: Counter = Counter()
        workers = self.workers
        share = min(1.0, workers.amount / self.replay_workers) if self.replay_workers > 12 else 1.0
        if not self.townhalls:
            share = 0.0
        while self.i < len(self.rows) and self.rows[self.i][0] <= self.time:
            t, kind, x, y = self.rows[self.i]
            self.i += 1
            if t == 0:
                self.replay_workers += kind in WORKERS
                continue
            if kind[0] == "-":
                self.owed += self.strength * self.worth(U[kind[1:].upper()])
                if self.mirror_losses:
                    await self.lose(U[kind[1:].upper()])
                continue
            where = self.turn(Point2((x, y)))
            if kind in WORKERS:
                self.replay_workers += 1
                self.credit_workers += share
                if self.credit_workers < 1 or not self.townhalls or workers.amount >= 80:
                    continue
                self.credit_workers -= 1
            elif kind in FIGHTERS:
                self.credit += share * self.strength
                n = int(self.credit)
                self.credit -= n
                if not n or self.supply() >= 198:
                    continue
                if where.distance_to(self.start_location) > where.distance_to(self.enemy_start_locations[0]):
                    where = self.front()     # warped in close to us
            elif share < 0.5 or self.enemy_units.closer_than(12, where).amount > 3:
                continue                     # no rebuilding in the middle of a lost game
            spawn[(U[kind.upper()], where)] += n if kind in FIGHTERS else 1
        if spawn:
            await self.client.debug_create_unit([[t, n, p, self.player_id] for (t, p), n in spawn.items()])
        if iteration % 6 == 0:
            for w in workers.idle:
                hall = self.townhalls.closest_to(w) if self.townhalls else None
                field = self.mineral_field.closer_than(10, hall) if hall else None
                if field:
                    w.gather(field.closest_to(w))
        self.fight(iteration)

    async def on_unit_destroyed(self, tag: int) -> None:
        u = self._all_units_previous_map.get(tag)
        if u is not None and u.is_mine and u.name in FIGHTERS and tag not in self.removed:
            self.paid += self.worth(u.type_id)

    def worth(self, kind: U) -> float:
        cost = self.calculate_unit_value(kind)
        return cost.minerals + cost.vespene

    async def lose(self, kind: U) -> None:
        """Lose what the opponent had lost by now and we did not kill, the same type and those far from home first."""
        for u in sorted(self.army().tags_not_in(self.removed),
                        key=lambda u: (u.type_id is not kind, -u.distance_to(self.start_location))):
            if self.worth(u.type_id) > self.owed - self.paid:
                continue
            self.paid += self.worth(u.type_id)
            self.removed.add(u.tag)
            Shared.gone.append(u.tag)
            await self.client.debug_kill_unit(u)

    def army(self):
        return self.units.exclude_type({U.PROBE, U.SCV, U.DRONE, U.OVERLORD, U.LARVA, U.EGG, U.MULE, U.BROODLING, U.INTERCEPTOR})

    def front(self) -> Point2:
        if not self.townhalls:
            return self.start_location
        us = self.enemy_start_locations[0]
        return self.townhalls.closest_to(us).position.towards(us, 6)

    def fight(self, iteration: int) -> None:
        flyers = self.units.of_type(FLYERS)
        if flyers.amount < 3 or not Shared.our_bases:
            flyers = Units([], self)
        if flyers:
            self.duelist.fly(flyers, flyers.center.closest(Shared.our_bases), self.start_location)
        if iteration % 3:
            return
        army = self.army().tags_not_in(flyers.tags)
        if not army:
            return
        value = sum(c.minerals + c.vespene for c in (self.calculate_unit_value(u.type_id) for u in army + flyers))
        near = [p for p in Shared.our_units if self.structures and self.structures.closest_distance_to(p) < 16]
        target = None
        if len(near) >= 3:
            n = len(near)
            middle = Point2((sum(p.x for p in near) / n, sum(p.y for p in near) / n))
            target = min(near, key=lambda p: p.distance_to(middle))
        elif self.attacking or (self.time > 360 and (value > ATTACK_RATIO * Shared.our_value or self.supply() >= 195)):
            if not self.attacking:
                self.waves += 1
            self.attacking = value > 0.6 * Shared.our_value
            target = self.enemy_structures.closest_to(army.center).position if self.enemy_structures else self.enemy_start_locations[0]
        for u in army:
            if target is not None:
                if u.is_idle or iteration % 15 == 0:
                    u.attack(target)
            elif u.is_idle and u.distance_to(self.front()) > 9:
                u.attack(self.front())


class Player(BulwarkBot):
    limit = 1200.0
    result = None

    async def on_end(self, game_result: Result) -> None:
        self.result = game_result
        await super().on_end(game_result)

    async def on_step(self, iteration: int) -> None:
        if self.time >= self.limit:
            await self.client.leave()
            return
        while Shared.gone:
            self.scouting.on_unit_destroyed(Shared.gone.pop())
        await super().on_step(iteration)
        army = self.army.units()
        Shared.our_value = sum(c.minerals + c.vespene for c in (self.calculate_unit_value(u.type_id) for u in army))
        Shared.our_units = [u.position for u in army]
        Shared.our_bases = [h.position for h in self.townhalls]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("replay", type=Path)
    ap.add_argument("--copy", default="", help="name of the player to copy, for a game we did not play in")
    ap.add_argument("--map", help="map file name, if it differs from the replay's title")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--time-limit", type=int, default=1200, help="game seconds")
    ap.add_argument("--strength", type=float, default=1.0,
                    help="this many army units for each one the opponent made, to make up for micro and upgrades")
    ap.add_argument("--mirror-losses", action="store_true",
                    help="it also loses what the opponent had lost by then and we did not kill: a copy that never attacked "
                         "us like the opponent did still has all those units, and is stronger than the real one was")
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--save-replay", default=None)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO if args.debug else logging.WARNING, format="%(message)s")
    title, race, Ghost.start_them, Ghost.rows = schedule(args.replay, copy=args.copy)
    map_name = args.map or next(p.stem for p in Paths.MAPS.rglob("*.SC2Map") if p.stem.startswith(title.replace(" ", "")))
    Player.limit, Ghost.strength, Ghost.mirror_losses = args.time_limit, args.strength, args.mirror_losses
    ghost, player = Ghost(), Player()
    trace = []
    step = ghost.on_step

    async def traced(iteration: int) -> None:
        await step(iteration)
        if not trace or ghost.time - trace[-1]["t"] >= 30:
            theirs = sum(c.minerals + c.vespene for c in (ghost.calculate_unit_value(u.type_id) for u in ghost.army()))
            trace.append({"t": round(ghost.time), "ours": round(Shared.our_value), "theirs": round(theirs),
                          "workers": ghost.workers.amount, "halls": ghost.townhalls.amount})
    ghost.on_step = traced
    try:
        run_game(maps.get(map_name), [Bot(Race.Protoss, player), Bot(Race[race], ghost)], realtime=False,
                 random_seed=args.seed, game_time_limit=args.time_limit + 20, save_replay_as=args.save_replay)
    except AssertionError:
        pass  # python-sc2 sometimes has no result for the side that stayed when the other one left at the time limit
    late = player.time >= args.time_limit - 5
    sc = player.state.score
    print("RESULT " + json.dumps({
        "ghost": args.replay.stem, "map": title, "race": race, "seed": args.seed,
        "strength": args.strength,
        "result": "Undecided" if late else {Result.Victory: "Win", Result.Defeat: "Loss"}.get(player.result, str(player.result)),
        "time": round(player.time), "killed": round(sc.killed_value_units + sc.killed_value_structures),
        "lost": round(sc.lost_minerals_army + sc.lost_vespene_army + sc.lost_minerals_economy + sc.lost_vespene_economy),
        "waves": ghost.waves, "off": round(ghost.off, 1), "errors": player.errors, "strikes": player.army.strike.history, "trace": trace}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
