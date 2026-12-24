"""Practice against the attacks that beat us on the ladder.

    python tools/attack_lab.py --list
    python tools/attack_lab.py --attacks Seraph Neonka --seeds 1 2 --parallel 3 --out replays/attacks.jsonl
    python tools/attack_lab.py --attacks all --bot-dir /path/to/another/checkout --out replays/old.jsonl
    python tools/attack_lab.py --summary replays/old.jsonl replays/new.jsonl

The built-in AI never beats us, so it can't show whether a change holds an attack that did. tools/ladder_attacks.json
has what each opponent had in 21 ladder games we lost: every army unit with the second it was finished, the buildings
with their places, and when both armies fought. Here the opponent gets the same units and buildings at the same
seconds, for free, and sends them at us while the real one was fighting. In between they wait at home.

It is a copy, not the real bot. Units attack-move, use Stim and siege their tanks, and that is all; real ones pull back
hurt units, drop and flank. More units make up for that: `--ratio 1.25` (the default) sends so many that their largest
attack before 9:20 has 1.25 times the resources that our army usually costs by then. In the real games it had 0.4 to 1.0
times as much: we lost to armies no bigger than the one we usually have. `--strength 1.6` sends 1.6 units per real unit instead.
Units from before 4:00 come one for one unless the first attack is an early one: twice the zerglings of a normal opening
are a flood to our scout.
They don't react to us either: their units keep coming even if we win, so look at what is left of us, not at who wins.

--bot-dir runs the Bulwark code of another folder. Copy a version to its own folder before a long batch.
Each game runs two game clients: 3 games at once is the most for 4 cores and 16 GB.
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
import random
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tools" / "ladder_attacks.json"
UPGRADES_AT = {"Speedling-Flood-V0": 210, "Speedling-Flood-V0-2": 210}   # first level of everything, else at 6:00
SKIP = {"HighTemplar", "Disruptor", "Observer", "WarpPrism"}              # no use without orders the copy can't give
BASES = {"Hatchery", "Nexus", "CommandCenter"}
GAS = {"Extractor", "Assimilator", "Refinery"}
WORKERS_BUILD = GAS | {"Gateway", "Barracks", "SpawningPool"}             # those started before 3:20
OPENING, EARLY_ATTACK = 240, 330                                         # seconds; see "one for one" above
SPEED = 3.15                                                             # of most ground units
# What the bot has spent on army units by then, in minerals and gas: 12 quiet games against the built-in AI, 2026-12-24.
OUR_ARMY = [(180, 220), (240, 940), (300, 2120), (360, 3140), (420, 4530), (480, 6620), (540, 8750), (600, 11380)]
COST = {
    "Marine": 50, "Marauder": 125, "Reaper": 100, "Ghost": 275, "Hellion": 100, "HellionTank": 100, "WidowMine": 100,
    "SiegeTank": 275, "Cyclone": 200, "Thor": 500, "VikingFighter": 225, "Medivac": 200, "Liberator": 275, "Banshee": 250,
    "Raven": 250, "Battlecruiser": 700,
    "Zealot": 100, "Stalker": 175, "Sentry": 150, "Adept": 125, "DarkTemplar": 250, "Archon": 400, "Immortal": 375,
    "Colossus": 500, "Phoenix": 250, "VoidRay": 400, "Oracle": 300, "Tempest": 425, "Carrier": 600,
    "Zergling": 25, "Baneling": 75, "Roach": 100, "Ravager": 200, "Hydralisk": 150, "LurkerMP": 300, "Mutalisk": 200,
    "Corruptor": 250, "Infestor": 250, "SwarmHostMP": 175, "Queen": 150, "Ultralisk": 475, "BroodLord": 550, "Viper": 300,
}


def attacks() -> dict[str, dict]:
    return {a["name"]: a for a in json.loads(DATA.read_text())}


def strength_for(spec: dict, ratio: float) -> float:
    """Units per real unit so that their largest attack until 9:20 has `ratio` times the resources of our usual army."""
    most = 0.0
    starts = [start for start, _ in spec["fights"] if start <= 560] or [spec["fights"][0][0]]
    for start in starts:
        sent = sum(COST.get(unit, 0) for t, unit in spec["units"] if t <= start)
        most = max(most, sent / float(np.interp(start, *zip(*OUR_ARMY))))
    return round(ratio / most, 2)


# ------------------------------------------------------------------ one game --
def play(name: str, seed: int, limit: int, strength: float, bot_dir: str, env: dict[str, str]) -> dict:
    os.environ.update(env)
    sys.path.insert(0, bot_dir)
    from sc2 import maps
    from sc2.bot_ai import BotAI
    from sc2.data import Race
    from sc2.ids.ability_id import AbilityId
    from sc2.ids.buff_id import BuffId
    from sc2.ids.unit_typeid import UnitTypeId as U
    from sc2.main import run_game
    from sc2.player import Bot
    from sc2.position import Point2

    from bot.main import BulwarkBot

    spec = attacks()[name]
    shared = {"theirs": 0.0, "sent": 0.0, "done": False}

    class Copy(BotAI):
        async def on_start(self) -> None:
            self.client.game_step = 8
            self.to_come = [(t, u) for t, u in spec["units"] if u not in SKIP]
            self.owed = 0.0
            self.upgraded = 0
            self.sent: set[int] = set()
            self.travel = 45.0
            w, h = self.game_info.map_size
            turns = [lambda x, y: (x, y), lambda x, y: (w - x, h - y), lambda x, y: (x, h - y), lambda x, y: (w - x, y)]
            here, there = self.start_location, self.enemy_start_locations[0]
            # The replay's coordinates, turned to the corner we got this time.
            turn = min(turns, key=lambda f: here.distance_to(Point2(f(*spec["their_start"])))
                       + there.distance_to(Point2(f(*spec["our_start"]))))
            # Our scout reads the opening from what stands when and how far along it is. So workers build the first ones, at
            # the real time. Everything else appears finished when the real one was done, and bases when they were started,
            # because the scout counts unfinished ones too. Mining alone pays for it. Don't use debug_all_resources: it gives
            # 5,000 of each to both players.
            buildings = [(t, b, Point2(turn(x, y))) for t, b, x, y in spec["buildings"]]
            self.early = [j for j in buildings if j[1] in WORKERS_BUILD and j[0] < 200]
            self.to_build = [(t if b in BASES else t + self.seconds(b), b, spot)
                             for t, b, spot in buildings if (t, b, spot) not in self.early]
            self.builders: dict[Point2, int] = {}
            self.claimed: set[int] = set()
            if spec["race"] == "Terran":     # no barracks without one
                spot = await self.find_placement(U.SUPPLYDEPOT, near=here.towards(self.game_info.map_center, -6))
                await self.client.debug_create_unit([[U.SUPPLYDEPOT, 1, spot or here, self.player_id]])
            for worker in self.workers:
                worker.gather(self.mineral_field.closest_to(worker))

        async def on_step(self, iteration: int) -> None:
            if shared["done"] or not self.structures:
                await leave_quietly(self.client)
                return
            now = self.time
            if self.upgraded < (now > UPGRADES_AT.get(name, 360)) + (now > 600):
                self.upgraded += 1
                await self.client.debug_upgrade()
            await self.arrive(now)
            army = self.units.filter(lambda u: not u.is_structure and u.type_id not in (U.SCV, U.PROBE, U.DRONE, U.OVERLORD, U.LARVA, U.MULE))
            shared["theirs"] = sum(self.worth(u.type_id) for u in army)
            if iteration % 3 == 0:
                self.command(army, now)

        def worth(self, t) -> float:
            cost = self.calculate_unit_value(t)
            return (cost.minerals + cost.vespene) / (2 if t == U.ZERGLING else 1)

        def seconds(self, name: str) -> float:
            return self.game_data.units[U[name.upper()].value].cost.time / 22.4

        async def build_early(self, now: float) -> None:
            for job in [j for j in self.early if now >= j[0] - 4]:
                t, name, spot = job
                kind = U[name.upper()]
                mine = self.structures(kind).filter(lambda s: s.tag not in self.claimed and s.distance_to(spot) < 9)
                if mine or now > t + 15:
                    self.early.remove(job)
                    if mine:
                        self.claimed.add(mine.closest_to(spot).tag)
                    else:                    # no room, or the worker died
                        self.to_build.append((t + self.seconds(name), name, spot))
                    continue
                if name == "Gateway" and not self.structures(U.PYLON).closer_than(6, spot):
                    pylon = await self.find_placement(U.PYLON, near=spot.towards(self.start_location, 4), placement_step=1)
                    await self.client.debug_create_unit([[U.PYLON, 1, pylon or spot, self.player_id]])
                    continue                 # it stands by the next step
                builder = self.workers.find_by_tag(self.builders.get(spot, 0))
                if builder is not None and builder.is_constructing_scv or not self.workers:
                    continue
                if not self.can_afford(kind):
                    continue
                builder = self.workers.filter(lambda w: not w.is_constructing_scv).closest_to(spot)
                self.builders[spot] = builder.tag
                if name in GAS:
                    builder.build_gas(self.vespene_geyser.closest_to(spot))
                else:
                    builder.build(kind, await self.find_placement(kind, near=spot, max_distance=6, placement_step=1) or spot)

        async def arrive(self, now: float) -> None:
            await self.build_early(now)
            new = []
            for job in [j for j in self.to_build if j[0] <= now]:
                self.to_build.remove(job)
                new.append([U[job[1].upper()], 1, job[2], self.player_id])
            home = self.start_location.towards(self.game_info.map_center, 9)
            while self.to_come and self.to_come[0][0] <= now:
                born, t = self.to_come.pop(0)
                self.owed += 1 if born < OPENING and spec["fights"][0][0] >= EARLY_ATTACK else strength
                n, self.owed = int(self.owed), self.owed - int(self.owed)
                if n:
                    new.append([U[t.upper()], n, home, self.player_id])
                    shared["sent"] += n * self.worth(U[t.upper()])
            if new:
                await self.client.debug_create_unit(new)

        def attacking(self, now: float) -> bool:
            return any(a - self.travel <= now <= b - 5 for a, b in spec["fights"])

        def command(self, army, now: float) -> None:
            bases = self.enemy_structures.of_type({U.NEXUS})
            main = self.enemy_start_locations[0]
            if bases:
                front = bases.closest_to(self.start_location).position
                self.travel = 1.25 * self.start_location.distance_to(front) / SPEED
            home = self.start_location.towards(self.game_info.map_center, 12)
            go = self.attacking(now)
            waiting = army.tags_not_in(self.sent)
            if go and (waiting.amount >= 4 or not self.sent):
                self.sent |= waiting.tags
            for u in army:
                close = self.enemy_units.filter(lambda e: e.distance_to(u) < 14 and not e.is_hallucination)
                self.micro(u, close)
                if not go and not close and self.sent:
                    self.sent.discard(u.tag)
                if u.tag in self.sent:
                    if u.is_idle or (u.is_moving and close):
                        target = bases.closest_to(u).position if bases else main
                        if u.distance_to(target) < 4:
                            target = self.enemy_structures.closest_to(u).position if self.enemy_structures else main
                        u.attack(target)
                elif u.is_idle and u.distance_to(home) > 10:
                    u.attack(home)

        def micro(self, u, close) -> None:
            if u.type_id in (U.MARINE, U.MARAUDER) and self.upgraded and u.health > 35:
                stimmed = u.has_buff(BuffId.STIMPACK) or u.has_buff(BuffId.STIMPACKMARAUDER)
                if not stimmed and close and close.closest_distance_to(u) < 7:
                    u(AbilityId.EFFECT_STIM_MARINE if u.type_id == U.MARINE else AbilityId.EFFECT_STIM_MARAUDER)
            elif u.type_id == U.SIEGETANK and close.filter(lambda e: not e.is_flying and e.distance_to(u) < 12):
                u(AbilityId.SIEGEMODE_SIEGEMODE)
            elif u.type_id == U.SIEGETANKSIEGED and not close:
                u(AbilityId.UNSIEGE_UNSIEGE)

    class Watched(BulwarkBot):
        lines: list[dict] = []
        final: dict = {}
        next_line = 180.0

        async def on_step(self, iteration: int) -> None:
            await super().on_step(iteration)
            score = self.state.score
            units = self.army.units()
            now = {"t": round(self.time), "probes": self.workers.amount, "probes_lost": self.probes_lost,
                   "army": round(sum(self.worth(u.type_id) for u in units)), "theirs": round(shared["theirs"]),
                   "seen": round(self.scouting.enemy_army_value()),
                   "lost": round(score.lost_minerals_army + score.lost_vespene_army),
                   "killed": round(score.killed_minerals_army + score.killed_vespene_army),
                   "bases": self.townhalls.ready.amount, "gates": round(self.macro.count(U.GATEWAY)),
                   "bank": [self.minerals, self.vespene], "income": round(score.collection_rate_minerals),
                   "read": self.scouting.read.summary()}
            Watched.final = now
            if self.time >= self.next_line:
                self.next_line += 20
                Watched.lines.append(now)
                print("LINE", json.dumps(now), flush=True)
            if self.time >= limit or not self.townhalls or self.workers.amount <= 3:
                shared["done"] = True
                await leave_quietly(self.client)

        def worth(self, t) -> float:
            cost = self.calculate_unit_value(t)
            return cost.minerals + cost.vespene

    async def leave_quietly(client) -> None:
        try:
            await client.leave()
        except Exception:
            pass  # the other client closed first

    random.seed(seed)
    try:
        run_game(maps.get(spec["map"]), [Bot(Race.Protoss, Watched()), Bot(Race[spec["race"]] if spec["race"] != "Random" else Race.Zerg, Copy())],
                 realtime=False, random_seed=seed, game_time_limit=limit + 20)
    except AssertionError:
        pass  # python-sc2 sometimes misses one side's result when we leave; ours is in Watched.final
    f = Watched.final
    # What is left of us, in resources, and whether that is enough to go on with.
    left = f["army"] + 50 * f["probes"] + 400 * f["bases"]
    held = f["bases"] >= 2 and f["probes"] >= 35 and f["army"] >= 0.7 * f["theirs"]
    return {"attack": name, "seed": seed, "strength": strength, "held": held, "left": left, "sent": round(shared["sent"]), **f,
            "lines": Watched.lines}


# -------------------------------------------------------------------- batches --
def last_fight(spec: dict, limit: int) -> int:
    """The game stops half a minute after the last fight that starts before the limit."""
    ends = [end for start, end in spec["fights"] if start < limit]
    return min(limit, (max(ends) if ends else limit) + 30)


def batch(args) -> None:
    known = attacks()
    names = list(known) if args.attacks == ["all"] else args.attacks
    out = Path(args.out).resolve()
    logs = out.with_suffix("")
    logs.mkdir(parents=True, exist_ok=True)

    def one(job) -> None:
        seed, name = job
        log = logs / f"{name}-{seed}.log"
        cmd = [sys.executable, str(Path(__file__).resolve()), "--one", name, str(seed), "--bot-dir", args.bot_dir, "--time-limit",
               str(last_fight(known[name], args.time_limit)),
               "--strength", str(args.strength or strength_for(known[name], args.ratio)), "--env", *args.env]
        with open(log, "w") as f:
            try:
                subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, env=dict(os.environ, PYTHONHASHSEED="0"),
                               cwd=args.bot_dir, timeout=1500)
            except subprocess.TimeoutExpired:
                pass
        rows = [line[7:] for line in log.read_text().splitlines() if line.startswith("RESULT ")]
        if not rows:
            print(f"{name}-{seed}: no result, see {log}", flush=True)
            return
        with open(out, "a") as f:
            f.write(rows[-1] + "\n")
        r = json.loads(rows[-1])
        print(f"{'held' if r['held'] else 'LOST'}  {name}-{seed}  {r['t'] // 60}:{r['t'] % 60:02} army {r['army']} v {r['theirs']}, probes"
              f" {r['probes']}, bases {r['bases']}, killed {r['killed']} lost {r['lost']}", flush=True)

    with ThreadPoolExecutor(args.parallel) as pool:
        list(pool.map(one, itertools.product(args.seeds, names)))


def summary(paths: list[str]) -> None:
    tables = [{(r["attack"], r["seed"]): r for r in map(json.loads, Path(p).read_text().splitlines())} for p in paths]
    common = sorted(set(tables[0]).intersection(*tables[1:]))
    print(f"{len(common)} games in all files. Held / what is left of us (army, probes and bases) / killed / lost")
    for name in [*sorted({k[0] for k in common}), "all"]:
        cells = []
        for t in tables:
            rows = [t[k] for k in common if name in (k[0], "all")]
            n = len(rows)
            cells.append(f"{sum(r['held'] for r in rows):>3}/{n:<3}" + "".join(f" {sum(r[c] for r in rows) / n:>6.0f}" for c in ("left", "killed", "lost")))
        print(f"  {name:<22} " + "   |   ".join(cells))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true", help="show the attacks")
    ap.add_argument("--attacks", nargs="+", default=["all"])
    ap.add_argument("--seeds", nargs="+", type=int, default=[1])
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--time-limit", type=int, default=600, help="no game goes on longer than this, in game seconds")
    ap.add_argument("--ratio", type=float, default=1.25, help="their largest attack against our usual army at that time")
    ap.add_argument("--strength", type=float, help="units per real unit, instead of --ratio")
    ap.add_argument("--bot-dir", default=str(ROOT), help="folder with the Bulwark version to test")
    ap.add_argument("--env", nargs="*", default=[], help="KEY=VALUE switches for the bot")
    ap.add_argument("--out", default="replays/attacks.jsonl")
    ap.add_argument("--summary", nargs="+", metavar="FILE")
    ap.add_argument("--one", nargs=2, metavar=("ATTACK", "SEED"), help="play a single game in this process")
    args = ap.parse_args()
    if args.list:
        for a in attacks().values():
            fights = " ".join(f"{s // 60}:{s % 60:02}-{e // 60}:{e % 60:02}" for s, e in a["fights"])
            print(f"{a['name']:<22} {a['race']:<8} {a['map']:<18} we lost at {a['length']:<6} "
                  f"units x{strength_for(a, args.ratio):<5} fights {fights}")
    elif args.summary:
        summary(args.summary)
    elif args.one:
        import logging
        logging.basicConfig(level=logging.INFO, format="%(message)s")
        env = dict(kv.split("=", 1) for kv in args.env)
        print("RESULT " + json.dumps(play(args.one[0], int(args.one[1]), args.time_limit, args.strength, args.bot_dir, env)))
    else:
        batch(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
