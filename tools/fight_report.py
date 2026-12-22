"""How well do our stalkers fight in a replay? Shots fired, share in range, and steps back that achieved nothing.

    python tools/fight_report.py game.SC2Replay --start 12:20 --end 13:10
    python tools/fight_report.py game.SC2Replay --start 9:00 --end 20:00 --player 1

Plays the replay back through StarCraft II, so the installed version must match the replay's
(AI Arena games are 4.10, the Linux version in BOT.md).
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from s2clientprotocol import sc2api_pb2 as sc_pb
from sc2.controller import Controller
from sc2.data import Race
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.main import run_replay
from sc2.bot_ai import BotAI

WORKERS = {U.SCV, U.DRONE, U.PROBE, U.MULE}
STALKER_COOLDOWN = 1.34  # seconds between shots


def seconds(text: str) -> float:
    m, s = text.split(":")
    return int(m) * 60 + float(s)


def reach(enemy, ours) -> float:
    return enemy.ground_range + enemy.radius + ours.radius


class FightReport(BotAI):
    def __init__(self, start: float, end: float) -> None:
        super().__init__()
        self.t0, self.t1 = start, end
        self.last: dict[int, tuple] = {}
        self.rows: dict[int, Counter] = {}
        self.enemies: dict[int, Counter] = {}
        self.done = False

    # python-sc2 leaves the race unset for replays and then crashes on it.
    race = property(lambda self: Race.Protoss, lambda self, value: None)

    async def on_start(self) -> None:
        self.client.game_step = 112

    async def on_step(self, iteration: int) -> None:
        if self.time < self.t0 - 6 or self.done:
            return
        self.client.game_step = 4
        if self.time > self.t1:
            self.done = True
            await self.client.leave()
            return
        stalkers = self.units(U.STALKER)
        foes = self.enemy_units.filter(lambda e: (e.can_attack or e.type_id == U.WIDOWMINEBURROWED)
                                       and e.type_id not in WORKERS and not e.is_snapshot)
        row = self.rows.setdefault(int(self.time // 5) * 5, Counter())
        seen = self.enemies.setdefault(int(self.time // 5) * 5, Counter())
        for name, n in Counter(e.type_id.name for e in foes).items():
            seen[name] = max(seen[name], n)
        now = {}
        for s in stalkers:
            near = foes.closer_than(15, s)
            before = self.last.get(s.tag)
            now[s.tag] = (s.weapon_cooldown, s.position, {e.tag: e.distance_to(s) <= reach(e, s) for e in near})
            if not near:
                continue
            row["engaged"] += 1
            row["in_range"] += any(s.target_in_range(e) for e in near)
            if before is None:
                continue
            row["shots"] += s.weapon_cooldown > before[0]
            closest = near.closest_to(s)
            back = closest.distance_to(s.position) - closest.distance_to(before[1])
            if back > 0.25 and s.position.distance_to(before[1]) > 0.25:
                row["back"] += 1
                hit_before, hit_now = any(before[2].values()), any(now[s.tag][2].values())
                row["back_still_hit"] += hit_now
                row["back_escaped"] += hit_before and not hit_now
        row["samples"] += 1
        self.last = now

    def print(self) -> None:
        print("time   stalkers  in range  shots/possible  stepping back  ...still in enemy range   enemy units in view")
        total = Counter()
        for t, r in sorted(self.rows.items()):
            total += r
            if r["engaged"]:
                self.line(f"{t // 60}:{t % 60:02d}", r, ", ".join(f"{n} {k.lower()}" for k, n in self.enemies[t].most_common(6)))
        if total["engaged"]:
            self.line("all", total, "")

    def line(self, label: str, r: Counter, note: str) -> None:
        possible = r["engaged"] * 4 / 22.4 / STALKER_COOLDOWN
        print(f"{label:<6}{r['engaged'] / max(r['samples'], 1):>9.1f}{r['in_range'] / r['engaged']:>10.0%}{r['shots'] / possible:>16.0%}"
              f"{r['back'] / r['engaged']:>15.0%}{r['back_still_hit'] / max(r['back'], 1):>26.0%}   {note}")


async def start_replay_anywhere(self, replay_path: str, realtime: bool, observed_id: int = 0):
    """python-sc2 only opens replays from one folder on Linux; the client itself takes any full path."""
    options = sc_pb.InterfaceOptions(raw=True, score=True, show_cloaked=True, raw_affects_selection=True)
    request = sc_pb.RequestStartReplay(replay_path=replay_path, observed_player_id=observed_id,
                                       realtime=realtime, options=options)
    result = await self._execute(start_replay=request)
    if result.start_replay.HasField("error"):
        raise RuntimeError(f"replay refused: {result.start_replay.error} {result.start_replay.error_details}")
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("replay")
    ap.add_argument("--start", default="0:00")
    ap.add_argument("--end", default="60:00")
    ap.add_argument("--player", type=int, default=1, help="which player is Bulwark (1 or 2)")
    args = ap.parse_args()
    report = FightReport(seconds(args.start), seconds(args.end))
    path = Path(args.replay).resolve()
    Controller.start_replay = start_replay_anywhere
    try:
        run_replay(report, replay_path=str(path), observed_id=args.player)
    finally:
        report.print()


if __name__ == "__main__":
    main()
