"""Probes, army and bank, minute by minute, in our newest ladder games and in the games before them.

    python tools/ladder_numbers.py                              # the 3 newest games, and the average of the 20 before
    python tools/ladder_numbers.py --games 8 --before 40
    python tools/ladder_numbers.py --race Terran

The ladder judges what we change, but a win or a loss doesn't tell why. This shows in a minute whether production ran in a
real game as it did in our test games. A game counts for the minutes it lasted.
Replays are kept in replays/ladder/ (not in git). Needs `pip install requests s2protocol mpyq`.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import mpyq
import requests
from ladder_status import BOT_QUERY, SITE, Arena, global_id, match_row, our_tags
from replay_stats import versions  # with its stand-in for the `imp` module

FOLDER = Path(__file__).resolve().parent.parent / "replays" / "ladder"
REPLAY_QUERY = '{node(id:"%s"){... on MatchType{result{replayFile}}}}'
MEASURES = {  # what we print -> the game's names for it
    "probes": ("m_scoreValueWorkersActiveCount",),
    "army": ("m_scoreValueMineralsUsedCurrentArmy", "m_scoreValueVespeneUsedCurrentArmy"),
    "minerals banked": ("m_scoreValueMineralsCurrent",),
    "gas banked": ("m_scoreValueVespeneCurrent",),
    "minerals a minute": ("m_scoreValueMineralsCollectionRate",),
    "gas a minute": ("m_scoreValueVespeneCollectionRate",),
    "army lost": ("m_scoreValueMineralsLostArmy", "m_scoreValueVespeneLostArmy"),
    "army killed": ("m_scoreValueMineralsKilledArmy", "m_scoreValueVespeneKilledArmy"),
}

Curve = dict[tuple[str, int], float]  # (measure, minute) -> value


def replay(arena: Arena, match: int) -> Path:
    path = FOLDER / f"{match}.SC2Replay"
    if not path.exists():
        url = arena.query(REPLAY_QUERY % global_id("MatchType", match))["result"]["replayFile"]
        answer = requests.get(SITE + url[1:] if url.startswith("/") else url, timeout=60)
        answer.raise_for_status()
        path.write_bytes(answer.content)
    return path


def curve(path: Path, bot: str, minutes: range) -> Curve:
    archive = mpyq.MPQArchive(str(path))
    header = versions.latest().decode_replay_header(archive.header["user_data_header"]["content"])
    protocol = versions.build(header["m_version"]["m_baseBuild"])
    players = protocol.decode_replay_details(archive.read_file("replay.details"))["m_playerList"]
    us = 1 + [p["m_name"].decode() for p in players].index(bot)
    out: Curve = {}
    for e in protocol.decode_replay_tracker_events(archive.read_file("replay.tracker.events")):
        if e["_event"] != "NNet.Replay.Tracker.SPlayerStatsEvent":
            continue
        minute = int(e["_gameloop"] / 22.4 // 60)
        if minute not in minutes or ("probes" if e["m_playerId"] == us else "their army", minute) in out:
            continue
        for name, keys in MEASURES.items():
            value = sum(e["m_stats"][k] for k in keys)
            if e["m_playerId"] == us:
                out[name, minute] = value
            elif name == "army":
                out["their army", minute] = value
    return out


def average(curves: list[Curve]) -> Curve:
    keys = {k for c in curves for k in c}
    return {k: sum(c[k] for c in curves if k in c) / sum(k in c for c in curves) for k in keys}


def table(c: Curve, minutes: range) -> str:
    lines = []
    for name in ("probes", "army", "their army", *list(MEASURES)[2:]):
        lines.append(f"  {name:<18}" + "".join(f"{c[name, m]:>7.0f}" if (name, m) in c else "" for m in minutes))
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--games", type=int, default=3, help="this many of the newest games, one table each")
    ap.add_argument("--before", type=int, default=20, help="average over this many games before them")
    ap.add_argument("--race", help="only games against Terran, Zerg, Protoss or Random")
    ap.add_argument("--last-minute", type=int, default=12)
    ap.add_argument("--bot", type=int, default=1591)
    args = ap.parse_args()
    arena, minutes = Arena(), range(2, args.last_minute + 1)
    bot, parts = arena.pages(BOT_QUERY, global_id("BotType", args.bot), "matchParticipations")
    games = [(match_row(p, args.bot), our_tags(p)) for p in parts if p["result"]]
    games = [g for g in games if args.race is None or g[0]["race"].lower() == args.race.lower()]
    games = sorted(games, key=lambda g: g[0]["started"], reverse=True)[:args.games + args.before]
    FOLDER.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(6) as pool:
        paths = list(pool.map(lambda g: replay(arena, g[0]["id"]), games))
    curves = [curve(p, bot, minutes) for p in paths]
    print(f"{'  minute':<20}" + "".join(f"{m:>7}" for m in minutes))
    if before := curves[args.games:]:
        first, last = games[-1][0]["started"][:10], games[args.games][0]["started"][:10]
        print(f"average of the {len(before)} games before, {first} to {last}\n{table(average(before), minutes)}")
    for (m, tags), c in zip(games[:args.games], curves):
        version = next((t for t in tags if t.startswith("v_")), "no version tag")
        print(f"{m['started'][:16]}  {m['result']} {m['length']}  {m['opponent']} ({m['race']}), {m['map']}, {version}\n"
              f"{table(c, minutes)}")


if __name__ == "__main__":
    main()
