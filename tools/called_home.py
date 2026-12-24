"""Our army is in two places when theirs hits a base of ours: how do the two parts fare?

    python tools/called_home.py --out new.jsonl
    BULWARK_RECALL=0 BULWARK_REGROUP=0 python tools/called_home.py --out old.jsonl
    python tools/called_home.py --compare old.jsonl new.jsonl

Takes real attacks on our bases from tools/data/ladder_fights.json.gz: the same units on the same spots, but only as many
of ours as make 1.0, 1.3 or 1.6 times their value. 60% of our units stand at a base 45 to 80 cells away, as a strike that
has just been called home. With --halves they stand at another base of ours, 30 to 60 cells from the one that is hit.
From there Army.step() of this checkout runs everything. The enemy attack-moves from nexus to nexus and sieges its tanks. Both sides have all upgrades, no new units come. A round takes up to 75 game seconds.
Two game clients run per map.
"""

from __future__ import annotations

import argparse
import gzip
import json
import logging
import math
import random
import statistics
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sc2 import maps  # noqa: E402
from sc2.bot_ai import BotAI  # noqa: E402
from sc2.data import Race  # noqa: E402
from sc2.ids.ability_id import AbilityId as A  # noqa: E402
from sc2.ids.unit_typeid import UnitTypeId as U  # noqa: E402
from sc2.ids.upgrade_id import UpgradeId as Up  # noqa: E402
from sc2.main import run_game  # noqa: E402
from sc2.player import Bot  # noqa: E402
from sc2.position import Point2  # noqa: E402

from bot import config  # noqa: E402
from bot.army import Army  # noqa: E402
from bot.main import BulwarkBot  # noqa: E402

DATA = ROOT / "tools" / "data" / "ladder_fights.json.gz"
SECONDS = 75
AWAY = 0.6
RATIOS = (1.0, 1.3, 1.6)
NOT_FIGHTING = {U.PROBE, U.LARVA, U.OVERLORD, U.EGG, U.MULE, U.INTERCEPTOR}
NOT_STAGED = NOT_FIGHTING | {U.PLANETARYFORTRESS, U.SPINECRAWLER, U.SPORECRAWLER, U.BUNKER, U.PHOTONCANNON, U.MISSILETURRET}
STRIKERS = {U.STALKER, U.ZEALOT, U.IMMORTAL, U.COLOSSUS, U.ARCHON}


class Shared:
    """What the two sides tell each other: a client only sees what its own units see."""
    clean = True
    units = 0
    value = 0.0
    nexuses: list[Point2] = []


def cost(bot: BotAI, units) -> float:
    return sum((c := bot.calculate_unit_value(u.type_id)).minerals + c.vespene for u in units)


