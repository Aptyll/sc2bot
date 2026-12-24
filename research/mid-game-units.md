# Mid-game units next to the Blink stalkers

2026-12-22. High Templar with Storm, Archons, more Immortals and a phoenix hunting group join the stalkers **against Terran**.
Against Protoss and Zerg the bot stays on plain Blink stalkers. `config.MIDGAME_RACES` sets this; `BULWARK_TECH=auto` turns the units on
against everyone, `BULWARK_TECH=none` turns them off.

## What each one does

| Unit | Code | Bought when scouting has seen |
| --- | --- | --- |
| High Templar | `bot/templar.py` | marines, hydras, lings, mutalisks and other clumps |
| Archon | `bot/templar.py` | two templar without a storm left, in danger or with 500+ gas banked |
| Immortal | `bot/macro.py` | roaches, marauders, stalkers, tanks |
| Phoenix hunters, 3 | `bot/hunters.py` | Medivacs, Ravens, Liberators, tanks. The two guards stay home |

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

## Full games: ahead against Terran, not against Protoss or Zerg

CheatInsane, six games per race and version (Acropolis and Thunderbird, seeds 1 to 6), capped at 15:00. Killed value divided by lost value:

| | Zerg | Terran | Protoss |
| --- | ---: | ---: | ---: |
| Blink stalkers only | 2.05 | 1.86 | 1.47 |
| With the new units | 2.66 | 2.19 | 1.29 |
| Only the gas fix, no new units | | 1.69 | |
| Wins, stalkers only / new units | 0 / 1 | 2 / 3 | 0 / 0 |
| Losses, stalkers only / new units | 0 / 0 | 0 / 0 | 0 / 1 |

The same test again after the army split, gathering and early-unit changes (#29, #33, #34):

| | Zerg | Terran |
| --- | ---: | ---: |
| Blink stalkers only | 2.02 | 1.05 |
| With the new units | 1.35 | 1.49 |
| Wins, stalkers only / new units | 1 / 0 | 1 / 2 |

Zerg turned around, behind in 5 of 6 pairs, so it is off there. Terran held up in both rounds. With the mid-game strikes (#31) added, three Terran seeds came out level:
2.75 with the units (2 wins) against 3.02 without (1 win). Only one of the three was a new game: without a strike, the other two repeated the round before
exactly. The other games were still going at 15:00. **This is a lean, not proof.** One big fight decides most of a game's score: with the same seed and
nearly the same army, one version killed 3.1 times what it lost and another 0.7 times. The Protoss loss came from a push at 10:00, while supply and
money were being saved for templar.

## What was wrong the first time

The first version scored 1.50 against 2.12 for stalkers, and we blamed gas. Mostly the new units never arrived:

- **No supply.** Stalkers filled 200 supply around 11:00. Now up to 16 supply stays free for templar (`Army.held_supply`).
- **No building spot.** Gateways filled the main by about 6:10, so the Templar Archives could not be placed, with 1,000+ gas banked. One spot is now
  kept, and tech that still doesn't fit gets a pylon at another base.
- **Understaffed geysers.** Probes taken off gas around 7:00 were never sent back. Refilling them raised gas income at 10:00 from about 1,000 to
  as much as 1,390 a minute.

Three games per version told us nothing: one batch made the phoenix hunters look terrible, but the big losses came before the first
hunter existed.

## Testing with seeds

`tools/batch.py --seed 1` makes games repeat exactly, so two versions play the same game until they first differ. After the first big fight
they drift apart, so several seeds are still needed.

## Still open

- The test client is 4.10: storm does 80 over about 3 s in radius 1.5. The live patch (5.0.17) does 110 over 6 s in radius 2, so units
  can walk out of more of it. The bot reads range and radius from the game, but storm has not been tested on the live patch.
- The built-in AI is not a person. Human armies with marauders, immortals and splash may punish pure stalkers more, so the next useful
  test is on AI Arena.
