"""Where and why the army died: a report on the bot's latest ladder losses (or any replays).

    python tools/army_losses.py                      # download and review the last 3 ladder losses
    python tools/army_losses.py --last 10 --all      # the last 10 ranked games, wins too
    python tools/army_losses.py path/to/a.SC2Replay  # local replays

Reads the replay's tracker events, so StarCraft II is not needed. Needs `pip install s2protocol mpyq requests`.
What the columns mean, and what they showed on 2026-12-22, is in research/army-losses.md.
"""

from __future__ import annotations

import argparse
import math
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ladder_status  # noqa: E402
from replay_stats import mpyq, versions  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "replays" / "ladder"
COST = {"Zealot": 100, "Stalker": 175, "Sentry": 150, "Immortal": 375, "Colossus": 500, "Phoenix": 250}
NOT_ARMY = {"Phoenix"}         # guards fly alone on purpose
FIGHT_GAP = 12.0               # seconds without a death that end a fight
YOUNG = 45.0                   # a unit that dies this soon after it was made walked into the fight alone
REACH = 9.0                    # battery range 6 / cannon range 7, plus a bit

REPLAY_QUERY = """{node(id:"%s"){... on BotType{name matchParticipations(first:100%s){
  pageInfo{hasNextPage endCursor}
  edges{node{result eloChange match{databaseId started result{gameSteps replayFile} map{name}
    participant1{databaseId name playsRace{name}} participant2{databaseId name playsRace{name}}}}}}}}}"""


@dataclass
class U:
    type: str
    player: int
    x: float
    y: float
    born: float
    ready: float | None
    died: float = math.inf
    killer: str = ""
    killed_by: int = 0             # player id

    def alive(self, t: float) -> bool:
        return self.ready is not None and self.ready <= t < self.died


def read(path: Path, name: str) -> tuple[int, list[U], list[U]]:
    """(our player id, every unit, units in the order they died). x, y end up at the place of death."""
    archive = mpyq.MPQArchive(str(path))
    header = versions.latest().decode_replay_header(archive.header["user_data_header"]["content"])
    protocol = versions.build(header["m_version"]["m_baseBuild"])
    players = [p["m_name"].decode() for p in protocol.decode_replay_details(archive.read_file("replay.details"))["m_playerList"]]
    me = next((i + 1 for i, n in enumerate(players) if name.lower() in n.lower()), 1)
    units: dict[tuple[int, int], U] = {}
    deaths = []
    for e in protocol.decode_replay_tracker_events(archive.read_file("replay.tracker.events")):
        kind, t = e["_event"].rsplit(".", 1)[-1], e["_gameloop"] / 22.4
        key = (e.get("m_unitTagIndex"), e.get("m_unitTagRecycle"))
        if kind in ("SUnitBornEvent", "SUnitInitEvent"):
            units[key] = U(e["m_unitTypeName"].decode(), e["m_controlPlayerId"], e["m_x"], e["m_y"], t,
                           t if kind == "SUnitBornEvent" else None)
        elif key not in units:
            continue
        elif kind == "SUnitDoneEvent":
            units[key].ready = t
        elif kind == "SUnitTypeChangeEvent":
            units[key].type = e["m_unitTypeName"].decode()
        elif kind == "SUnitDiedEvent":
            u = units[key]
            killer = units.get((e["m_killerUnitTagIndex"], e["m_killerUnitTagRecycle"]))
            u.died, u.x, u.y, u.killer = t, e["m_x"], e["m_y"], killer.type if killer else "?"
            u.killed_by = e["m_killerPlayerId"] or 0
            deaths.append(u)
    return me, list(units.values()), deaths


def clock(t: float) -> str:
    return f"{int(t // 60)}:{int(t % 60):02d}"


