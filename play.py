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
import platform
import string
import sys
import tempfile
import time
from contextlib import suppress
from pathlib import Path

log = logging.getLogger("play")

RACE_CHOICES = [("Random", "random"), ("Protoss", "protoss"), ("Terran", "terran"), ("Zerg", "zerg")]
MAPS_HELP = "https://github.com/Blizzard/s2client-proto#map-packs"
# Blizzard's official ladder map pack for bots (password-protected zip, the password means you accept the AI EULA).
MAP_PACK_URL = "https://blzdistsc2-a.akamaihd.net/MapPacks/Ladder2019Season3.zip"
MAP_PACK_PASSWORD = b"iagreetotheeula"
DIFFICULTIES = ["Medium", "Hard", "Harder", "VeryHard", "CheatVision", "CheatMoney", "CheatInsane"]
# Where Windows notes the folder of an installed game, and the folders of the person at the PC.
INSTALLED_GAME = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\StarCraft II"
USER_FOLDERS = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
USUAL_FOLDERS = ["StarCraft II", "Games/StarCraft II", "Program Files (x86)/StarCraft II", "Program Files/StarCraft II",
                 "Blizzard/StarCraft II", "Battle.net/StarCraft II"]


def pause(msg: str = "Press Enter to close this window.") -> None:
    try:
        input(f"\n{msg}")
    except EOFError:
        pass


def version() -> str:
    """The commit this program was built from, "" when it runs from source. release.yml packs BUILD.txt into the .exe."""
    from bot.report import build_commit

    return build_commit(Path(getattr(sys, "_MEIPASS", Path(__file__).parent)))[:7]


def keep_log(path: Path) -> None:
    """Everything the bot and python-sc2 say goes into a file. When a game on somebody else's PC goes wrong, it tells why.

    The console shows only warnings and errors."""
    from loguru import logger       # python-sc2 has a log of its own

    console, file = logging.StreamHandler(), logging.FileHandler(path, encoding="utf-8")
    console.setLevel(logging.WARNING)
    file.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.basicConfig(level=logging.INFO, format="%(message)s", handlers=[console, file], force=True)
    logger.remove()
    logger.add(lambda line: logging.getLogger("sc2").log(line.record["level"].no, "%s", line.rstrip()),
               format="{name}: {message}", level="INFO")


def self_test() -> int:
    from sc2.data import Race  # noqa: F401
    from sc2.main import run_game  # noqa: F401
    from sc2.player import Bot, Human  # noqa: F401

    import window_layout
    from bot import human_game  # noqa: F401
    from bot.main import BulwarkBot

    BulwarkBot()
    log = Path(tempfile.gettempdir()) / "bulwark-self-test.log"
    keep_log(log)
    logging.getLogger("bot").info("version %s", version())
    if "version" not in log.read_text("utf-8") or (getattr(sys, "frozen", False) and not version()):
        print("The log or the version is missing.")
        return 1
    if sys.platform == "win32":     # these talk to Windows itself, so only a run on Windows shows a mistake in them
        print(f"{len(likely_folders())} places to look for StarCraft II, first {likely_folders()[:2]}")
        window_layout.arrange(0.1)
        window_layout.arrange(0.1, full_screen=True)
    print("Bulwark self-test OK")
    return 0


def registry_text(root: str, key: str, name: str) -> str | None:
    """One text from the Windows registry. 32-bit programs like the Battle.net installer have a half of their own."""
    import winreg

    for half in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
        with suppress(OSError), winreg.OpenKey(getattr(winreg, root), key, 0, winreg.KEY_READ | half) as opened:
            return os.path.expandvars(str(winreg.QueryValueEx(opened, name)[0]))
    return None


def documents() -> Path:
    """The player's Documents folder. OneDrive moves it, python-sc2 looks for it only at the old place."""
    if sys.platform == "win32" and (moved := registry_text("HKEY_CURRENT_USER", USER_FOLDERS, "Personal")):
        return Path(moved)
    return Path.home() / "Documents"


def replay_folder() -> Path:
    """Where replays go. Windows can be told to keep unknown programs out of Documents: then somewhere else."""
    for place in (documents(), Path.home(), Path(tempfile.gettempdir())):
        folder = place / "Bulwark replays"
        with suppress(OSError):
            folder.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryFile(dir=folder):
                return folder
    return Path(tempfile.gettempdir())


def fixed_drives() -> list[str]:
    """The disks of this PC, without USB sticks and empty card readers."""
    import ctypes

    return [f"{d}:/" for d in string.ascii_uppercase if ctypes.windll.kernel32.GetDriveTypeW(f"{d}:\\") == 3]


def likely_folders() -> list[Path]:
    """Where the game could be when python-sc2 doesn't find it, likeliest first."""
    if sys.platform != "win32":
        return []
    folders = []
    if installed := registry_text("HKEY_LOCAL_MACHINE", INSTALLED_GAME, "InstallLocation"):
        folders.append(Path(installed))
    with suppress(OSError):     # the game writes down where it was started from: "executable = D:\...\SC2_x64.exe"
        last_start = (documents() / "StarCraft II" / "ExecuteInfo.txt").read_text("utf-8", "replace")
        folders.append(Path(last_start.partition("=")[2].strip()))
    return folders + [Path(drive) / folder for drive in fixed_drives() for folder in USUAL_FOLDERS]