class Ours(BulwarkBot):
    def __init__(self, fights: list[tuple[int, dict]], halves: bool = False) -> None:
        super().__init__()
        self.todo, self.halves = fights, halves
        self.phase = "clean"

    @property
    def time(self) -> float:
        return self.state.game_loop / 22.4 + 600

    async def on_start(self) -> None:
        await super().on_start()
        await self.client.debug_all_resources()
        await self.client.debug_fast_build()
        self.enemy_start = self.enemy_start_locations[0]

    def fighters(self):
        return self.units.filter(lambda u: u.type_id not in NOT_FIGHTING)

    def mirrored(self, p: Point2) -> Point2:
        return Point2((self.start_location.x + self.enemy_start.x - p.x, self.start_location.y + self.enemy_start.y - p.y))

    async def on_step(self, iteration: int) -> None:
        self._my_worker_tags = set(self.workers.tags)
        self.scouting.update_memory()
        if iteration == 1:
            await self.client.debug_upgrade()
            return
        await getattr(self, "_" + self.phase)()

    async def _clean(self) -> None:
        self.client.game_step = 4
        Shared.clean = True
        left = self.fighters()
        if left:
            await self.client.debug_kill_unit([u.tag for u in left])
        elif Shared.units == 0:
            if not self.todo:
                await self.client.leave()
                return
            self.number, self.fight = self.todo.pop(0)
            Shared.clean = False
            self._plan()
            self.phase = "bases"

    def _plan(self) -> None:
        """Turn the recorded spots to our side of the map, choose bases and the place of the strike."""
        units = [(m, U(t), Point2((x, y))) for m, t, x, y in self.fight["units"] if U(t) not in NOT_STAGED]
        home = Point2(self.fight["home"])
        if home.distance_to(self.start_location) > home.distance_to(self.enemy_start):
            units, home = [(m, t, self.mirrored(p)) for m, t, p in units], self.mirrored(home)
        spots = self.expansion_locations_list
        theirs = [p for m, _, p in units if not m]
        front = Point2.center(theirs)
        hit = min((s for s in spots if s.distance_to(self.start_location) < s.distance_to(self.enemy_start)), key=front.distance_to)
        near = sorted(spots, key=self.start_location.distance_to)[:3]      # main, natural, third
        self.bases = list({(round(b.x, 1), round(b.y, 1)): b for b in [*near, hit, min(spots, key=home.distance_to)]}.values())
        if self.halves:
            ours = [s for s in spots if s.distance_to(self.start_location) < s.distance_to(self.enemy_start) and s != hit]
            out = min(ours, key=lambda s: abs(s.distance_to(hit) - 42) + 2 * max(0.0, 40 - s.distance_to(front)))
            self.bases = list({(round(b.x, 1), round(b.y, 1)): b for b in [*self.bases, out]}.values())
        else:
            far = [s for s in spots if 45 <= s.distance_to(hit) <= 80 and s.distance_to(front) > 35] or spots
            out = min(far, key=self.enemy_start.distance_to)
        rng = random.Random(self.number)
        # Between even and 1.6 times their value: with much more than that any plan wins, with less none does.
        price = lambda t: (c := self.calculate_unit_value(t)).minerals + c.vespene
        limit = RATIOS[self.number % len(RATIOS)] * sum(price(t) for m, t, _ in units if not m)
        ours, value = [], 0.0
        for t, p in rng.sample([(t, p) for m, t, p in units if m], sum(m for m, *_ in units)):
            if value < limit:
                ours.append((t, p))
                value += price(t)
        able = [i for i, (t, _) in enumerate(ours) if t in STRIKERS]
        strike = set(rng.sample(able, min(len(able), round(AWAY * len(ours)))))
        middle = Point2.center([ours[i][1] for i in strike])
        self.spawn = [[t, 1, out + (p - middle) if i in strike else p, 1] for i, (t, p) in enumerate(ours)]
        self.spawn += [[t, 1, p, 2] for m, t, p in units if not m]
        self.out, self.hit, self.front = out, hit, front

    async def _bases(self) -> None:
        """Every base stands, healthy and with energy, and no recall is on cooldown any more."""
        missing = [b for b in self.bases if not self.structures(U.NEXUS).closer_than(3, b)]
        if missing:
            await self.client.debug_create_unit([[U.NEXUS, 1, b, 1] for b in missing])
            return
        extra = self.structures(U.NEXUS).filter(lambda n: min(n.distance_to(b) for b in self.bases) > 3)
        if extra:
            await self.client.debug_kill_unit([n.tag for n in extra])
            return
        if self.time < self.army.recall._next + 1:
            self.client.game_step = 22
            return
        self.client.game_step = 2
        for n in self.structures(U.NEXUS):
            await self.client.debug_set_unit_value(n, 1, 60)
            await self.client.debug_set_unit_value(n, 2, n.health_max)
            await self.client.debug_set_unit_value(n, 3, n.shield_max)
        Shared.nexuses = [n.position for n in self.structures(U.NEXUS)]
        await self.client.debug_create_unit(self.spawn)
        self.at, self.phase = self.time, "wait"

    async def _wait(self) -> None:
        ours = self.fighters()
        if self.time - self.at < 0.4 or not ours or not Shared.units:
            return
        self.army = army = Army(self)
        self.scouting.units.clear()
        away = ours.closer_than(20, self.out)
        if not self.halves:
            army.detached = {u.tag: "strike" for u in away}
            army.strike.called_home()
        self.had, self.met, self.at, self.phase = cost(self, ours), Shared.value, self.time, "fight"
        self.row = {"away": round(cost(self, away))}
        self.row |= {k: [round(c) for c in getattr(self, k)] for k in ("hit", "front", "out")}

    async def _fight(self) -> None:
        halls = self.structures(U.NEXUS)
        Shared.nexuses = [n.position for n in halls]
        ours, t = self.fighters(), self.time - self.at
        if not ours or not Shared.units or t > SECONDS or not halls:
            r = self.army.recall
            self.row |= {"fight": self.number, "had": round(self.had), "met": round(self.met), "lost": round(self.had - cost(self, ours)),
                         "killed": round(self.met - Shared.value), "bases_lost": len(self.bases) - halls.amount, "seconds": round(t),
                         "recalled": r.brought, "regrouped": round(self.army.regroup.seconds, 1), "errors": self.errors}
            print("CALLED", json.dumps(self.row), flush=True)
            self.phase = "clean"
            return
        await self._run("army", self.army.step)

    async def on_end(self, game_result) -> None:
        pass


