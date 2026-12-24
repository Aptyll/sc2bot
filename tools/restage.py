"""Play the minutes after a lost ladder fight again, with today's bot in our place.

    python tools/restage.py moments/07.pkl --length 180 --seed 1
    BULWARK_REGROUP=0 python tools/restage.py ...
    python tools/restage.py moments/07.pkl --skilled       # the enemy fights with good unit control (tools/duelist.py)

A moment file (tools/restage_moments.py makes them from ladder replays) holds every unit of both sides at one moment of a
real game, plus where the enemy's army units were in the three minutes after it. This tool starts a game on the same
map, puts all of that in place with debug commands and lets Bulwark play on from there, clock included.

The enemy army is a ghost of the real one: each unit attack-moves along the path it took in the real game, units they
built later appear when and where they did, tanks siege where they sieged. It does not react to us, cast spells or
micro, so it is weaker than the real opponent: compare two versions of the bot on it, don't read the numbers as such.
With --skilled its ground units leave the recorded paths once they meet us, and fight like the best ladder bots do.
Prints one JSON line with what we lost, killed and still have at the end.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import pickle
import random
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from duelist import FLYERS, NO_FIGHTERS, Duelist  # noqa: E402
from loguru import logger  # noqa: E402
from sc2 import maps  # noqa: E402
from sc2.bot_ai import BotAI  # noqa: E402
from sc2.client import Client  # noqa: E402
from sc2.data import Race  # noqa: E402
from sc2.ids.ability_id import AbilityId as A  # noqa: E402
from sc2.ids.unit_typeid import UnitTypeId as U  # noqa: E402
from sc2.main import run_game  # noqa: E402
from sc2.player import Bot  # noqa: E402
from sc2.position import Point2  # noqa: E402

from bot.main import BulwarkBot  # noqa: E402

BEGIN = 40                  # game loop at which the moment starts; the units are put in place before that
GATES_OPEN = 478            # seconds: the gates in the middle of Torches open by themselves then (measured in the 4.10 client)
RACES = {"Terran": Race.Terran, "Zerg": Race.Zerg, "Protoss": Race.Protoss}
MORPHS = {(U.SIEGETANK, U.SIEGETANKSIEGED): A.SIEGEMODE_SIEGEMODE, (U.SIEGETANKSIEGED, U.SIEGETANK): A.UNSIEGE_UNSIEGE,
          (U.LURKERMP, U.LURKERMPBURROWED): A.BURROWDOWN_LURKER, (U.LURKERMPBURROWED, U.LURKERMP): A.BURROWUP_LURKER,
          (U.WIDOWMINE, U.WIDOWMINEBURROWED): A.BURROWDOWN_WIDOWMINE, (U.WIDOWMINEBURROWED, U.WIDOWMINE): A.BURROWUP_WIDOWMINE,
          (U.VIKINGFIGHTER, U.VIKINGASSAULT): A.MORPH_VIKINGASSAULTMODE,
          (U.VIKINGASSAULT, U.VIKINGFIGHTER): A.MORPH_VIKINGFIGHTERMODE}
SIEGERS = {t for pair in MORPHS for t in pair}
TOWNHALLS = {U.NEXUS, U.HATCHERY, U.LAIR, U.HIVE, U.COMMANDCENTER, U.ORBITALCOMMAND, U.PLANETARYFORTRESS}


class Shared:
    moment: dict = {}
    wrong_side = False
    skilled = False
    bases: list = []        # where our townhalls stand right now: a skilled opponent knows where to go


_join = Client.join_game


def host_joins_first() -> None:
    """Who starts where depends on the seed and, unless one program always joins first, on which of the two is faster."""
    sent = asyncio.Event()

    async def ordered(self, name=None, *race, **options):
        if name.startswith("host"):
            sent.set()
        else:
            await sent.wait()
            await asyncio.sleep(1.0)
        return await _join(self, name, *race, **options)

    Client.join_game = ordered


class Ghost(BotAI):
    """The enemy: puts both sides in place, then walks its army along the recorded paths."""

    async def on_start(self):
        self.client.game_step = 4 if Shared.skilled else 8
        self.duelist = Duelist(self)
        self.met = False                        # our army and theirs have seen each other
        self.m = Shared.moment
        self.placed = False
        self.ghost_of: dict[int, int] = {}      # our unit tag -> tag in the replay
        self.waiting: list[tuple[int, U, Point2]] = []     # created, not matched to a unit yet
        self.spawned: set[int] = set()
        self.ordered: dict[int, tuple[Point2, float]] = {}
        self.path = self.m["ghosts"]            # replay tag -> [(seconds after t0, type, x, y)]

    async def place(self):
        m, me, them = self.m, 3 - self.player_id, self.player_id
        orders = []
        for name, x, y in m["structures"]:
            if U[name] in TOWNHALLS and Point2((x, y)).distance_to(self.enemy_start_locations[0]) < 5:
                continue        # stands already
            orders.append([U[name], 1, Point2((x, y)), me])
        orders.sort(key=lambda o: (o[0] not in TOWNHALLS, o[0] is not U.PYLON))
        for name, x, y in m["units"]:
            orders.append([U[name], 1, Point2((x, y)), me])
        for x, y in m["probes"][12:]:
            orders.append([U.PROBE, 1, Point2((x, y)), me])
        for name, x, y in m["their_townhalls"]:
            if Point2((x, y)).distance_to(self.start_location) > 5:
                orders.append([U[name], 1, Point2((x, y)), them])
        for i in range(0, len(orders), 40):
            await self.client.debug_create_unit(orders[i:i + 40])
        for _ in range(m["upgrades"][1]):
            await self.client.debug_upgrade()
        self.placed = True

    def recorded(self, tag, t):
        """(type, position) of a unit in the replay t seconds after the moment, None once it was dead."""
        path = self.path[tag]
        if t > path[-1][0] + 0.6:
            return None
        row = min(path, key=lambda r: abs(r[0] - t))
        return U[row[1]], Point2((row[2], row[3]))

    async def on_step(self, iteration):
        if not self.placed:
            await self.place()
            return
        t = (self.state.game_loop - BEGIN) / 22.4
        new = [(tag, U[p[0][1]], Point2((p[0][2], p[0][3]))) for tag, p in self.path.items()
               if tag not in self.spawned and p[0][0] <= t + 0.5]
        if new:
            await self.client.debug_create_unit([[k, 1, p, self.player_id] for _, k, p in new])
            self.spawned |= {n[0] for n in new}
            self.waiting += new
        mine = self.units.filter(lambda u: u.tag not in self.ghost_of)
        for row in list(self.waiting):
            fits = mine.filter(lambda u, row=row: u.type_id is row[1] and u.tag not in self.ghost_of)
            if fits and row[0] in self.spawned and (row not in new):
                self.ghost_of[fits.closest_to(row[2]).tag] = row[0]
                self.waiting.remove(row)
        if t < 0:
            return
        alive = [self.recorded(tag, t + 2) for tag in self.path if self.path[tag][0][0] <= t]
        alive = [a[1] for a in alive if a]
        army = (Point2((statistics.median(p.x for p in alive), statistics.median(p.y for p in alive))) if alive else None)
        ghosts = self.units.tags_in(self.ghost_of)
        if Shared.skilled:
            ghosts = self.fight(ghosts, army)
        for u in ghosts:
            now = self.recorded(self.ghost_of[u.tag], t + 2)
            if now is not None and (u.type_id, now[0]) in MORPHS and u.distance_to(now[1]) < 6:
                u(MORPHS[u.type_id, now[0]])
                continue
            if now is None and (u.type_id, U.SIEGETANK) in MORPHS and army and u.distance_to(army) > 13:
                u(A.UNSIEGE_UNSIEGE)
                continue
            goal = now[1] if now else army
            if goal is None:
                goal = self.enemy_structures.closest_to(u).position if self.enemy_structures else self.enemy_start_locations[0]
            last, at = self.ordered.get(u.tag, (None, -9.0))
            if u.distance_to(goal) < 1.5 or t - at < 1.0 or (last is not None and last.distance_to(goal) < 2 and not u.is_idle):
                continue
            self.ordered[u.tag] = (goal, t)
            u.attack(goal)


    def fight(self, ghosts, army):
        """Good unit control for the ground units and Tempests, from the moment they meet us. Returns those who go on along their paths."""
        fighters = ghosts.filter(lambda u: (not u.is_flying or u.type_id in FLYERS) and u.type_id not in NO_FIGHTERS | SIEGERS)
        if not self.met:
            foes = self.enemy_units.filter(lambda e: e.type_id not in NO_FIGHTERS)
            self.met = any(foes.closer_than(14, u) for u in fighters) if foes else False
        if not self.met or not fighters:
            return ghosts
        goal = fighters.center.closest(Shared.bases) if Shared.bases else army or self.enemy_start_locations[0]
        flyers = fighters.of_type(FLYERS)
        self.duelist.order(fighters.tags_not_in(flyers.tags), goal, self.start_location)
        self.duelist.fly(flyers, flyers.center.closest(Shared.bases) if flyers and Shared.bases else goal, self.start_location)
        return ghosts.tags_not_in(fighters.tags)


class Restaged(BulwarkBot):
    length = 180
    offset = 0.0

    @property
    def time(self) -> float:
        return self.state.game_loop / 22.4 + self.offset

    async def on_start(self):
        self.m = Shared.moment
        if self.start_location.distance_to(Point2(self.m["start"])) > 5:
            Shared.wrong_side = True
            await self.client.leave()
            return
        await super().on_start()
        self.begun = self.reported = False
        self.wall_gone: bool | None = None
        self.first = None
        self.rows = []

    async def open_ways(self):
        """What blocks roads in a new game and is gone by now: the small mineral patches in front of the third base, which the bot mines
        away at 3:00 (on Torches 25 of our units stood at them while the others fought), and the gates in the middle of Torches."""
        self.wall_gone = False
        plan = self.third_base.plan
        wall = plan[0].mineral_wall if plan else []
        tags = [d.tag for d in self.destructables if "EXPEDITIONGATE" in d.type_id.name and self.m["t0"] >= GATES_OPEN]
        if wall and any(h.position.distance_to(plan[0].position) < 5 for h in self.townhalls):
            tags += [m.tag for m in self.mineral_field if any(m.position.distance_to(p) < 0.5 for p in wall)]
            self.wall_gone = True
        if tags:
            await self.client.debug_kill_unit(tags)

    async def on_step(self, iteration):
        if Shared.wrong_side:
            return
        m = self.m
        Shared.bases = [h.position for h in self.townhalls]
        if iteration == 1:
            for _ in range(m["upgrades"][0]):
                await self.client.debug_upgrade()
            # Only steps of 5,000 are possible: a small bank becomes the 50 minerals every game starts with.
            for _ in range(round(m["bank"][0] / 5000)):
                await self.client.debug_minerals()
        if self.wall_gone is None and self.state.game_loop >= BEGIN - 12:
            await self.open_ways()
        if self.state.game_loop < BEGIN:
            return
        if self.wall_gone and self.state.game_loop >= BEGIN + 4:
            self.third_base._path_open = True       # the map we see has the way through it by now
        if not self.begun:
            self.begun = True
            self.offset = m["t0"] - self.state.game_loop / 22.4
            self._next_stats = self.time + 5
            self.army.peak_army_supply = m["peak"] / 85
            for w in self.workers:
                w.stop()
            # Many units far from every base: an attack that is on its way home.
            away = [u for u in self.army.units() if min(u.distance_to(n) for n in self.townhalls) > 40]
            if len(away) >= 8:
                self.army.detached |= {u.tag: "strike" for u in away}
                self.army.strike.called_home()
        await super().on_step(iteration)
        if self.first is None and self.time > m["t0"] + 0.5:
            self.first = self.count()
        if self.time >= m["t0"] + 10 * (len(self.rows) + 1):
            self.rows.append(self.count())
        if self.time > m["t0"] + self.length or not self.townhalls:
            self.report("stopped" if self.townhalls else "dead")
            await self.client.leave()

    def count(self) -> dict:
        s = self.state.score
        kinds = ("army", "economy", "technology")
        return {"army": round(self.army.value(self.army.units())), "bases": self.townhalls.ready.amount, "probes": self.workers.amount,
                "lost_army": round(s.lost_minerals_army + s.lost_vespene_army),
                "lost": round(sum(getattr(s, f"lost_{r}_{k}") for r in ("minerals", "vespene") for k in kinds)),
                "killed": round(s.killed_value_units + s.killed_value_structures), "bank": self.minerals,
                "gates": self.structures({U.GATEWAY, U.WARPGATE}).amount}

    async def on_end(self, game_result):
        self.report(game_result.name)

    def report(self, how):
        if self.reported or self.first is None:
            return
        self.reported = True
        end = self.count()
        row = {k: end[k] - self.first[k] for k in ("lost_army", "lost", "killed")}
        row |= {"net": row["killed"] - row["lost"], "start": self.first, "end": end, "how": how, "ended": round(self.time - self.m["t0"]),
                "regroups": self.stats().get("regroups"), "errors": self.errors, "rows": self.rows}
        print("RESULT " + json.dumps(row), flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("moment", type=Path)
    ap.add_argument("--length", type=int, default=180, help="seconds to play on, at most what the file holds (about 210)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--save-replay", type=str)
    ap.add_argument("--skilled", action="store_true", help="the enemy steps back while reloading, focuses, pulls hurt units out")
    args = ap.parse_args()
    Shared.skilled = args.skilled
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logger.remove()     # python-sc2 logs every step
    logger.add(sys.stderr, level="ERROR")
    m = Shared.moment = pickle.loads(args.moment.read_bytes())
    Restaged.length = args.length
    # The game gives out the two places on the map, and even a fixed seed does not settle it every time: a game in which
    # Bulwark is on the wrong side stops at once (Restaged.on_start) and starts again with the other one as the host.
    for attempt in range(10):
        Shared.wrong_side = False
        random.seed(args.seed)
        host_joins_first()
        players = [(Race.Protoss, Restaged()), (RACES[m["race"]], Ghost())]
        if (attempt + args.seed) % 2:
            players.reverse()
        try:
            run_game(maps.get(m["map_file"]), [Bot(race, ai, name=role) for role, (race, ai) in zip(("host", "guest"), players)],
                     realtime=False, game_time_limit=args.length + 60, random_seed=args.seed, save_replay_as=args.save_replay)
        except (AssertionError, SystemExit):    # one of the two notices that the other has left
            pass
        if not Shared.wrong_side:
            return 0
    print("no game with Bulwark on the right side of the map")
    return 1


if __name__ == "__main__":
    sys.exit(main())
