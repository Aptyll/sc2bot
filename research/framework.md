# Framework

## Options

| Library | Language | Notes |
| --- | --- | --- |
| **python-sc2 (BurnySc2)** | Python | Most used hobby framework. Async API, good docs and examples, large community (AI Arena). Our default pick. |
| sharpy-sc2 | Python | Built on python-sc2. Adds a build-order DSL, combat managers and ready-made bots. Good to read for ideas even if we don't use it. |
| ares-sc2 | Python | Built on python-sc2. Adds pathing/influence maps, behaviours and build runner. Strong micro tooling. |
| s2client-api | C++ | Blizzard's official API. Fastest, most effort. |
| SC2 Rust / .NET libs | Rust, C# | Smaller communities. |

Recommendation: start on **python-sc2**, and consider **ares-sc2** on top once we need influence maps
and better micro. Python's speed is fine for one bot at real-time speed.

## Running and testing

- Needs a local StarCraft II install (free Starter Edition works for bot vs bot on ladder maps)
  plus the current ladder map pack placed in the `Maps` folder.
- Bot vs built-in AI: `Computer(Race.Random, Difficulty.CheatInsane)` is a reasonable first bar,
  but beating it says little about beating a Masters human.
- Bot vs bot: the AI Arena ladder (aiarena.net) has hundreds of bots of every race. Good sparring.
- Bot vs human: play `realtime=True` games against Noah first, then the friend.
- Save every replay. Replays are how we find mistakes and get screenshots for the site.

## Things to verify

- Which game/API version python-sc2 currently targets, and that it matches the local client.
- Whether playing a human over battle.net custom game is possible, or whether the friend has to
  play on our machine / via a LAN-style setup. (Likely: the human joins a local game hosted by the bot
  process. Needs testing.)