class Theirs(BotAI):
    async def on_step(self, iteration: int) -> None:
        self.client.game_step = 4
        if iteration == 1:
            await self.client.debug_upgrade()
        units = self.units.filter(lambda u: u.type_id not in NOT_FIGHTING)
        Shared.units, Shared.value = units.amount, cost(self, units)
        if Shared.clean:
            if units:
                await self.client.debug_kill_unit([u.tag for u in units])
            return
        if not units or not Shared.nexuses or iteration % 3:
            return
        foes = self.enemy_units.filter(lambda e: e.type_id not in NOT_FIGHTING)
        for u in units:
            e = foes.closest_to(u) if foes else None
            away = e.distance_to(u) if e else 99.0
            nexus = min(Shared.nexuses, key=u.distance_to)
            if u.type_id is U.SIEGETANK and min(away, u.distance_to(nexus)) < 12:
                u(A.SIEGEMODE_SIEGEMODE)
            elif u.type_id is U.SIEGETANKSIEGED:
                if min(away, u.distance_to(nexus)) > 15:
                    u(A.UNSIEGE_UNSIEGE)
            elif u.type_id is U.WIDOWMINE and away < 8:
                u(A.BURROWDOWN_WIDOWMINE)
            elif u.type_id is U.WIDOWMINEBURROWED and away > 12:
                u(A.BURROWUP_WIDOWMINE)
            else:
                u.attack(e.position if away < 12 else nexus)


def choose(fights: list[dict]) -> list[int]:
    """Attacks on us that met 20 units or more, on maps of the current season."""
    price = {U.STALKER: 175, U.ZEALOT: 100, U.SENTRY: 150, U.IMMORTAL: 375, U.COLOSSUS: 500, U.ARCHON: 400}
    ids = []
    for i, f in enumerate(fights):
        n = sum(m for m, *_ in f["units"])
        strikers = sum(m and U(t) in price and U(t) is not U.SENTRY for m, t, *_ in f["units"])
        if not f["we_attack"] and n >= 20 and strikers >= 16 and f["map"].endswith(("_v2", "_v3", "_v4")):
            ids.append(i)
    return ids


