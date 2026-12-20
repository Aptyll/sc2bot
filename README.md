# sc2bot

A StarCraft II bot built to beat a Masters-level Random player.

The bot is **Bulwark**, a defensive macro Protoss: speed mining, warp prism worker
transfers, cannons and shield batteries at every base, a stalker/zealot/sentry army that
fights at home, and hallucinated phoenix scouts that read the opponent's build.
How it works and what is and isn't tested: [BOT.md](BOT.md).

- `bot/` the bot (python-sc2 / burnysc2)
- `run.py` launcher: you vs the bot, or the bot vs the built-in AI
- `tests/` unit tests for the logic that doesn't need the game
- `research/` race notes, matchup notes, strategy ideas, pro build study
- `docs/` the GitHub Pages site: annotated screenshots and the tricks we give the bot

## Play against the bot

**Windows, easiest:** download `Bulwark.exe` from the [Download / Play page](https://aptyll.github.io/sc2bot/download.html)
(or the [latest release](https://github.com/Aptyll/sc2bot/releases/latest)), put ladder maps in your
StarCraft II `Maps` folder (step 3 below) and double-click it. GitHub Actions builds the .exe from
`play.py` on every bot change (`.github/workflows/release.yml`).

**From source (Windows, Mac, Linux):** you need StarCraft II, Python and the ladder maps. The bot and the human play on the **same
computer**: the launcher opens StarCraft II twice, one window for you and one for the bot.

1. **StarCraft II** installed through Battle.net (the free Starter Edition is enough).
   Start it once and close it, so the launcher can find it.
2. **Python 3.10 or newer** from python.org. On Windows, tick "Add python.exe to PATH" in the installer.
3. **Maps.** Download a ladder map pack (the Blizzard packs listed in
   [s2client-proto](https://github.com/Blizzard/s2client-proto#map-packs), zip password `iagreetotheeula`,
   or the current AI Arena ladder maps)
   and unzip the `.SC2Map` files into the `Maps` folder inside your StarCraft II folder
   (create it if missing; for example `C:\Program Files (x86)\StarCraft II\Maps`).
4. **The bot.** Download this repository (green "Code" button, "Download ZIP"), unzip it,
   open a terminal in that folder and run:

   ```
   pip install -r requirements.txt
   python play.py
   ```

   `play.py` asks for the map and your race. The command-line version is
   `python run.py --list-maps` then `python run.py --human --map "NameFromTheList"`.

   You play Random by default. To pick a race: `--race zerg`, `--race terran` or `--race protoss`.
   The replay is saved in `replays/`.

Testing against the built-in AI: `python run.py --map "Name" --race zerg --difficulty CheatInsane --debug`.

## Developing

```
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m pytest
```
