# Mid-game units next to the Blink stalkers

2026-12-22. High Templar with Storm, Archons, more Immortals and a phoenix hunting group are written and work, but are
**switched off**: in full games the plain Blink stalker army traded better. Turn them on with `BULWARK_TECH=auto`
(`python tools/batch.py --env BULWARK_TECH=auto ...`).

## What each one does

| Unit | Code | Bought when scouting has seen |
| --- | --- | --- |
| High Templar | `bot/templar.py` | marines, hydras, lings, mutalisks and other clumps |
| Archon | `bot/templar.py` | two templar without a storm left, in danger or with 500+ gas banked |
| Immortal | `bot/macro.py` | roaches, marauders, stalkers, tanks |
| Phoenix hunters, 3 to 5 | `bot/hunters.py` | Medivacs, Ravens, Liberators, tanks. The two guards stay home |

The choice is made in `bot/midgame.py`.

## Staged fights: good

`tools/unit_arena.py`, equal cost (about 3,500 minerals plus gas), all upgrades, templar at 100 energy. Share of value left, 2 or 3
fights each, so rough:

| Against | 20 stalkers | 16 stalkers + 4 templar | Other |
| --- | ---: | ---: | --- |
| Marines, marauders, Medivacs | 8% | 65% | |
| Hydras, roaches, lings | 26% | 66% | |
| Mutalisks, lings | 38% | 91% | 2 archons 59%, 4 phoenixes 36% |
| Marines, tanks, Medivacs, Raven | 0% | 5% | 4 phoenixes 29%, but only the phoenixes lived |
| Roaches | 43% | | 3 immortals 46% |

## Full games: worse

CheatInsane, Acropolis and Thunderbird, one game per race and map, capped at 15:00. Killed value divided by lost value after 8:00:

| | Protoss | Terran | Zerg | All six |
| --- | ---: | ---: | ---: | ---: |
| Blink stalkers only (live) | 2.12 | 1.81 | 2.58 | 2.12 |
| With the extra units, from spare money only | 1.12 | 1.36 | 2.22 | 1.50 |

One Protoss game with the extra units was already in trouble at 8:00, before any of them existed. Six games per version is a small
sample, but an earlier variant that bought the tech sooner also trailed on the three games it played.

## Why, as far as we can tell

- **Gas.** One templar costs the gas of three stalkers. Versions that bought tech early met the first big fight (9:00 to 10:00) with 33 to 42
  stalkers instead of 47.
- **After a lost fight** the gas went into new templar and the army came back as zealots. Recharging spent templar helped.
- **Position.** The arena starts with both armies face to face. In games the slow templar trail behind an army that attacks.

## Before switching it on

- The test client is 4.10: storm does 80 over about 3 s in radius 1.5. The live patch (5.0.17) does 110 over 6 s in radius 2, so units
  can walk out of more of it. The bot reads range and radius from the game, but storm has not been tested on the live patch.
- The built-in AI is not a person. Human armies with marauders, immortals and splash may punish pure stalkers more, so the next useful
  test is on AI Arena.
