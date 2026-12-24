# What to build against Zerg

2026-12-24. Against Zerg the bot now puts all its money into Blink stalkers first, then adds flyers from spare gas:
Void Rays if the enemy is mostly roaches, Carriers once 28 stalkers stand. `BULWARK_PVZ=0` turns it off.
Code: `bot/pvz.py` (what and when), `bot/airsupport.py` (how Void Rays and Carriers fight), `PVZ_*` in `bot/config.py`.

## Why

17 of our ladder games against Zerg, and 121 recent ones of 16 of the best Protoss bots:

- Every mid-game loss (Enyo twice, LiquidZ, WITHOUTNUMBER) was to a flood of zerglings with roaches or hydralisks at 8:00 to 10:00.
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

**Zerglings alone are different.** 23 stalkers only came out even with 128 speedlings, which cost a fifth less, and lost 4 of 4 to 100
zerglings with 15 roaches of the same cost. 14 stalkers with 15 zealots, or 24 zealots with 4 Void Rays, beat the zerglings with a third
to half of the army left. With the roaches in it, only mixes with Void Rays won: 3 of them beside 17 stalkers, 4 of 4. In 18 of the 125
replays the Zerg had such an army (over half zerglings, next to nothing that shoots up) at 7:00 or 8:00.

There is no rule for it, on purpose. More than half of those Zergs had hydralisks two minutes later, and then Void Rays lose: with
8 hydralisks beside 65 zerglings and 12 roaches, 23 stalkers won 3 of 4 and 16 stalkers with 3 Void Rays none.

13 stalkers with 3 Carriers won all 12 fights against such armies (with roaches, with hydralisks, with both), where 23 stalkers won 4.
But Carriers sooner did not help in full games, see "Tried and dropped". What decides there is the size of the army when the flood
comes: 28 stalkers at 7:00 and 37 at 9:30 beat 139 zerglings and what followed them, 14,025 killed for 2,075 lost.

**Weapons before armor.** With +1 weapons 23 stalkers kept 33% against the roaches and 50% against 13 hydralisks with zerglings, with
+1 armor 23% and 45%, with neither 28% and 43%.

## Full practice games

`tools/zerg_lab.py` plays a Zerg that follows the build orders, drone counts and attack times of opponents we met. It is simple (no
surrounds, no burrow), so every attack wave gets 40% free units. With that, the bot of that morning lost to the copy of Enyo's
roach flood the way it did on the ladder. A game counts as won or lost when one side has less than 40% of the other's army and
workers at 14:00, or is dead before.

Same map and seed for both, won / open / lost:

| Practice Zerg | Games each | Bot of that morning | This plan |
| --- | --- | --- | --- |
| Roach flood (Enyo) | 2 | 0 / 1 / 1 | 2 / 0 / 0 |
| Roach timing attack | 2 | 2 / 0 / 0 | 2 / 0 / 0 |
| Roaches, then hydralisks | 2 | 2 / 0 / 0 | 2 / 0 / 0 |
| Zergling opening, then everything | 2 | 0 / 0 / 2 | 0 / 1 / 1 |
| Zerglings, then hydralisks | 1 | 0 / 1 / 0 | 0 / 1 / 0 |
| Zerglings and mutalisks | 1 | 0 / 0 / 1 | 0 / 0 / 1 |
| All | 10 | 4 / 2 / 4 | 6 / 2 / 2 |

We killed 2.47 per 1 lost instead of 1.97 and lost 45 probes a game instead of 57. Nearly all of the gain is against roaches. **Ten games
are a lean, not proof.** In six of them the plan still differed in small things (phoenix guards, robotics). The ladder decides.

## Tried and dropped

- **Flyers first** (Stargates at 4:15 to 5:40): won against roaches, but the first zergling flood met 14 stalkers instead of 28 and
  the game was lost twice out of two.
- **Stalkers only, no flyers at all:** strong until about 10:00, then the gas stayed in the bank. Against the roach flood we were
  behind at 14:00, with a Stargate we had won by then.
- **Carriers sooner against mostly zerglings** (first Stargate at 5:50 instead of 7:30, from 16 zerglings seen): one quick game was lost,
  the other took more than 14:00 to win instead of 11:23. The first Carriers still came after the first floods, at 11:30.
- **Carriers always 11.5 away:** see above.
- **Void Rays that keep away from groups of hydralisks:** no difference.