def game_folder(place: Path) -> Path | None:
    """The StarCraft II folder that this file or folder is in (or that lies in it), None if no game is there."""
    for folder in (place, *place.parents, place / "StarCraft II"):
        with suppress(OSError):
            if any((folder / "Versions").glob("Base*/SC2*")):
                return folder
    return None


def find_sc2():
    """python-sc2's Paths. Looks in more places than python-sc2 does and asks in the end; None if the player gives up."""
    from loguru import logger
    from sc2.paths import Paths

    def found(folder: Path | None = None) -> bool:
        if folder is not None:
            os.environ["SC2PATH"] = str(folder)
        try:
            return bool(Paths.EXECUTABLE)
        except (SystemExit, Exception):     # it gives up in different ways
            return False

    logger.disable("sc2.paths")     # its "installation not found" is not the last word
    try:
        if found() or any(found(game) for place in likely_folders() if (game := game_folder(place))):
            return Paths
        print("Could not find StarCraft II.")
        print("Not installed? Get it with the Battle.net app, then start this again.")
        print("Installed? In the Battle.net app click the gear beside Play, then 'Show in Explorer',")
        print("copy the address of that folder and paste it here.")
        while typed := input("Folder (just Enter to stop): ").strip().strip('"'):
            if (game := game_folder(Path(typed).absolute())) and found(game):
                return Paths
            print("StarCraft II is not in that folder.")
    except EOFError:
        pass
    finally:
        logger.enable("sc2.paths")
    return None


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

    our_maps = documents() / "Bulwark" / "Maps"     # when we can't write into the StarCraft II folder
    maps = find_maps(paths.MAPS) or find_maps(our_maps)
    if not maps:
        try:
            maps = download_maps(paths.MAPS)
        except PermissionError:
            maps = download_maps(our_maps)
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
        print("\nHow do you want to see your game?")
        full_screen = ask("Window", ["Beside the bot's window", "On the full screen, with the bot's window behind it"]) == 1

    from sc2 import maps as sc2maps
    from sc2.data import Difficulty, Race
    from sc2.main import run_game
    from sc2.player import Bot, Computer, Human

    import window_layout
    from bot import human_game
    from bot.main import BulwarkBot

    races = {"random": Race.Random, "protoss": Race.Protoss, "terran": Race.Terran, "zerg": Race.Zerg}
    tag = f"vs-{difficulty}-{race_key}" if watch else "human"
    replay = replay_folder() / f"{time.strftime('%Y%m%d-%H%M%S')}-{map_path.stem}-{tag}.SC2Replay"
    keep_log(replay.with_suffix(".log"))
    log.info("Bulwark %s on %s with %s processors, game %s", version() or "from source", platform.platform(), os.cpu_count(), paths.EXECUTABLE)
    bot = Bot(Race.Protoss, BulwarkBot(), name=BulwarkBot.NAME)

    if watch:
        print(f"\nStarting: Bulwark vs the {difficulty} AI ({race_key}). One StarCraft II window opens and shows")
        print("the bot's view. You can move the camera around; don't click units, the bot is playing them.\n")
        players = [bot, Computer(races[race_key], getattr(Difficulty, difficulty))]
        bot_result = run_game(sc2maps.Map(map_path), players, realtime=True, save_replay_as=str(replay))
    else:
        print("\nStarting. Two StarCraft II windows will open:")
        if full_screen:
            print("  - the first one ('Challenger') is yours and fills the screen,")
            print("  - the second one is the bot's. If it covers yours, press Alt+Tab.")
        else:
            print("  - the left one ('Challenger') is yours,")
            print("  - the right one is the bot's. Leave it alone.")
        print("Is StarCraft II open already? Better close it first: three at once are slow.")
        print("The game runs at normal speed. Good luck!\n")
        window_layout.start(full_screen=full_screen)
        human = Human(races[race_key], name="Challenger", fullscreen=full_screen)
        bot_result = human_game.play(sc2maps.Map(map_path), human, bot, str(replay))
    if watch:
        verdict = {"Victory": "Bulwark won.", "Defeat": "The built-in AI won.", "Tie": "A tie."}
    else:
        verdict = {"Defeat": "You won! Send Noah the replay.", "Victory": "The bot won this one.", "Tie": "A tie."}
    print("\n" + verdict.get(getattr(bot_result, "name", ""), "The game ended without a result."))
    if replay.exists():
        print(f"Replay saved to: {replay}")
    print(f"What the bot was thinking: {replay.with_suffix('.log')}")
    pause()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as e:  # show the error instead of a window that closes instantly
        log.exception("The game ended with an error")
        print(f"\nSomething went wrong: {e}")
        print("Please send a screenshot of this window to Noah, and the newest .log file")
        print(f"from {replay_folder()} if there is one.")
        pause()
        sys.exit(1)