def compare(files: list[str]) -> None:
    runs = [{r["fight"]: r for r in map(json.loads, Path(f).read_text().splitlines())} for f in files]
    both = sorted(set.intersection(*(set(r) for r in runs)))
    for f, r in zip(files, runs):
        s = {k: sum(r[i][k] for i in both) for k in ("lost", "killed", "bases_lost", "recalled")}
        won = sum(r[i]["killed"] >= 0.95 * r[i]["met"] for i in both)
        print(f"{Path(f).stem:<14}{len(both):>4} fights, beaten off {won:>3}, lost {s['lost']:>7} killed {s['killed']:>7} "
              f"ratio {s['killed'] / max(s['lost'], 1):.2f}, bases lost {s['bases_lost']}, units recalled {s['recalled']}, "
              f"regrouped {sum(r[i]['regrouped'] > 0 for i in both)}, errors {sum(sum(r[i]['errors'].values()) for i in both)}")
    for f, r in zip(files[1:], runs[1:]):
        gain = [(r[i]["killed"] - r[i]["lost"] - 400 * r[i]["bases_lost"])
                - (runs[0][i]["killed"] - runs[0][i]["lost"] - 400 * runs[0][i]["bases_lost"]) for i in both]
        if len(gain) > 1:
            print(f"{Path(f).stem} against {Path(files[0]).stem}, per fight: {statistics.mean(gain):+.0f} "
                  f"(standard error {statistics.stdev(gain) / math.sqrt(len(gain)):.0f}), better by 300+ in "
                  f"{sum(g > 300 for g in gain)}, worse in {sum(g < -300 for g in gain)}")


def play_map(name: str, ids: list[int], halves: bool) -> None:
    fights = json.load(gzip.open(DATA, "rt"))
    try:
        run_game(maps.get(name), [Bot(Race.Protoss, Ours([(i, fights[i]) for i in ids], halves)), Bot(Race.Protoss, Theirs())],
                 realtime=False, random_seed=7)
    except AssertionError:
        pass    # python-sc2 trips over the second client closing first; the fights are done by then


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fights", type=int, nargs="+", help="these fights only")
    ap.add_argument("--every", type=int, default=1)
    ap.add_argument("--out", default="called_home.jsonl")
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--halves", action="store_true", help="the others stand at another base of ours, not out on a strike")
    ap.add_argument("--set", nargs="*", default=[], metavar="NAME=NUMBER", help="override bot/config.py numbers")
    ap.add_argument("--compare", nargs="+", metavar="FILE")
    ap.add_argument("--map", help=argparse.SUPPRESS)
    ap.add_argument("--list", action="store_true", help="print the fights and stop")
    args = ap.parse_args()
    if args.compare:
        compare(args.compare)
        return 0
    for kv in args.set:
        name, value = kv.split("=", 1)
        if not hasattr(config, name):
            ap.error(f"bot/config.py has no {name}")
        setattr(config, name, float(value))
    if args.map:
        logging.basicConfig(level=logging.INFO, format="%(message)s")
        play_map(args.map, args.fights, args.halves)
        return 0
    fights = json.load(gzip.open(DATA, "rt"))
    ids = args.fights or choose(fights)[::args.every]
    jobs = []
    for m in sorted({fights[i]["map"] for i in ids}):
        mine = [i for i in ids if fights[i]["map"] == m]
        jobs += [(m, mine[k:k + 8]) for k in range(0, len(mine), 8)]
    if args.list:
        for m, mine in jobs:
            print(m, *mine)
        return 0

    def run(job) -> None:
        cmd = [sys.executable, __file__, "--map", job[0], "--fights", *map(str, job[1])]
        cmd += ["--halves"] * args.halves + (["--set", *args.set] if args.set else [])
        done = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=1800)
        rows = [line[7:] for line in done.stdout.splitlines() if line.startswith("CALLED ")]
        with open(args.out, "a") as f:
            f.write("".join(r + "\n" for r in rows))
        print(f"{job[0]}: {len(rows)} of {len(job[1])} fights" + ("" if len(rows) == len(job[1]) else "\n" + done.stderr[-500:]), flush=True)

    Path(args.out).write_text("")
    with ThreadPoolExecutor(args.parallel) as pool:
        list(pool.map(run, sorted(jobs, key=lambda j: -len(j[1]))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
