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
# Blizzard's official ladder map pack for bots (password-protected zip, the password means you accept the AI EULA).
MAP_PACK_URL = "https://blzdistsc2-a.akamaihd.net/MapPacks/Ladder2019Season3.zip"
MAP_PACK_PASSWORD = b"iagreetotheeula"
DIFFICULTIES = ["Medium", "Hard", "Harder", "VeryHard", "CheatVision", "CheatMoney", "CheatInsane"]


def pause(msg: str = "Press Enter to close this window.") -> None:
    try:
        input(f"\n{msg}")
    except EOFError:
        pass


def self_test() -> int:
    from sc2.data import Race  # noqa: F401
    from sc2.main import run_game  # noqa: F401
    from sc2.player import Bot, Human  # noqa: F401

    import window_layout  # noqa: F401
    from bot import human_game  # noqa: F401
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


def fix_windows_dll_search(sc2_base: Path) -> None:
    """Let StarCraft II find its own DLLs when we run as a PyInstaller .exe.

    PyInstaller's bootloader calls SetDllDirectoryW(<its temp folder>). Child processes inherit
    that, which drops SC2's working folder (Support64) from the DLL search, and SC2 then fails
    with "D3DCompiler_42.dll was not found". Reset it and put Support64 on PATH.
    """
    if sys.platform != "win32":
        return
    if getattr(sys, "frozen", False):
        import ctypes

        ctypes.windll.kernel32.SetDllDirectoryW(None)
    support = sc2_base / "Support64"
    if support.exists():
        os.environ["PATH"] = str(support) + os.pathsep + os.environ.get("PATH", "")


def find_maps(maps_dir: Path) -> list[Path]:
    if not maps_dir.exists():
        return []
    return sorted(maps_dir.rglob("*.SC2Map"), key=lambda p: p.stem.lower())


def download_maps(maps_dir: Path) -> list[Path]:
    """Download and unpack Blizzard's ladder map pack into maps_dir. Returns the maps found afterwards."""
    import tempfile
    import urllib.request
    import zipfile

    print(f"\nNo maps yet. Downloading Blizzard's ladder map pack (about 23 MB) from\n  {MAP_PACK_URL}")
    tmp = Path(tempfile.gettempdir()) / "bulwark-maps.zip"

    shown = [-1]

    def progress(blocks: int, block_size: int, total: int) -> None:
        if total > 0:
            pct = min(100, blocks * block_size * 100 // total)
            if pct // 10 != shown[0] // 10:
                shown[0] = pct
                print(f"  {pct:3d}%", end="", flush=True)

    urllib.request.urlretrieve(MAP_PACK_URL, tmp, progress)
    print("\n  Unpacking (this takes a few seconds)...")
    maps_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(tmp) as z:
        z.extractall(maps_dir, pwd=MAP_PACK_PASSWORD)
    tmp.unlink(missing_ok=True)
    found = find_maps(maps_dir)
    print(f"  Installed {len(found)} maps in {maps_dir}")
    return found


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
    fix_windows_dll_search(Path(paths.BASE))

    maps = find_maps(paths.MAPS)
    if not maps:
        try:
            maps = download_maps(paths.MAPS)
        except PermissionError:
            # Can't write into the StarCraft II folder: keep the maps in Documents instead.
            maps = download_maps(Path.home() / "Documents" / "Bulwark" / "Maps")
        except Exception as e:  # no internet, blocked download...
            print(f"\nCould not download the maps automatically: {e}")
            print(f"Download a ladder map pack yourself ({MAPS_HELP}), zip password: iagreetotheeula,")
            print(f"and put the .SC2Map files in {paths.MAPS}. Then run this again.")
            if sys.platform == "win32":
                paths.MAPS.mkdir(parents=True, exist_ok=True)
                os.startfile(paths.MAPS)
            pause()
            return 1
    if not maps:
        print("No maps found even after downloading. Please tell Noah.")
        pause()
        return 1

    print("\nWhat do you want to do?")
    watch = ask("Choice", ["Play against the bot", "Watch the bot play the built-in AI"]) == 1

    print("\nWhich map?")
    map_path = maps[ask("Map", [m.stem for m in maps])]
    if watch:
        print("\nWhich race should the built-in AI play?")
        race_key = RACE_CHOICES[ask("Race", [r[0] for r in RACE_CHOICES])][1]
        print("\nHow strong? (VeryHard is the in-game 'Elite'; the Cheat levels get extra vision or money)")
        difficulty = DIFFICULTIES[ask("Difficulty", DIFFICULTIES, default=4)]
    else:
        print("\nWhich race do you want to play?")
        race_key = RACE_CHOICES[ask("Race", [r[0] for r in RACE_CHOICES])][1]

    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    from sc2 import maps as sc2maps
    from sc2.data import Difficulty, Race
    from sc2.main import run_game
    from sc2.player import Bot, Computer, Human

    import window_layout
    from bot import human_game
    from bot.main import BulwarkBot

    races = {"random": Race.Random, "protoss": Race.Protoss, "terran": Race.Terran, "zerg": Race.Zerg}
    replays = Path.home() / "Documents" / "Bulwark replays"
    replays.mkdir(parents=True, exist_ok=True)
    tag = f"vs-{difficulty}-{race_key}" if watch else "human"
    replay = replays / f"{time.strftime('%Y%m%d-%H%M%S')}-{map_path.stem}-{tag}.SC2Replay"
    bot = Bot(Race.Protoss, BulwarkBot(), name=BulwarkBot.NAME)

    if watch:
        print(f"\nStarting: Bulwark vs the {difficulty} AI ({race_key}). One StarCraft II window opens and shows")
        print("the bot's view. You can move the camera around; don't click units, the bot is playing them.\n")
        players = [bot, Computer(races[race_key], getattr(Difficulty, difficulty))]
        bot_result = run_game(sc2maps.Map(map_path), players, realtime=True, save_replay_as=str(replay))
    else:
        print("\nStarting. Two StarCraft II windows will open:")
        print("  - the left one ('Challenger') is yours,")
        print("  - the right one is the bot's. Leave it alone.")
        print("The game runs at normal speed. Good luck!\n")
        window_layout.start()  # side by side: yours on the left, the bot's on the right
        bot_result = human_game.play(sc2maps.Map(map_path), Human(races[race_key], name="Challenger"), bot, str(replay))
    if watch:
        verdict = {"Victory": "Bulwark won.", "Defeat": "The built-in AI won.", "Tie": "A tie."}
    else:
        verdict = {"Defeat": "You won! Send Noah the replay.", "Victory": "The bot won this one.", "Tie": "A tie."}
    print("\n" + verdict.get(getattr(bot_result, "name", ""), "The game ended without a result."))
    if replay.exists():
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
