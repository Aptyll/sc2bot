"""Restage real ladder fights: the same units on the same spots, fought by the bot in this checkout.

    python tools/restage_fights.py --every 2 --out new.jsonl                  # every 2nd of the 237 fights
    BULWARK_JUDGE=0 python tools/restage_fights.py --every 2 --out old.jsonl  # the same with the switch off
    python tools/restage_fights.py --compare old.jsonl new.jsonl
    python tools/restage_fights.py --every 2 --set JUDGE_GO=-99 JUDGE_STAY=-99 ... # other bot/config.py numbers

tools/data/ladder_fights.json.gz holds the moment both armies met in our ranked games up to 2026-12-24
(7:10 to 20:00, at least 1,200 resources on both sides). Our side runs Army._should_retreat and Army._micro.
The enemy attack-moves at us, or when we were attacking its base, holds its ground. It doesn't kite, focus fire or
cast, and upgrades and bunkers are missing: use this to compare two versions, not to predict a ladder result.
A fight takes about 5 s. Two game clients run per map, so --parallel 3 is the most for 16 GB of memory.
"""

from __future__ import annotations

import argparse
import gzip
import json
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
from sc2.ids.ability_id import AbilityId  # noqa: E402
from sc2.ids.unit_typeid import UnitTypeId as U  # noqa: E402
from sc2.ids.upgrade_id import UpgradeId as Up  # noqa: E402
from sc2.main import run_game  # noqa: E402
from sc2.player import Bot  # noqa: E402
from sc2.position import Point2  # noqa: E402

from bot import config  # noqa: E402
from bot.army import Mode  # noqa: E402
from bot.main import BulwarkBot  # noqa: E402

DATA = ROOT / "tools" / "data" / "ladder_fights.json.gz"
SECONDS = 40
NOT_FIGHTING = {U.PROBE, U.LARVA, U.OVERLORD, U.EGG, U.MULE}
NOT_STAGED = {U.PLANETARYFORTRESS, U.SPINECRAWLER, U.SPORECRAWLER, U.BUNKER, U.PHOTONCANNON, U.MISSILETURRET, U.INTERCEPTOR}


class Enemy:
    """What the enemy side tells ours: our own client only sees what our units see."""
    units = 0
    value = 0.0
    positions: list[Point2] = []
    hold = False


def cost(bot: BotAI, units) -> float:
    total = 0.0
    for u in units:
        c = bot.calculate_unit_value(u.type_id)
        total += c.minerals + c.vespene
    return total


