# Colossi and immortals against Terran

Since 2026-12-24 two robotics facilities work without a break against Terran: immortals first, colossi as soon as the
Robotics Bay stands, then by turns (`bot/pvt.py`, `PVT_*` in `bot/config.py`, `BULWARK_PVT_ROBO=0` turns it off). The
stalkers stay the core. Colossi aim at the line that burns the most (`bot/lance.py`, `BULWARK_LANCE=0`).

## Why

Of the nine ladder games against Terran that we did not win, four were long ones in which we were ahead at 12:00. In each,
33 to 46 stalkers at full supply stood against marines, marauders and tanks, with next to no splash, and one or two lost
fights later the lead was gone.

| Game | Our army at 12:00 | Their army at 12:00 |
| --- | --- | --- |
| v1 (lost 19:52) | 42 stalkers, 8 zealots, 1 colossus | 46 marines, 20 marauders, 6 tanks |
| LoveBuzz (lost 25:24) | 46 stalkers, 7 zealots | 39 marauders, 23 marines |
| Voltron (lost 35:29) | 33 stalkers, 14 zealots | 37 marines, 8 marauders, 4 tanks |
| PaperCuts (tie at 45:00) | 36 stalkers, 4 templar, 2 immortals | 22 marines, 21 marauders, 8 mines, 3 tanks |

The robotics facility was idle 78% of the time between 8:00 and 14:00. Storm, the splash the bot chose instead of colossi,
was ready at 10:20 to 12:10, after the fights that decided these games.

## Which units

Our biggest ladder fights against Terran, set up again with the same units on the same spots, once with part of the
stalkers swapped for other units of the same total cost. Both sides have one level of every upgrade. The enemy steps back
between shots and walks out of storms.

| Army (zealots always swapped for stalkers) | Fights | Killed per lost | Stalkers alone, same fights | Kills minus losses, against stalkers alone |
| --- | --- | --- | --- | --- |
| 18% colossi + 12% immortals, new aim | 13 | **1.87** | 1.35 | **+967 +-331**, better in 11, worse in 1 |
| 25% colossi, new aim | 13 | 1.70 | 1.35 | +694 +-401, better in 10 |
| 25% colossi, old aim (weakest unit in range) | 13 | 1.38 | 1.35 | +88 +-574, better in 7 |
| 15% high templar with storm | 12 | 1.57 | 1.32 | +462 +-553, better in 8 |
| 25% Tempests | 13 | 1.19 | 1.35 | -408 +-347, better in 5 |
| 25% Carriers | 5 | 0.94 | 1.02 | -313 +-817, better in 2 |
| 25% Void Rays | 5 | 0.75 | 1.02 | -1,340 +-1,491, better in 2 |

- Tempests looked best in the ladder games of other bots (2.5 times the kills of a stalker for the same cost). They don't
  hold up here: they stand behind, live long and collect kills, but they add too little damage to a fight at equal cost.
- In full games against copies of two ladder Terrans the first version had its first colossus out only between 9:35 and 10:50:
  the stalkers took the gas, and the bay stood behind them in the queue. Now the bay comes before more units once 44 army
  supply stands (7:03 and 7:16 in the same games, instead of 7:44 and 7:51), and the Templar Archives wait for three
  colossi. The first colossus now comes out at 9:00 to 9:05, and a facility waits 2 to 12 s for its next unit until the
  army is full at about 10:20. The warp prism that carries probes took a facility's place for 36 s right before the big
  fight at 10:00, so it waits for eight colossi and immortals.
- What this leaves out: the bay and the lance cost 600 resources once, colossi arrive one by one, and these fights are
  fights the ladder bots chose, not a masters player with ten Vikings. From 6 Vikings on the bot builds only immortals.
