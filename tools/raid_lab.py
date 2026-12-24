"""Stage the same raids on our mineral lines and count what they cost.

    python tools/raid_lab.py --map PylonAIE_v4 --race terran --seed 1 --out raids.jsonl
    BULWARK_PROBE_SAFETY=0 python tools/raid_lab.py ...          # the same raids against probes that never leave
    python tools/raid_lab.py --bot-dir ../other-checkout ...     # the same raids against another version of the bot
    python tools/raid_lab.py --drill 0 ...                       # seven raids in a row on a ready-made economy (0, 1 or 2)
    python tools/raid_lab.py --drill 0 --only "4 hellions" ...   # one of them, at each of the three bases
    python tools/raid_lab.py --drill 3 ...                       # one to eight raiders while our army is away
    python tools/raid_lab.py --stay ...                          # raiders that shoot buildings once the probes are gone
    python tools/raid_lab.py --summary old.jsonl new.jsonl       # compare two result files

Bulwark plays its normal game against an opponent that only sends raids: reapers, hellions, cloaked banshees and drops
for Terran, zergling run-bys and mutalisks for Zerg, adepts, oracles and dark templar for Protoss. The raiders hunt
probes until they are dead or their time is up, and follow the probes when those leave. The last one is a whole army,
worth 1.3 times ours, that attacks our outermost base. An idle army grows at the enemy base, so Bulwark behaves as in
a real game instead of walking over an empty map.

--drill 3 is for raiders that come alone while our army is away: one to eight cheap units and none of our Stalkers.

--drill skips the build-up: three bases with 16 probes each from the first second and nothing gets built. Before every
raid the probes and the army are filled up again, so the raids of two versions start alike. Drills 0, 1 and 2 have the
same raids on other bases and against 6, 12 and 20 Stalkers. (One game each: the minerals last for about ten minutes.)

Prints one JSON line per raid and one for the game. "probes" is how many probes died from the start of the raid until
RAID_LENGTH + 10 s, "mined" is what was collected in that time. "army lost" and "killed" are minerals and gas.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections import defaultdict
from pathlib import Path

if "--bot-dir" in sys.argv:
    ROOT = Path(sys.argv[sys.argv.index("--bot-dir") + 1]).resolve()
else:
    ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sc2 import maps  # noqa: E402
from sc2.bot_ai import BotAI  # noqa: E402
from sc2.data import Race  # noqa: E402
from sc2.ids.ability_id import AbilityId  # noqa: E402
from sc2.ids.unit_typeid import UnitTypeId as U  # noqa: E402
from sc2.main import run_game  # noqa: E402
from sc2.player import Bot  # noqa: E402
from sc2.position import Point2  # noqa: E402

from bot.main import BulwarkBot  # noqa: E402

RACES = {"terran": Race.Terran, "zerg": Race.Zerg, "protoss": Race.Protoss}
OUTERMOST = 99
RAID_LENGTH = 45
# (start, name, base the raid lands at (0 main, 1 natural, 2 third), units, how they come: "air" or "drop" land behind
#  the mineral line, "ground" walks in from 25 cells down the road)
RAIDS = {
    "terran": [
        (205, "2 reapers", 0, {U.REAPER: 2}, "drop"),
        (270, "4 hellions", 1, {U.HELLION: 4}, "ground"),
        (340, "cloaked banshee", 1, {U.BANSHEE: 1}, "air"),
        (410, "8 marines", 2, {U.MARINE: 8, U.MEDIVAC: 1}, "drop"),
        (480, "2 cloaked banshees", 0, {U.BANSHEE: 2}, "air"),
        (550, "16 marines 4 marauders", 0, {U.MARINE: 16, U.MARAUDER: 4, U.MEDIVAC: 2}, "drop"),
        (620, "army", OUTERMOST, {U.MARINE: 10, U.MARAUDER: 4}, "army"),
    ],
    "zerg": [
        (205, "6 zerglings", 0, {U.ZERGLING: 6}, "ground"),
        (270, "12 zerglings", 1, {U.ZERGLING: 12}, "ground"),
        (340, "5 mutalisks", 0, {U.MUTALISK: 5}, "air"),
        (410, "16 zerglings", 2, {U.ZERGLING: 16}, "ground"),
        (480, "10 mutalisks", 1, {U.MUTALISK: 10}, "air"),
        (550, "20 zerglings 6 banelings", 2, {U.ZERGLING: 20, U.BANELING: 6}, "ground"),
        (620, "army", OUTERMOST, {U.ROACH: 6, U.ZERGLING: 16}, "army"),
    ],
    "protoss": [
        (205, "2 adepts", 0, {U.ADEPT: 2}, "ground"),
        (270, "1 oracle", 0, {U.ORACLE: 1}, "air"),
        (340, "4 adepts", 1, {U.ADEPT: 4}, "ground"),
        (410, "3 dark templar", 2, {U.DARKTEMPLAR: 3}, "ground"),
        (480, "2 oracles", 1, {U.ORACLE: 2}, "air"),
        (550, "8 zealots", 0, {U.ZEALOT: 8}, "drop"),
        (620, "army", OUTERMOST, {U.STALKER: 3, U.ZEALOT: 1, U.IMMORTAL: 1}, "army"),
    ],
}
# Drill 3: nobody is home but the probes.
SMALL_RAIDS = {
    "terran": [("1 marine", {U.MARINE: 1}), ("1 marauder", {U.MARAUDER: 1}), ("3 marines", {U.MARINE: 3}),
               ("2 marauders", {U.MARAUDER: 2}), ("6 marines", {U.MARINE: 6}), ("2 reapers", {U.REAPER: 2})],
    "zerg": [("2 zerglings", {U.ZERGLING: 2}), ("1 roach", {U.ROACH: 1}), ("5 zerglings", {U.ZERGLING: 5}),
             ("2 roaches", {U.ROACH: 2}), ("8 zerglings", {U.ZERGLING: 8}), ("1 hydralisk", {U.HYDRALISK: 1})],
    "protoss": [("1 adept", {U.ADEPT: 1}), ("1 zealot", {U.ZEALOT: 1}), ("2 adepts", {U.ADEPT: 2}),
                ("2 zealots", {U.ZEALOT: 2}), ("1 stalker", {U.STALKER: 1}), ("4 zealots", {U.ZEALOT: 4})],
}
ARMY_SHARE = 1.3          # the army of the last raid, compared with ours. Its units above are worth 1,000.
# The idle army at the enemy base: this much more every 45 s from 3:00.
IDLE_ARMY = {"terran": {U.MARINE: 5, U.MARAUDER: 1}, "zerg": {U.ROACH: 3, U.ZERGLING: 4}, "protoss": {U.STALKER: 2, U.ZEALOT: 1}}
END = 690


class Shared:
    """Both bots run in this process. The raiders know where our probes work, like a player who scouted."""
    order: tuple | None = None          # (units, where, hunt probes or attack the bases) to spawn now
    idle: tuple | None = None
    lines: list = []                    # [(middle of the mineral line, probes near it)]
    halls: list = []                    # where our nexuses are
    follow = True                       # raiders go where the probes go
    over = False


class Attacker(BotAI):
    race_name = "terran"

    async def on_start(self):
        self.client.game_step = 4
        self.raiders: set[int] = set()
        self.known: set[int] = set()
        self.spawning = 0
        self.hunting = True
        self.free_tech = 0.0          # the cheat that lets banshees cloak is on since then

    async def on_step(self, iteration):
        army = self.units.exclude_type({U.SCV, U.DRONE, U.PROBE, U.OVERLORD, U.LARVA, U.EGG, U.MULE, U.BROODLING})
        fresh = army.filter(lambda u: u.tag not in self.known)
        if self.spawning and fresh:
            near = fresh.closer_than(12, self.where)
            self.raiders |= near.tags
            self.spawning -= 1
        self.known |= army.tags
        if Shared.idle is not None:
            units, where = Shared.idle
            Shared.idle = None
            await self.client.debug_create_unit([[t, n, where, self.player_id] for t, n in units.items()])
        if Shared.order is not None:
            units, self.where, self.hunting = Shared.order
            Shared.order = None
            self.spawning = 4
            await self.client.debug_create_unit([[t, n, self.where, self.player_id] for t, n in units.items()])
            if U.BANSHEE in units:
                await self.client.debug_tech_tree()
                self.free_tech = self.time
        if self.free_tech and self.time > self.free_tech + 3:
            await self.client.debug_tech_tree()       # it gives both players every upgrade: off again
            self.free_tech = 0.0
        if Shared.over:
            Shared.over = False
            left = army.tags_in(self.raiders)
            if left:
                await self.client.debug_kill_unit(set(left.tags))
            self.raiders = set()
        probes = self.enemy_units(U.PROBE)
        for u in army.tags_in(self.raiders):
            if self.hunting:
                self.hunt(u, probes)
            elif Shared.halls:
                target = min(Shared.halls, key=lambda p: p.distance_to(u))
                if u.is_idle or iteration % 25 == 0:
                    u.attack(target)

    def hunt(self, u, probes):
        if u.type_id == U.BANSHEE and not u.is_cloaked and u.energy > 25:
            u(AbilityId.BEHAVIOR_CLOAKON_BANSHEE)
        if u.type_id == U.ORACLE:
            if u.energy > 25 and probes.closer_than(8, u):
                u(AbilityId.BEHAVIOR_PULSARBEAMON)
        if u.type_id == U.MEDIVAC:
            marines = self.units.tags_in(self.raiders).exclude_type(U.MEDIVAC)
            if marines:
                u.move(marines.center)
            return
        reach = max(u.ground_range, 1) + u.radius + 0.4
        near = probes.closer_than(reach, u)
        if near:
            if u.weapon_cooldown < 3:
                u.attack(min(near, key=lambda p: (p.health + p.shield, p.distance_to(u))))
            elif u.ground_range < 2:
                u.attack(near.closest_to(u))
            return
        around = probes.closer_than(14 if Shared.follow else 9, u)
        if around:
            u.attack(around.closest_to(u))
            return
        if not Shared.follow and Shared.halls:
            u.attack(min(Shared.halls, key=lambda p: p.distance_to(u)))
            return
        busy = [p for p, n in Shared.lines if n >= 3] or [p for p, _ in Shared.lines]
        if busy:
            spot = min(busy, key=lambda p: p.distance_to(u))
            if u.distance_to(spot) > 3:
                u.move(spot)


class Staged(BulwarkBot):
    race_name = "terran"
    out = None
    label = {}

    async def on_start(self):
        await super().on_start()
        self.todo = list(RAIDS[self.race_name])
        self.event = None
        self.next_idle = 180.0
        self.rows = []

    def line_of(self, nexus) -> Point2:
        fields = self.mineral_field.closer_than(10, nexus)
        return fields.center.towards(nexus, 1.5) if fields else nexus.position

    def score(self):
        s = self.state.score
        return {"probes": self.probes_lost, "mined": s.collected_minerals + s.collected_vespene,
                "army": s.lost_minerals_army + s.lost_vespene_army, "killed": s.killed_minerals_army + s.killed_vespene_army}

    async def on_step(self, iteration):
        await super().on_step(iteration)
        if iteration % 4 == 0:
            Shared.lines = []
            Shared.halls = [h.position for h in self.townhalls]
            for h in self.townhalls.ready:
                spot = self.line_of(h)
                Shared.lines.append((spot, self.workers.closer_than(8, spot).amount))
        if self.time >= self.next_idle:
            self.next_idle += 45
            home = self.enemy_start_locations[0]
            Shared.idle = (IDLE_ARMY[self.race_name], home.towards(self.game_info.map_center, 9))
        e = self.event
        if e is not None:
            if e["met"] is None and any(self.army.units().closer_than(9, f).amount >= 2 for f in self.raiders_seen(e)):
                e["met"] = round(self.time - e["start"], 1)
            if not e["over"] and self.time > e["start"] + RAID_LENGTH:
                Shared.over = e["over"] = True
            if self.time > e["start"] + RAID_LENGTH + 10:
                now = self.score()
                row = {k: round(now[k] - e["before"][k]) for k in now}
                row |= {"raid": e["name"], "base": e["base"], "at": round(e["start"]), "workers": e["workers"],
                        "met_after": e["met"], "mode": e["mode"], "army_units": e["army_units"], "bases": e["bases"]}
                self.emit(row)
                self.event = None
        elif self.todo and self.time >= self.todo[0][0]:
            _, name, k, units, how = self.todo.pop(0)
            halls = self.townhalls.ready.sorted_by_distance_to(self.start_location)
            if not halls:
                return
            base = halls[min(k, len(halls) - 1)]
            where, units = self.staging(base, units, how)
            Shared.order = (units, where, how != "army")
            self.event = {"name": name, "base": min(k, len(halls) - 1), "start": self.time, "before": self.score(), "met": None,
                          "over": False, "workers": self.workers.amount, "mode": self.army.mode.value,
                          "army_units": self.army.units().amount, "bases": halls.amount}
        elif self.time >= END:
            now = self.score()
            self.emit({"raid": "GAME", "at": round(self.time), "workers": self.workers.amount, **{k: round(v) for k, v in now.items()},
                       "supply": self.supply_used, "bases": self.townhalls.ready.amount, "army_units": self.army.units().amount,
                       "flights": getattr(getattr(self, "safety", None), "history", []), "errors": self.errors})
            await self.client.leave()

    def staging(self, base, units, how):
        """(where the raiders appear, who they are)."""
        spot = self.line_of(base)
        if how == "army":
            size = max(1.0, ARMY_SHARE * self.army.value(self.army.units()) / 1000)
            units = {t: max(1, round(n * size)) for t, n in units.items()}
        if how in ("ground", "army"):
            path = self.army.posts.ground.path_to_enemy(base.position)
            where = Point2(path[min(25 if how == "ground" else 34, len(path) - 1)]) if path else spot
        elif how == "air":
            where = base.position.towards(spot, 16)
        else:
            where = base.position.towards(spot, 4.5)
        return where, units

    def raiders_seen(self, e):
        return self.enemy_units.filter(lambda u: u.type_id in {t for r in RAIDS[self.race_name] if r[1] == e["name"] for t in r[3]}
                                       and self.townhalls and self.townhalls.closest_distance_to(u) < 25)

    def emit(self, row):
        row = {**self.label, **row}
        self.rows.append(row)
        print("RESULT " + json.dumps(row), flush=True)
        if self.out:
            with open(self.out, "a") as f:
                f.write(json.dumps(row) + "\n")


class Drill(Staged):
    """Raid after raid on the same economy. Nothing is built or trained, so only the reaction to raids differs."""
    part = 0
    only = ""
    verbose = False
    CREW, SETTLE, WINDOW = 16, 16.0, RAID_LENGTH + 12
    ARMIES = (6, 12, 20, 0)

    async def on_start(self):
        await super().on_start()

        async def nothing():
            return None

        self.macro.step = self.third_base.step = self.army.produce = nothing
        self.plan = [(name, (i + self.part) % 3, units, how, self.ARMIES[self.part])
                     for i, (_, name, _, units, how) in enumerate(RAIDS[self.race_name])]
        if self.part == 3:
            self.plan = [(name, i % 3, units, "ground", 0) for i, (name, units) in enumerate(SMALL_RAIDS[self.race_name])]
        if self.only:
            self.plan = [(name, base, *rest) for name, _, *rest in self.plan if name == self.only for base in range(3)]
        self.phase, self.phase_from = "reset", 0.0
        home = self.enemy_start_locations[0]
        Shared.idle = ({t: 5 * n for t, n in IDLE_ARMY[self.race_name].items()}, home.towards(self.game_info.map_center, 9))

    async def on_step(self, iteration):
        await BulwarkBot.on_step(self, iteration)
        if self.townhalls.amount < 3:
            if iteration % 8 == 0:
                spot = await self.get_next_expansion()
                if spot is not None:
                    await self.client.debug_create_unit([[U.NEXUS, 1, spot, self.player_id]])
            return
        halls = self.townhalls.sorted_by_distance_to(self.start_location)
        Shared.halls = [h.position for h in halls]
        Shared.lines = [(self.line_of(h), self.workers.closer_than(8, self.line_of(h)).amount) for h in halls]
        since = self.time - self.phase_from
        if self.phase == "reset":
            if not self.plan:
                self.emit({"raid": "GAME", "at": round(self.time), "errors": self.errors, **{k: round(v) for k, v in self.score().items()}})
                await self.client.leave()
                return
            await self.fill_up(halls)
            self.phase, self.phase_from = "settle", self.time
        elif self.phase == "settle" and since > self.SETTLE:
            name, k, units, how, army = self.plan.pop(0)
            base = halls[k]
            where, units = self.staging(base, units, how)
            Shared.order = (units, where, how != "army")
            self.event = {"raid": name, "base": k, "army_units": army, "at": round(self.time), "before": self.score(),
                          "closed": getattr(getattr(self, "safety", None), "closed_seconds", 0.0), "over": False}
            self.phase, self.phase_from = "raid", self.time
        elif self.phase == "raid":
            if self.verbose and iteration % 11 == 0:
                self.watch(halls, since)
            if not self.event["over"] and since > RAID_LENGTH:
                Shared.over = self.event["over"] = True
            if since > self.WINDOW:
                now, e = self.score(), self.event
                closed = getattr(getattr(self, "safety", None), "closed_seconds", 0.0)
                self.emit({k: round(now[k] - e["before"][k]) for k in now} | {k: e[k] for k in ("raid", "base", "army_units", "at")}
                          | {"closed": round(closed - e["closed"], 1), "workers": self.workers.amount})
                self.event = None
                self.phase, self.phase_from = "reset", self.time

    def watch(self, halls, since):
        """One line a second about the raid that is going on (--verbose)."""
        safety, out = getattr(self, "safety", None), []
        for i, h in enumerate(halls):
            line = safety.lines.get(h.tag) if safety else None
            out.append(f"base{i} {self.workers.closer_than(10, h).amount:2} probes {self.enemy_units.closer_than(13, h).amount:2} enemies "
                       f"{self.army.units().closer_than(13, h).amount:2} ours"
                       + (f" {'CLOSED' if h.tag in self.economy.closed else ''} kills {line.judged[0]:.0f}/s for {line.judged[1]:.0f} s, "
                          f"costs {line.costs[0]:.0f} or {line.costs[1]:.0f}" if line else ""))
        print(f"   {since:4.0f} s  lost {self.probes_lost - self.event['before']['probes']:2} | " + " | ".join(out), flush=True)

    async def fill_up(self, halls):
        """Sixteen probes at every base, an army of the size the next raid wants, all of it unhurt."""
        _, _, _, _, size = self.plan[0]
        hurt = self.units.filter(lambda u: u.type_id != U.PROBE and u.health < u.health_max)
        stalkers = self.units(U.STALKER).tags_not_in(hurt.tags)
        gone = set(hurt.tags) | {u.tag for u in stalkers[size:]}
        spare = self.workers.amount - 3 * self.CREW
        if spare > 0:
            gone |= {w.tag for w in self.workers[:spare]}
        if gone:
            await self.client.debug_kill_unit(gone)
        orders = []
        if stalkers.amount < size:
            orders.append([U.STALKER, size - stalkers.amount, halls[1].position.towards(self.game_info.map_center, 7), self.player_id])
        if size > self.ARMIES[0] and not self.units(U.OBSERVER):
            orders.append([U.OBSERVER, 1, halls[1].position, self.player_id])
        missing = 3 * self.CREW - self.workers.amount
        for h in sorted(halls, key=lambda h: self.workers.closer_than(10, h).amount):
            n = min(missing, max(0, self.CREW - self.workers.closer_than(10, h).amount))
            if n > 0:
                orders.append([U.PROBE, n, self.line_of(h), self.player_id])
                missing -= n
        if orders:
            await self.client.debug_create_unit(orders)


def summary(files: list[str]) -> None:
    """Average per raid, one column per file. Only games present in every file are compared."""
    data = []
    for path in files:
        rows = [json.loads(line) for line in open(path)]
        data.append({(r["race"], r["map"], r["seed"], r["raid"]): r for r in rows})
    keys = set(data[0]).intersection(*data[1:])
    groups = defaultdict(list)
    for k in sorted(keys):
        groups[(k[0], k[3])].append(k)
    print(f"{'race':8} {'raid':26} {'n':>3} " + " ".join(f"{Path(p).stem[:18]:>30}" for p in files))
    print(f"{'':8} {'':26} {'':>3} " + " ".join(f"{'probes lost  mined  army lost':>30}" for _ in files))
    order = {(race, r[1]): i for race in RAIDS for i, r in enumerate(RAIDS[race])}
    for g in sorted(groups, key=lambda g: (g[0], order.get(g, 99))):
        cells = []
        for d in data:
            rows = [d[k] for k in groups[g]]
            n = len(rows)
            cells.append(f"{sum(r['probes'] for r in rows) / n:11.1f} {sum(r['mined'] for r in rows) / n:8.0f} {sum(r['army'] for r in rows) / n:9.0f}")
        print(f"{g[0]:8} {g[1]:26} {len(groups[g]):>3} " + " ".join(f"{c:>30}" for c in cells))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--map", default="PylonAIE_v4")
    ap.add_argument("--race", default="terran", choices=RACES)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", default="")
    ap.add_argument("--bot-dir", default="", help="checkout of the bot to test (default: this one)")
    ap.add_argument("--drill", type=int, choices=(0, 1, 2, 3), default=None)
    ap.add_argument("--only", default="", help="with --drill: only this raid, once at every base")
    ap.add_argument("--stay", action="store_true", help="raiders do not go after probes that leave")
    ap.add_argument("--verbose", action="store_true", help="with --drill: what happens at every base, second by second")
    ap.add_argument("--summary", nargs="+", metavar="FILE")
    args = ap.parse_args()
    if args.summary:
        summary(args.summary)
        return 0
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    Staged.race_name = Attacker.race_name = args.race
    Staged.out = args.out
    Staged.label = {"map": args.map, "race": args.race, "seed": args.seed, "raiders": "stay" if args.stay else "follow",
                    "part": args.drill}
    Shared.follow = not args.stay
    drill = args.drill is not None
    Drill.part, Drill.only, Drill.verbose = args.drill or 0, args.only, args.verbose
    bot = Drill() if drill else Staged()
    run_game(maps.get(args.map), [Bot(Race.Protoss, bot), Bot(RACES[args.race], Attacker())], realtime=False,
             game_time_limit=60 * 20 if drill else END + 60, random_seed=args.seed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
