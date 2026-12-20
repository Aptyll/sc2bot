"""Double-click launcher: play against the bot.

This is the entry point of the Windows Bulwark.exe (built by
.github/workflows/release.yml). It finds StarCraft II, asks for a map and your
race, and starts a real-time game: you in one StarCraft II window, the bot in
another. Plain Python works too: `python play.py`.

    python play.py --self-test     # check that everything is bundled, no game needed
"""

from __future__ import annotations

import logging
import os
import sys
import time
from pathlib import Path

RACE_CHOICES = [("Random", "random"), ("Protoss", "protoss"), ("Terran", "terran"), ("Zerg", "zerg")]
MAPS_HELP = "https://github.com/Blizzard/s2client-proto#map-packs"


def pause(msg: str = "Press Enter to close this window.") -> None:
    try:
        input(f"\n{msg}")
    except EOFError:
        pass


def self_test() -> int:
    from sc2.data import Race  # noqa: F401
    from sc2.main import run_game  # noqa: F401
    from sc2.player import Bot, Human  # noqa: F401

    from bot.main import BulwarkBot

    BulwarkBot()
    print("Bulwark self-test OK")
    return 0


def find_sc2():
    """Return python-sc2's Paths, or None with a friendly message if StarCraft II isn't found."""
    from sc2.paths import Paths

    try:
        _ = Paths.EXECUTABLE
    except SystemExit:
        print("Could not find StarCraft II.")
        print("Install it through Battle.net, start it once, close it, and run this again.")
        print("If it is installed somewhere unusual, set the SC2PATH environment variable to its folder.")
        return None
    return Paths


def find_maps(maps_dir: Path) -> list[Path]:
    if not maps_dir.exists():
        return []
    return sorted(maps_dir.rglob("*.SC2Map"), key=lambda p: p.stem.lower())


def ask(prompt: str, options: list[str], default: int = 1) -> int:
    for i, opt in enumerate(options, 1):
        print(f"  {i}. {opt}")
    while True:
        raw = input(f"{prompt} [{default}]: ").strip()
        if not raw:
            return default - 1
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw) - 1
        print(f"Type a number from 1 to {len(options)}.")


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()

    print("=" * 60)
    print(" Bulwark: a defensive macro Protoss bot. Think you can beat it?")
    print("=" * 60)

    paths = find_sc2()
    if paths is None:
        pause()
        return 1
    print(f"StarCraft II found: {paths.BASE}")

    maps = find_maps(paths.MAPS)
    if not maps:
        paths.MAPS.mkdir(parents=True, exist_ok=True)
        print(f"\nNo maps found in {paths.MAPS}")
        print(f"Download a ladder map pack ({MAPS_HELP}), zip password: iagreetotheeula,")
        print("and put the .SC2Map files in that folder. Then run this again.")
        if sys.platform == "win32":
            os.startfile(paths.MAPS)  # open the folder for them
        pause()
        return 1

    print("\nWhich map?")
    map_path = maps[ask("Map", [m.stem for m in maps])]
    print("\nWhich race do you want to play?")
    race_key = RACE_CHOICES[ask("Race", [r[0] for r in RACE_CHOICES])][1]

    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    from sc2 import maps as sc2maps
    from sc2.data import Race
    from sc2.main import run_game
    from sc2.player import Bot, Human

    from bot.main import BulwarkBot

    races = {"random": Race.Random, "protoss": Race.Protoss, "terran": Race.Terran, "zerg": Race.Zerg}
    replays = Path.home() / "Documents" / "Bulwark replays"
    replays.mkdir(parents=True, exist_ok=True)
    replay = replays / f"{time.strftime('%Y%m%d-%H%M%S')}-{map_path.stem}.SC2Replay"

    print("\nStarting. Two StarCraft II windows will open:")
    print("  - the one named 'Challenger' is yours,")
    print("  - the other one is the bot. Leave it alone (minimize it if you like).")
    print("The game runs at normal speed. Good luck!\n")
    result = run_game(
        sc2maps.Map(map_path),
        [Human(races[race_key], name="Challenger"), Bot(Race.Protoss, BulwarkBot(), name=BulwarkBot.NAME)],
        realtime=True,
        save_replay_as=str(replay),
    )
    bot_result = result[1] if isinstance(result, list) else result
    verdict = {"Defeat": "You won! Send Noah the replay.", "Victory": "The bot won this one.", "Tie": "A tie."}
    print("\n" + verdict.get(getattr(bot_result, "name", ""), f"Result: {result}"))
    print(f"Replay saved to: {replay}")
    pause()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as e:  # show the error instead of a window that closes instantly
        import traceback

        traceback.print_exc()
        print(f"\nSomething went wrong: {e}")
        print("Please send a screenshot of this window to Noah.")
        pause()
        sys.exit(1)