def report(path: Path, title: str, name: str) -> Counter:
    me, units, deaths = read(path, name)
    ours = [u for u in deaths if u.player == me and u.type in COST and u.type not in NOT_ARMY]
    print(f"\n{title}")
    fights: list[list[U]] = []
    for u in ours:
        if fights and u.died - fights[-1][-1].died < FIGHT_GAP:
            fights[-1].append(u)
        else:
            fights.append([u])
    totals = Counter()
    for fight in fights:
        start, end = fight[0].died, fight[-1].died
        if len(fight) < 3:
            continue
        x, y = sum(u.x for u in fight) / len(fight), sum(u.y for u in fight) / len(fight)
        bases = [u for u in units if u.player == me and u.type == "Nexus" and u.alive(start - 1)]
        base = min((math.dist((x, y), (b.x, b.y)) for b in bases), default=math.nan)
        had = Counter(u.type for u in units if u.player == me and u.type in COST and u.type not in NOT_ARMY and u.alive(start - 1))
        theirs = sum(1 for u in deaths if u.player not in (0, me) and u.killed_by == me
                     and start - 5 <= u.died <= end + 5 and u.type not in ("MULE", "Drone", "SCV", "Probe", "Broodling"))
        print(f"  {clock(start)}-{clock(end)}  at ({x:.0f},{y:.0f}), {base:.0f} from our nearest base: lost "
              f"{dict(Counter(u.type for u in fight))} = {sum(COST[u.type] for u in fight)}, killed {theirs}")
        print(f"      started with {dict(had)}; killed by {dict(Counter(u.killer for u in fight).most_common(4))}")
    static = [u for u in units if u.player == me and u.type in ("ShieldBattery", "PhotonCannon")]
    for u in ours:
        totals["deaths"] += 1
        totals["no battery or cannon in reach"] += not any(
            s.alive(u.died) and math.dist((u.x, u.y), (s.x, s.y)) < REACH for s in static)
        totals[f"younger than {YOUNG:.0f} s"] += u.died - u.born < YOUNG
        totals["sentries"] += u.type == "Sentry"
    summary(totals)
    return totals


def summary(totals: Counter) -> None:
    n = totals["deaths"]
    if n:
        print("  " + ", ".join([f"{n} army units lost"] + [f"{v * 100 // n}% {k}" for k, v in totals.items() if k != "deaths"]))


def download(bot_id: int, last: int, wins_too: bool) -> list[tuple[Path, str]]:
    arena = ladder_status.Arena()
    _, parts = arena.pages(REPLAY_QUERY, ladder_status.global_id("BotType", bot_id), "matchParticipations")
    games = []
    for p in parts:
        replay = (p["match"]["result"] or {}).get("replayFile")
        if p["result"] and replay and (wins_too or p["result"] == "LOSS"):
            games.append((ladder_status.match_row(p, bot_id), replay))
    games.sort(key=lambda g: g[0]["started"], reverse=True)
    out = []
    CACHE.mkdir(parents=True, exist_ok=True)
    for row, url in games[:last]:
        path = CACHE / f"{row['id']}.SC2Replay"
        if not path.exists():
            resp = arena.http.get(url if url.startswith("http") else ladder_status.SITE.rstrip("/") + url, timeout=60)
            resp.raise_for_status()
            path.write_bytes(resp.content)
        out.append((path, f"{row['result']} {row['length']} vs {row['opponent']} ({row['race']}), {row['map']}, "
                          f"{row['started'][:16]}"))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("replays", nargs="*", type=Path)
    ap.add_argument("--last", type=int, default=3)
    ap.add_argument("--all", action="store_true", help="include wins")
    ap.add_argument("--bot", type=int, default=1591)
    ap.add_argument("--name", default="Bulwark", help="our player name in local replays")
    args = ap.parse_args()
    games = [(p, p.name) for p in args.replays] or download(args.bot, args.last, args.all)
    total = Counter()
    for path, title in games:
        total.update(report(path, title, args.name))
    if len(games) > 1:
        print(f"\nAll {len(games)} games")
        summary(total)


if __name__ == "__main__":
    main()
