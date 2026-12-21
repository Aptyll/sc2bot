"""Both players' economy at 3, 6 and 10 minutes, read from the replays of a batch.

    python tools/replay_stats.py replays/e_base_logs replays/e_block_logs

The bot only sees what it scouts; the replay's tracker events have the enemy's real worker count,
mineral income and supply. That is how an opening's cost to the enemy is measured.
Needs `pip install s2protocol mpyq`.
"""

from __future__ import annotations

import importlib.util
import os
import re
import sys
import types
from collections import defaultdict
from pathlib import Path

# s2protocol still imports the `imp` module, which Python 3.12 removed. A two-function stand-in is enough.
if "imp" not in sys.modules:
    _imp = types.ModuleType("imp")

    def _find_module(name, paths):
        path = os.path.join(paths[0], name + ".py")
        return open(path), path, None

    def _load_module(name, fp, path, _desc):
        fp.close()
        spec = importlib.util.spec_from_file_location("s2protocol.versions." + name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    _imp.find_module, _imp.load_module = _find_module, _load_module
    sys.modules["imp"] = _imp

import mpyq  # noqa: E402
from s2protocol import versions  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MINUTES = (3, 6, 10)


def stats(replay: Path) -> dict[tuple[int, int], tuple[int, int, int]]:
    """(player, minute) -> (workers, mineral income, supply)."""
    archive = mpyq.MPQArchive(str(replay))
    header = versions.latest().decode_replay_header(archive.header["user_data_header"]["content"])
    protocol = versions.build(header["m_version"]["m_baseBuild"])
    out = {}
    for e in protocol.decode_replay_tracker_events(archive.read_file("replay.tracker.events")):
        if e["_event"] != "NNet.Replay.Tracker.SPlayerStatsEvent":
            continue
        minute = e["_gameloop"] / 22.4 / 60
        for m in MINUTES:
            if (e["m_playerId"], m) not in out and minute >= m:
                s = e["m_stats"]
                out[(e["m_playerId"], m)] = (s["m_scoreValueWorkersActiveCount"],
                                             s["m_scoreValueMineralsCollectionRate"],
                                             s["m_scoreValueFoodUsed"] // 4096)
    return out


def report(log_dir: Path) -> None:
    by_race = defaultdict(list)
    for log in sorted(log_dir.glob("*.log")):
        m = re.search(r"Replay: (\S+\.SC2Replay)", log.read_text(errors="ignore"))
        if not m or not (ROOT / m.group(1)).exists():
            continue
        race = log.stem.split("-")[-1]
        by_race[race].append(stats(ROOT / m.group(1)))
    print(f"\n== {log_dir}")
    print("  race     min   bot workers/income/supply   enemy workers/income/supply   (n)")
    for race, games in sorted(by_race.items()):
        for minute in MINUTES:
            rows = [(g[(1, minute)], g[(2, minute)]) for g in games if (1, minute) in g and (2, minute) in g]
            if not rows:
                continue
            avg = [[sum(r[p][i] for r in rows) / len(rows) for i in range(3)] for p in (0, 1)]
            print(f"  {race:<8} {minute:>3}   {avg[0][0]:>6.0f} {avg[0][1]:>7.0f} {avg[0][2]:>5.0f}"
                  f"          {avg[1][0]:>6.0f} {avg[1][1]:>7.0f} {avg[1][2]:>5.0f}        ({len(rows)})")


if __name__ == "__main__":
    for d in sys.argv[1:]:
        report(Path(d))
