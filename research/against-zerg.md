# What to build against Zerg

2026-12-24. Against Zerg the bot now puts all its money into Blink stalkers first, then adds flyers from spare gas:
Void Rays if the enemy is mostly roaches, Carriers once 28 stalkers stand. `BULWARK_PVZ=0` turns it off.
Code: `bot/pvz.py` (what and when), `bot/airsupport.py` (how Void Rays and Carriers fight), `PVZ_*` in `bot/config.py`.

## Why

17 of our ladder games against Zerg, and 121 recent ones of 16 of the best Protoss bots:

- Every mid-game loss (Enyo twice, LiquidZ, WITHOUTNUMBER, Speedling-Flood) was to a flood of zerglings and roaches at 8:00 to 9:30.
- In those losses stalkers killed 1.5 times what they cost, zealots 0.4 times, sentries next to nothing.
- By 7:00 we had spent the price of eight stalkers on zealots, two phoenix guards, a second forge, a robotics facility and a prism.
- 77% of the Zerg bots have next to nothing that can shoot up at 7:00, still 39% at 9:00. From then on hydralisks are common.

## Staged fights, equal cost

About 4,000 minerals plus gas on each side, Blink and +1 weapons, four rounds each. Share of our value left minus share of theirs
(1 = perfect win, 0 = even):

| Against | Mix until now | Stalkers | 16 stalkers, 3 Void Rays | 13 stalkers, 3 Carriers |
| --- | ---: | ---: | ---: | ---: |
| 25 roaches, 28 zerglings, 4 ravagers | 0.01 | 0.39 | 0.54 | 0.65 |
| 17 roaches, 28 zerglings, 2 ravagers, 8 hydralisks | | 0.22 | -0.20 | 0.71 |
| 15 roaches, 40 zerglings, 10 hydralisks | -0.03 | 0.26 | -0.23 | 0.64 |
| 9 roaches, 30 zerglings, 16 hydralisks | | 0.31 | -0.09 | 0.48 |

Colossi, immortals, archons, templar, adepts, tempests and more zealots or sentries were all worse than plain stalkers in the same test.

**Carriers have to step back.** Interceptors are launched from 8 away, but keep hitting just as hard, and pick new targets, while the
Carrier is up to 13 away (measured). Stepping back whenever a hydralisk comes close raised the last row from 0.28 to 0.48.
Standing 11 away from everything all the time was worse against the other armies: the interceptors waste time flying.
