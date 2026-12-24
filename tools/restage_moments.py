"""Cut the moments after a lost fight out of ladder replays, for tools/restage.py. Needs StarCraft II.

    python tools/restage_moments.py --last 60 --out /tmp/moments
    python tools/restage_moments.py --at replays/ladder/5225812.SC2Replay 592 --out /tmp/moments    # any other moment

A moment is when at least 1,000 resources and 35% of our army died within 40 seconds, we killed less than 60% of that,
what is left is worth at most 65% of their army, and we still have two bases and 30 probes: lost fight, playable
position. At most one per 100 seconds of a game. Writes one file per moment and prints a list.
"""

from __future__ import annotations

import argparse
import asyncio
import pickle
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import army_losses  # noqa: E402
from loguru import logger  # noqa: E402
from replay_stats import mpyq, versions  # noqa: E402
from s2clientprotocol import data_pb2  # noqa: E402
from s2clientprotocol import sc2api_pb2 as sc  # noqa: E402
from sc2.ids.unit_typeid import UnitTypeId as U  # noqa: E402
from sc2.sc2process import SC2Process  # noqa: E402

LENGTH = 215        # seconds of the enemy's movements to keep
STEP = 11           # game loops between two looks
COST = {"Marine": 50, "Marauder": 125, "Reaper": 100, "Ghost": 275, "Hellion": 100, "HellionTank": 100, "SiegeTank": 275,
        "SiegeTankSieged": 275, "Cyclone": 200, "WidowMine": 100, "WidowMineBurrowed": 100, "Thor": 500, "ThorAP": 500,
        "VikingFighter": 225, "VikingAssault": 225, "Medivac": 200, "Liberator": 275, "LiberatorAG": 275, "Banshee": 250,
        "Raven": 250, "Battlecruiser": 700, "Zergling": 25, "ZerglingBurrowed": 25, "Baneling": 50, "Roach": 100,
        "RoachBurrowed": 100, "Ravager": 200, "Hydralisk": 150, "LurkerMP": 300, "LurkerMPBurrowed": 300, "Mutalisk": 200,
        "Corruptor": 250, "BroodLord": 550, "Ultralisk": 500, "Infestor": 250, "SwarmHostMP": 175, "Viper": 300, "Zealot": 100,
        "Stalker": 175, "Sentry": 150, "Immortal": 375, "Colossus": 500, "Archon": 450, "HighTemplar": 200, "DarkTemplar": 250,
        "Adept": 125, "Disruptor": 300, "Tempest": 425, "VoidRay": 400, "Oracle": 300, "Carrier": 600, "Phoenix": 250}
OUR_ARMY = {"Zealot", "Stalker", "Sentry", "Immortal", "Colossus", "Archon", "HighTemplar"}
HALLS = {"Nexus", "Hatchery", "Lair", "Hive", "CommandCenter", "OrbitalCommand", "PlanetaryFortress"}
PLAIN = {U.OBSERVERSIEGEMODE: U.OBSERVER, U.WARPPRISMPHASING: U.WARPPRISM}
NOT_OURS = {U.INTERCEPTOR, U.ADEPTPHASESHIFT, U.ORACLESTASISTRAP}


def tracker(path: Path, me: int) -> tuple[list, list, list[str], str]:
    archive = mpyq.MPQArchive(str(path))
    header = versions.latest().decode_replay_header(archive.header["user_data_header"]["content"])
    protocol = versions.build(header["m_version"]["m_baseBuild"])
    banks, levels = [], []
    for e in protocol.decode_replay_tracker_events(archive.read_file("replay.tracker.events")):
        kind, t = e["_event"].rsplit(".", 1)[-1], e["_gameloop"] / 22.4
        if kind == "SPlayerStatsEvent" and e["m_playerId"] == me:
            banks.append((t, e["m_stats"]["m_scoreValueMineralsCurrent"], e["m_stats"]["m_scoreValueVespeneCurrent"]))
        elif kind == "SUpgradeEvent" and b"Level" in e["m_upgradeTypeName"]:
            levels.append((t, e["m_playerId"]))
    details = protocol.decode_replay_details(archive.read_file("replay.details"))
    return banks, levels, [p["m_race"].decode() for p in details["m_playerList"]], details["m_title"].decode()


