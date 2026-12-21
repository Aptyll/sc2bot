"""Play ladder-style matches the way AI Arena starts bots, inside AI Arena's own bot image.

Each bot is launched from its unzipped ladder folder as `python run.py --GamePort ... --StartPort ...
--LadderServer ... --OpponentId ...`, through python-sc2's BotProcess, so this checks the zip layout,
the ladder argument handling and the vendored imports under the ladder's Python and packages.

    docker run --rm -v <bots>:/bots -v <StarCraftII>:/root/StarCraftII -v <repo>/ladder:/tools \
        aiarena/arenaclient-bot:v0.8.0 python /tools/local_match.py --map AcropolisLE \
        --bot /bots/Bulwark:P --opponent /bots/Bulwark:P

`--opponent computer:Random:VeryHard` plays the built-in AI instead of a second bot process.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

RACE = {"P": "Protoss", "T": "Terran", "Z": "Zerg", "R": "Random"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", required=True)
    ap.add_argument("--bot", required=True, help="path:race of the first bot's unzipped folder")
    ap.add_argument("--opponent", required=True, help="path:race, or computer:Race:Difficulty")
    ap.add_argument("--time-limit", type=int, default=30 * 60, help="game seconds before a tie")
    args = ap.parse_args()

    bot_path, bot_race = args.bot.rsplit(":", 1)
    sys.path.insert(0, bot_path)  # use the bot's vendored python-sc2 for the match runner too
    from sc2 import maps
    from sc2.data import Difficulty, Race
    from sc2.main import GameMatch, run_multiple_games
    from sc2.player import BotProcess, Computer

    def process(path: str, race: str, name: str) -> BotProcess:
        log = Path(path) / f"{name}.log"
        return BotProcess(path, ["python", "run.py"], getattr(Race, RACE[race]), name=name, stdout=str(log))

    players = [process(bot_path, bot_race, Path(bot_path).name)]
    if args.opponent.startswith("computer:"):
        _, race, diff = args.opponent.split(":")
        players.append(Computer(getattr(Race, race), getattr(Difficulty, diff)))
    else:
        opp_path, opp_race = args.opponent.rsplit(":", 1)
        players.append(process(opp_path, opp_race, Path(opp_path).name + "_opp"))

    match = GameMatch(maps.get(args.map), players, realtime=False, game_time_limit=args.time_limit)
    results = run_multiple_games([match])
    print("RESULT", {str(p): str(r) for p, r in (results[0].items() if results else [])}, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
