# Bulwark, a StarCraft II bot

[![tests](https://github.com/Aptyll/sc2bot/actions/workflows/tests.yml/badge.svg)](https://github.com/Aptyll/sc2bot/actions/workflows/tests.yml)

Bulwark plays Protoss on its own. It was built to beat a Masters-level friend who plays Random: it mines faster than a
person can, scouts all game, stays safe early, and from about 10 minutes keeps attacking the enemy's outer bases.

![Bulwark's probes mining, with green markers for each order](docs/images/speed-mining.jpg)

**[Website](https://aptyll.github.io/sc2bot/)** ·
**[Play against it](https://aptyll.github.io/sc2bot/download.html)** ·
**[Ladder page](https://aiarena.net/bots/1591/)** ·
**[Results and what was learned](https://aptyll.github.io/sc2bot/results.html)**

## Results (2026-12-24, 5 pm Central)

| Opponent | Result |
| --- | --- |
| Other bots, [AI Arena](https://aiarena.net/bots/1591/) ranked | 55 wins, 25 losses, 1 tie. 1709 Elo, 67th of 273, division 5 of 12, the last 8 won |
| The ladder's ten best bots, unranked test matches on 24 December | 6 wins, 16 losses. Atlas (1st): 8 lost, then 3 won in a row. Eris (2nd): 1 won |
| Blizzard's Elite AI, 21 December | 6 of 6 wins |
| Blizzard's CheatInsane AI (cheats), 21 December | 6 of 6 wins |
| A Masters human | not played yet |

The ladder run started 15-0, went 8-13 on 22 December, and 19-3 on 24 December. [BOT.md](BOT.md) says what is tested and what isn't.

## Play against it

**Windows:** download [Bulwark.exe](https://github.com/Aptyll/sc2bot/releases/latest/download/Bulwark.exe) and double-click it. You need
StarCraft II (the free Starter Edition is enough). It fetches the maps itself.

**Any system, from source** (Python 3.10 or newer):

```
git clone https://github.com/Aptyll/sc2bot
cd sc2bot
pip install -r requirements.txt
python play.py
```

The bot and the human play on the same computer, in two windows. The [download page](https://aptyll.github.io/sc2bot/download.html)
has step-by-step help and fixes for common problems.

## Work on it

Start with [CONTRIBUTING.md](CONTRIBUTING.md): setup, how to test a change, what happens on merge, and open tasks.

| Where | What |
| --- | --- |
| `bot/` | The bot, on [python-sc2](https://github.com/BurnySc2/python-sc2). [BOT.md](BOT.md) explains each module |
| `play.py`, `run.py` | Launchers: the friendly one the .exe uses, and the command-line one |
| `ladder/` | Packaging and upload for AI Arena ([guide](ladder/README.md)) |
| `tools/` | Batch games, scorecards, benchmarks, ladder record |
| `tools/youtube/` | Films ladder matches from their replays and uploads them to YouTube |
| `tests/` | Unit tests that don't need the game |
| `research/` | Race notes, a study of the pro player herO, experiment results |
| `docs/` | The website ([guide](docs/README.md)) |

## Credits

Directed by [Aptyll](https://github.com/Aptyll), written with Claude. Speed mining follows the approach of
[Ares-SC2](https://github.com/AresSC2/ares-sc2) and [sharpy-sc2](https://github.com/DrInfy/sharpy-sc2).
Not affiliated with Blizzard Entertainment.

## License

[MIT](LICENSE). Use, change and share the code, and keep the copyright notice. StarCraft II, its maps and its artwork
belong to Blizzard Entertainment and are not covered.