class Game:
    """What both sides had, lost and killed at any time of a replay."""

    def __init__(self, path: Path, title: str) -> None:
        self.path, self.title = path, title
        self.me, self.units, self.deaths = army_losses.read(path, "Bulwark")
        self.end = max((u.died for u in self.deaths), default=0.0)
        self.lost_at = [(u.died, COST[u.type]) for u in self.deaths if u.player == self.me and u.type in OUR_ARMY]
        self.kill_at = [(u.died, COST.get(u.type, 0)) for u in self.deaths
                        if u.player not in (0, self.me) and u.killed_by == self.me]

    def army(self, t: float, ours: bool) -> int:
        return sum(COST.get(u.type, 0) for u in self.units
                   if u.alive(t) and (u.player == self.me and u.type in OUR_ARMY if ours else u.player not in (0, self.me)))

    def state(self, t: float) -> dict:
        own = [u for u in self.units if u.player == self.me]
        return {"army": self.army(t, True), "enemy": self.army(t, False), "bases": sum(u.type == "Nexus" and u.alive(t) for u in own),
                "probes": sum(u.type == "Probe" and u.alive(t) for u in own)}

    def moment(self, t: float) -> dict:
        """Everything a moment file holds that is not a position."""
        me, now = self.me, self.state(t + 0.05)
        banks, levels, races, _ = tracker(self.path, me)
        n = [sum(p == who and s <= t for s, p in levels) for who in (me, 3 - me)]
        later = self.state(t + 180) | {"lost": sum(c for s, c in self.lost_at if t < s <= t + 180),
                                       "killed": sum(c for s, c in self.kill_at if t < s <= t + 180)}
        return {"title": self.title, "me": me, "t0": t, "lost": sum(c for s, c in self.lost_at if t - 40 < s <= t),
                "killed": sum(c for s, c in self.kill_at if t - 40 < s <= t), "before": self.army(t - 40, True), "now": now,
                "real_later": later, "bank": next((m, g) for s, m, g in reversed(banks) if s <= t), "race": races[2 - me],
                "map_file": self.title.split(", ")[-2],
                # Blink, Charge and level 1 from the first one on, as nearly every game has by then; 0 before 6:00.
                "upgrades": [0 if t < 360 else 1 if k < 4 else 2 if k < 7 else 3 for k in n],
                "peak": max(self.army(s, True) for s in range(60, int(t), 5))}


def find(path: Path, title: str) -> list[dict]:
    """The moments after a lost fight."""
    g = Game(path, title)
    out: list[dict] = []
    for t, _ in g.lost_at:
        if t < 300 or t > g.end - 30 or (out and t - out[-1]["t0"] < 100):
            continue
        lost = sum(c for s, c in g.lost_at if t - 40 < s <= t)
        killed = sum(c for s, c in g.kill_at if t - 40 < s <= t)
        now = g.state(t + 0.05)
        if (lost < 1000 or lost < 0.35 * g.army(t - 40, True) or killed >= 0.6 * lost or now["army"] > 0.65 * now["enemy"]
                or now["bases"] < 2 or now["probes"] < 30):
            continue
        out.append(g.moment(t))
    return out