class Ours(BulwarkBot):
    def __init__(self, fights: list[tuple[int, dict]], out: list) -> None:
        super().__init__()
        self.todo, self.out = fights, out
        self.phase = "setup"
        self.started = 0.0
        self.called_off: float | None = None

    async def on_start(self) -> None:
        self.client.game_step = 2
        self.scouting.on_start()
        await self.client.debug_show_map()
        await self.client.debug_fast_build()
        await self.client.debug_all_resources()
        p = self.start_location.towards(self.game_info.map_center, 8)
        await self.client.debug_create_unit([[U.PYLON, 1, p, 1], [U.TWILIGHTCOUNCIL, 1, p.offset((3, 3)), 1]])
        # The game ends for a side without a building, and with it the fight: both get spare ones where nobody fights.
        busy = [Point2((x, y)) for _, fight in self.todo for _, _, x, y in fight["units"]]
        spare = [e for e in self.expansion_locations_list if all(e.distance_to(b) > 25 for b in busy)][:4]
        if spare:
            await self.client.debug_create_unit([[U.PYLON, 1, e, 1 + i % 2] for i, e in enumerate(spare)])

    async def on_step(self, iteration: int) -> None:
        self.scouting.update_memory()
        ours = self.units.filter(lambda u: u.type_id not in NOT_FIGHTING)
        theirs = self.enemy_units.filter(lambda u: u.type_id not in NOT_FIGHTING)
        if self.phase == "setup":
            if self.already_pending_upgrade(Up.BLINKTECH) != 1:
                if self.structures(U.TWILIGHTCOUNCIL).ready.idle:
                    self.research(Up.BLINKTECH)
                return
            self.phase = "spawn"
        if self.phase == "spawn":
            if ours or theirs:
                await self.client.debug_kill_unit([u.tag for u in ours + theirs])
            elif not self.todo:
                await self.client.leave()
            else:
                self.number, self.fight = self.todo.pop(0)
                Enemy.hold = self.fight["we_attack"]
                await self.client.debug_create_unit([
                    [U(t), 1, Point2((x, y)), 1 if mine else 2] for mine, t, x, y in self.fight["units"] if U(t) not in NOT_STAGED])
                self.started, self.phase = self.time, "wait"
            return
        if self.phase == "wait":
            if self.time - self.started > 0.4 and ours and Enemy.units:
                self._begin(ours)
            return
        if not ours or not Enemy.units or self.time - self.started > SECONDS:
            self.out.append({
                "fight": self.number, "had": self.had[0], "met": self.had[1], "lost": self.had[0] - cost(self, ours),
                "killed": self.had[1] - Enemy.value, "seconds": round(self.time - self.started, 1),
                "called_off": self.called_off, "shooting": round(1.34 * self.shots / max(self.stalker_seconds, 1.0), 2)})
            print("FIGHT", json.dumps(self.out[-1]), flush=True)
            self.phase = "spawn"
            return
        self._fight(ours)

    def _begin(self, ours) -> None:
        army = self.army
        army._seen.clear()
        army.judge.groups.clear()
        army.detached.clear()
        army._blink_ready.clear()
        self.scouting.units.clear()
        army.mode, army._muster_until, army._attack_start_supply = Mode.ATTACK, -99.0, army.army_supply()
        self.had = cost(self, ours), Enemy.value
        self.target = Point2.center(Enemy.positions)
        self.home = Point2(self.fight["home"])
        self.called_off, self.phase = None, "fight"
        self.shots = self.stalker_seconds = 0.0
        self.cooldowns: dict[int, float] = {}
        self.last = self.time

    def _fight(self, ours) -> None:
        army = self.army
        army._remember_enemies(army.enemy_fighters())
        army.in_combat = True
        for s in ours(U.STALKER):
            self.shots += s.weapon_cooldown > self.cooldowns.get(s.tag, 0.0)
            self.stalker_seconds += self.time - self.last
        self.cooldowns = {s.tag: s.weapon_cooldown for s in ours(U.STALKER)}
        self.last = self.time
        if self.called_off is None and self.time - self.started > 1.5 and army._should_retreat(ours):
            self.called_off = round(self.time - self.started, 1)
        away = self.called_off is not None
        army._micro(ours, self.home if away else self.target, self.home, pull_back=away and army.judge.on)

    async def on_end(self, game_result) -> None:
        pass


class Theirs(BotAI):
    def __init__(self) -> None:
        super().__init__()
        self.posts: dict[int, Point2] = {}

    async def on_step(self, iteration: int) -> None:
        self.client.game_step = 4
        units = self.units.filter(lambda u: u.type_id not in NOT_FIGHTING)
        Enemy.units, Enemy.value = units.amount, cost(self, units)
        Enemy.positions = [u.position for u in units]
        if not units:
            self.posts = {}
            return
        for u in units:
            self.posts.setdefault(u.tag, u.position)
        if iteration % 4:
            return
        foes = self.enemy_units.filter(lambda e: e.type_id not in NOT_FIGHTING)
        near = [e for e in foes if units.closest_distance_to(e) < 16]
        for u in units:
            post = self.posts[u.tag]
            e = min(near, key=lambda e, u=u: e.distance_to(u)) if near else None
            if u.type_id is U.WIDOWMINE:
                u(AbilityId.BURROWDOWN_WIDOWMINE)
            elif e is not None and Enemy.hold:
                reach = max(u.ground_range, 1.0) + u.radius + e.radius
                u.attack(e.position if e.distance_to(u) < reach + 2.5 and u.distance_to(post) < 5 else post)
            elif e is not None and u.distance_to(post) < 25:
                u.attack(e.position)
            elif u.is_idle or u.distance_to(post) > 25:
                u.attack(post)


