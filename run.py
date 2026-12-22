"""Launch the bot.

    python run.py --list-maps                       # show maps found in your StarCraft II Maps folder
    python run.py --human --map "MapName"           # YOU vs the bot (you play Random, real time)
    python run.py --map "MapName"                   # bot vs built-in AI (fast, for testing)
    python run.py --map "MapName" --race zerg --difficulty CheatInsane --realtime

Replays are saved to replays/ (ignored by git).
"""

from __future__ import annotations

import argparse
import logging
import os
import random
import sys
import time
from pathlib import Path

from sc2 import maps
from sc2.data import AIBuild, Difficulty, Race
from sc2.main import run_game
from sc2.paths import Paths
from sc2.player import Bot, Computer, Human

from bot.main import BulwarkBot

RACES = {"random": Race.Random, "zerg": Race.Zerg, "terran": Race.Terran, "protoss": Race.Protoss}


def available_maps() -> list[str]:
    root = Paths.MAPS
    if not root.exists():
        return []
    return sorted(p.stem for p in root.rglob("*.SC2Map"))


def main() -> int:
    ap = argparse.ArgumentParser(description="Run the Bulwark Protoss bot.")
    ap.add_argument("--map", help="map name, as shown by --list-maps")
    ap.add_argument("--list-maps", action="store_true", help="list maps in your StarCraft II Maps folder")
    ap.add_argument("--human", action="store_true", help="play against the bot yourself")
    ap.add_argument("--race", default="random", choices=RACES, help="race of the human or computer opponent")
    ap.add_argument("--difficulty", default="VeryHard", help="built-in AI difficulty, e.g. Hard, VeryHard, CheatInsane")
    ap.add_argument("--ai-build", default="RandomBuild", help="built-in AI build: RandomBuild, Rush, Timing, Power, Macro, Air")
    ap.add_argument("--realtime", action="store_true", help="bot vs computer at normal game speed")
    ap.add_argument("--time-limit", type=int, default=None, help="end bot vs computer games after this many game seconds")
    ap.add_argument("--seed", type=int, default=None, help="fixed random seed: same enemy AI choices and start positions")
    ap.add_argument("--debug", action="store_true", help="print the bot's decisions (build reads, expansions...)")
    args = ap.parse_args()

    logging.basicConfig(
        level=logging.INFO if args.debug or args.human else logging.WARNING,
        format="%(message)s",
    )

    if args.list_maps:
        found = available_maps()
        if not found:
            print(f"No maps found in {Paths.MAPS}. Download the ladder map pack and unzip it there.")
            return 1
        print("\n".join(found))
        return 0

    if not args.map:
        found = available_maps()
        if not found:
            print(f"No maps found in {Paths.MAPS}. See README: download the ladder map pack.")
            return 1
        args.map = found[0]
        print(f"No --map given, using {args.map}")

    Path("replays").mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    replay = f"replays/{stamp}-{os.getpid()}-{args.map}-{'human' if args.human else args.race}.SC2Replay"
    bot = Bot(Race.Protoss, BulwarkBot(), name=BulwarkBot.NAME)

    if args.human:
        # The human is player 1 and gets the normal game window; the bot plays in a second window.
        players = [Human(RACES[args.race], name="Challenger"), bot]
        result = run_game(maps.get(args.map), players, realtime=True, save_replay_as=replay)
    else:
        random.seed(args.seed)  # the bot itself picks warp-in spots at random
        difficulty = getattr(Difficulty, args.difficulty)
        players = [bot, Computer(RACES[args.race], difficulty, ai_build=AIBuild[args.ai_build])]
        result = run_game(
            maps.get(args.map), players, realtime=args.realtime, save_replay_as=replay,
            game_time_limit=args.time_limit, random_seed=args.seed,
        )
    print(f"Result: {result}. Replay: {replay}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
