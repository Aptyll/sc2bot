"""Play many bot vs built-in AI games in parallel and summarize the results.

    python tools/batch.py --difficulty VeryHard --races zerg terran protoss --maps AcropolisLE ThunderbirdLE --games 2 --parallel 3

Each game appends a JSON line to the --out file (see BulwarkBot.on_end); a summary is printed at the end.
Needs StarCraft II (set SC2PATH if it is not in the default place).
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def play(map_name: str, race: str, difficulty: str, out: str, time_limit: int, log_dir: Path, idx: int,
         extra_env: dict | None = None, ai_build: str = "RandomBuild", seed: int | None = None) -> str:
    env = dict(os.environ, BULWARK_STATS=out, **(extra_env or {}))
    log = log_dir / f"{idx:03d}-{map_name}-{race}.log"
    cmd = [sys.executable, "run.py", "--map", map_name, "--race", race, "--difficulty", difficulty,
           "--time-limit", str(time_limit), "--debug", "--ai-build", ai_build]
    if seed is not None:
        cmd += ["--seed", str(seed)]
        env["PYTHONHASHSEED"] = "0"  # set order must repeat too
    with open(log, "w") as f:
        proc = subprocess.run(cmd, cwd=ROOT, env=env, stdout=f, stderr=subprocess.STDOUT, timeout=time_limit + 900)
    return f"{map_name} vs {race}: exit {proc.returncode} ({log.name})"


def summarize(out: str) -> None:
    path = Path(out)
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []
    by = defaultdict(lambda: defaultdict(int))
    for r in rows:
        by[r["enemy_race"]][r["result"]] += 1
    print(f"\n{len(rows)} games")
    for race, res in sorted(by.items(), key=lambda kv: str(kv[0])):
        total = sum(res.values())
        print(f"  vs {race}: {res.get('Victory', 0)}/{total} wins  {dict(res)}")
    for r in rows:
        f = r["final"]
        print(f"  {r['map']:<22} {str(r['enemy_race']):<8} {r['result']:<8} {r['time']//60:>2}:{r['time']%60:02d}"
              f"  workers {f['workers']:>2} bases {f['bases']} supply {f['supply']:>3} killed {f['killed']:>6} lost {f['lost']:>6} read {f['read']}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--maps", nargs="+", default=["AcropolisLE"])
    ap.add_argument("--races", nargs="+", default=["zerg", "terran", "protoss"])
    ap.add_argument("--difficulty", default="VeryHard", help="VeryHard is the in-game Elite AI")
    ap.add_argument("--ai-build", default="RandomBuild", help="built-in AI build: Rush, Timing, Power, Macro, Air")
    ap.add_argument("--games", type=int, default=1, help="games per map/race pair")
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--time-limit", type=int, default=30 * 60)
    ap.add_argument("--seed", type=int, help="game n of each map/race pair uses seed+n: run two versions with the same "
                                             "seed and their games only differ from where the versions do")
    ap.add_argument("--out", default="replays/batch.jsonl")
    ap.add_argument("--summary-only", action="store_true")
    ap.add_argument("--env", nargs="*", default=[], help="KEY=VALUE pairs for the bot, e.g. BULWARK_HARASS=1")
    ap.add_argument("--log-dir", default="replays/logs")
    args = ap.parse_args()
    if not args.summary_only:
        log_dir = ROOT / args.log_dir
        extra_env = dict(kv.split("=", 1) for kv in args.env)
        log_dir.mkdir(parents=True, exist_ok=True)
        jobs = list(itertools.product(args.maps, args.races, range(args.games)))
        with ThreadPoolExecutor(args.parallel) as pool:
            futures = [pool.submit(play, m, r, args.difficulty, str(ROOT / args.out), args.time_limit, log_dir, i, extra_env, args.ai_build,
                                   None if args.seed is None else args.seed + n)
                       for i, (m, r, n) in enumerate(jobs)]
            for fut in futures:
                print(fut.result(), flush=True)
    summarize(str(ROOT / args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