def play_map(map_name: str, fights: list[tuple[int, dict]]) -> None:
    random.seed(1)
    config.JUDGE_FROM = 0
    try:
        run_game(maps.get(map_name), [Bot(Race.Protoss, Ours(fights, [])), Bot(Race.Protoss, Theirs())],
                 realtime=False, random_seed=7)
    except AssertionError:
        pass    # python-sc2 trips over the second client closing first; the fights are done by then


def compare(files: list[str]) -> None:
    fights = json.load(gzip.open(DATA, "rt"))
    runs = [{r["fight"]: r for r in map(json.loads, Path(f).read_text().splitlines())} for f in files]
    both = sorted(set.intersection(*(set(r) for r in runs)))
    groups = {"all": both, "we attack": [i for i in both if fights[i]["we_attack"]],
              "they attack": [i for i in both if not fights[i]["we_attack"]]}
    for race in ("Protoss", "Terran", "Zerg"):
        groups[race] = [i for i in both if f"({race})" in fights[i]["title"]]
    for name, ids in groups.items():
        cells = []
        for r in runs:
            lost, killed = sum(r[i]["lost"] for i in ids), sum(r[i]["killed"] for i in ids)
            cells.append(f"lost {lost:>7.0f} killed {killed:>7.0f} ratio {killed / max(lost, 1):5.2f}")
        print(f"{name:<12}{len(ids):>4} fights | " + " | ".join(cells))
    if len(runs) == 2 and len(both) > 1:
        gain = [(runs[1][i]["killed"] - runs[1][i]["lost"]) - (runs[0][i]["killed"] - runs[0][i]["lost"]) for i in both]
        print(f"second against first, killed minus lost per fight: {statistics.mean(gain):+.0f} "
              f"(standard error {statistics.stdev(gain) / len(gain) ** 0.5:.0f}); "
              f"better by 150+ in {sum(g > 150 for g in gain)}, worse in {sum(g < -150 for g in gain)}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--every", type=int, default=2, help="only every n-th fight")
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--fights", type=int, nargs="+", help="these fights only")
    ap.add_argument("--out", default="fights.jsonl")
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--set", nargs="*", default=[], metavar="NAME=NUMBER", help="override bot/config.py numbers")
    ap.add_argument("--compare", nargs="+", metavar="FILE")
    ap.add_argument("--map", help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.compare:
        compare(args.compare)
        return 0
    for kv in args.set:
        name, value = kv.split("=", 1)
        if not hasattr(config, name):
            ap.error(f"bot/config.py has no {name}")
        setattr(config, name, float(value))
    fights = json.load(gzip.open(DATA, "rt"))
    ids = args.fights or list(range(args.offset, len(fights), args.every))
    if args.map:
        play_map(args.map, [(i, fights[i]) for i in ids])
        return 0
    jobs = []
    for m in sorted({fights[i]["map"] for i in ids}):
        mine = [i for i in ids if fights[i]["map"] == m]
        jobs += [(m, mine[k:k + 12]) for k in range(0, len(mine), 12)]
    jobs.sort(key=lambda j: -len(j[1]))

    def run(job) -> None:
        cmd = [sys.executable, __file__, "--map", job[0], "--fights", *map(str, job[1])] + (["--set", *args.set] if args.set else [])
        done = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=900)
        rows = [line[6:] for line in done.stdout.splitlines() if line.startswith("FIGHT ")]
        with open(args.out, "a") as f:
            f.write("".join(r + "\n" for r in rows))
        print(f"{job[0]}: {len(rows)} of {len(job[1])} fights" + ("" if len(rows) == len(job[1]) else "\n" + done.stderr[-500:]), flush=True)

    Path(args.out).write_text("")
    with ThreadPoolExecutor(args.parallel) as pool:
        list(pool.map(run, jobs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