async def cut(path: Path, moments: list[dict], out: Path, first: int) -> None:
    async with SC2Process() as ctl:
        async def ask(**request):
            return await ctl._execute(**request)

        me = moments[0]["me"]
        await ask(start_replay=sc.RequestStartReplay(replay_data=path.read_bytes(), observed_player_id=me, disable_fog=True,
                                                     options=sc.InterfaceOptions(raw=True, score=False, show_cloaked=True)))
        types = (await ask(data=sc.RequestData(unit_type_id=True))).data.units
        building = {u.unit_id for u in types if data_pb2.Structure in u.attributes}
        name = {u.unit_id: u.name for u in types}
        raw = (await ask(observation=sc.RequestObservation())).observation.observation.raw_data.units
        start = next((u.pos.x, u.pos.y) for u in raw if u.owner == me and name[u.unit_type] == "Nexus")
        loop = 0
        looks: dict[int, list] = {i: [] for i in range(len(moments))}
        times = [m["t0"] for m in moments]
        while loop / 22.4 < times[-1] + LENGTH:
            # Always small steps with a look after each: after a jump of 2,000 loops 19 of 42 enemy units were missing for good.
            await ask(step=sc.RequestStep(count=STEP))
            answer = (await ask(observation=sc.RequestObservation())).observation
            loop = answer.observation.game_loop
            for i, t0 in enumerate(times):
                if t0 <= loop / 22.4 <= t0 + LENGTH:
                    looks[i].append((loop / 22.4 - t0, [u for u in answer.observation.raw_data.units if u.owner in (1, 2)]))
            if answer.player_result:
                break
    for i, m in enumerate(moments):
        m |= {"start": start, **pack(looks[i], me, name, building)}
        seen = sum(COST[{v.upper(): v for v in COST}[path[0][1]]] for path in m["ghosts"].values() if path[0][0] < 1)
        if abs(seen - m["now"]["enemy"]) > 0.1 * m["now"]["enemy"] + 200:
            print(f"careful: {seen} of their army in place, the replay's statistics say {m['now']['enemy']}", flush=True)
        target = out / f"{first + i:02d}.pkl"
        target.write_bytes(pickle.dumps(m))
        print(f"{target.name}  {army_losses.clock(m['t0'])}  {m['now']} -> really {m['real_later']}  bank {m['bank']}  {m['title']}", flush=True)


def pack(looks: list, me: int, name: dict, building: set) -> dict:
    ours = [u for u in looks[0][1] if u.owner == me]
    out = {"structures": [], "units": [], "probes": [], "their_townhalls": [], "ghosts": {}}
    for u in ours:
        kind, spot = U(u.unit_type), (round(u.pos.x, 2), round(u.pos.y, 2))
        if u.is_hallucination or kind in NOT_OURS:
            continue
        if u.unit_type in building:
            if u.build_progress >= 0.5:
                out["structures"].append((kind.name, *spot))
        elif kind is U.PROBE:
            out["probes"].append(spot)
        elif u.build_progress >= 1:
            out["units"].append((PLAIN.get(kind, kind).name, *spot))
    out["their_townhalls"] = [(U(u.unit_type).name, u.pos.x, u.pos.y) for u in looks[0][1]
                              if u.owner != me and name[u.unit_type] in HALLS and u.build_progress >= 1]
    for t, units in looks:
        for u in units:
            if u.owner != me and name[u.unit_type] in COST and u.build_progress >= 1 and not u.is_hallucination:
                out["ghosts"].setdefault(u.tag, []).append((round(t, 2), U(u.unit_type).name, round(u.pos.x, 1), round(u.pos.y, 1)))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--last", type=int, default=60, help="how many ladder games to look at")
    ap.add_argument("--bot", type=int, default=1591)
    ap.add_argument("--out", type=Path, default=ROOT / "replays" / "moments")
    ap.add_argument("--first", type=int, default=0, help="number of the first file, with --at")
    ap.add_argument("--list", action="store_true", help="only list the moments, without StarCraft II")
    ap.add_argument("--part", type=int, nargs=2, default=(0, 1), metavar=("I", "N"), help="do every N-th game, starting at I (to run several at once)")
    ap.add_argument("--at", nargs="+", metavar=("REPLAY", "SECONDS"), help="cut these moments out of this replay instead")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    logger.remove()     # python-sc2 logs every request and answer
    if args.at:
        path = Path(args.at[0])
        title = next(t for p, t in army_losses.download(args.bot, args.last, True) if Path(p).name == path.name)
        game = Game(path, title)
        asyncio.run(cut(path, [game.moment(float(t)) for t in sorted(args.at[1:], key=float)], args.out, args.first))
        return 0
    first = 0
    for game, (path, title) in enumerate(reversed(army_losses.download(args.bot, args.last, True))):
        moments = find(path, title)
        if args.list:
            for i, m in enumerate(moments):
                print(first + i, army_losses.clock(m["t0"]), m["now"], "->", m["real_later"], m["title"])
        elif moments and game % args.part[1] == args.part[0] and not (args.out / f"{first + len(moments) - 1:02d}.pkl").exists():
            asyncio.run(cut(path, moments, args.out, first))
        first += len(moments)
    return 0


if __name__ == "__main__":
    sys.exit(main())
