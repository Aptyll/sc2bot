"""Early-game scorecard: average key numbers at 3, 6, 10 and 15 minutes over batch result files.

    python tools/scorecard.py replays/base.jsonl replays/harass.jsonl

Compare variants side by side. The first 15 minutes are what we optimize (Noah, 2026-12-21).
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

CHECKPOINTS = [180, 360, 600, 900]
FIELDS = ["workers", "income_m", "income_g", "collected", "army_supply", "army_value",
          "enemy_workers_killed", "probes_lost", "killed", "lost", "enemy_types_seen"]


def at(timeline: list[dict], t: int) -> dict | None:
    rows = [r for r in timeline if r["t"] <= t + 5]
    return rows[-1] if rows and rows[-1]["t"] >= t - 5 else None


def load(path: str) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def report(path: str) -> None:
    games = load(path)
    print(f"\n== {path}: {len(games)} games")
    by_race = defaultdict(list)
    for g in games:
        by_race[g["enemy_race"]].append(g)
    for race, gs in sorted(by_race.items(), key=lambda kv: str(kv[0])):
        res = defaultdict(int)
        for g in gs:
            res["dead" if g["result"] == "Defeat" else "alive"] += 1
        nat = [g["final"].get("enemy_nat_at") for g in gs if g["final"].get("enemy_nat_at")]
        print(f"  vs {race} ({len(gs)}): {dict(res)}; enemy natural seen at avg "
              f"{(sum(nat) / len(nat)) if nat else float('nan'):.0f}s ({len(nat)} games)")
        print("    " + "min".ljust(5) + "".join(f.replace("enemy_", "e_")[:11].rjust(12) for f in FIELDS))
        for t in CHECKPOINTS:
            rows = [r for r in (at(g["timeline"], t) for g in gs) if r is not None]
            if not rows:
                continue
            avg = {f: sum(r.get(f, 0) or 0 for r in rows) / len(rows) for f in FIELDS}
            print(f"    {t // 60:<5}" + "".join(f"{avg[f]:>12.0f}" for f in FIELDS) + f"   (n={len(rows)})")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        report(p)
