# Beating Atlas

Atlas is the best bot on the AI Arena ladder (a Zerg, about 2,380 Elo, we have about 1,700). Six games against it, six losses, at 10:50 to
15:05. This page is what its recorded games say, and what we do about it. Started 2026-12-24.

## What it does

From 1,476 games that Protoss bots played against it since October. They won 113 of them.

| Time | Atlas |
| --- | --- |
| 0:41, 1:03, 1:09, 1:36 | second hatchery, extractor, spawning pool, third hatchery |
| 2:31 to 3:57 | five queens |
| 3:00 | 28 drones and 9 to 25 zerglings by 4:00 |
| 3:38 | zerglings have their speed |
| 6:00 | 68 drones, army worth 775 to 1,325 in our games |
| 7:10 | raids on several bases at once begin |
| 7:30 | 85 to 88 drones, we never have more than 66 probes |
| 10:00 | 70 zerglings and 20 hydralisks |

- **When it fights:** it goes in once it has about three zerglings for each of our Stalkers near them (a queen counts as four). Under two
  it never does. It circles 10 to 14 steps away and lets its bases die.
- **Its third base** is always on the same spot (all but 12 of 420 games, table in `bot/four_gate.py`), and its first two overlords always
  fly the same ways: over our natural by 2:00, near our third base around 3:00 to 3:30.

## Why we lost

From 6:30 to 10:00 we had more army in all five test games of 2026-12-24 (3,500 to 5,275 against 1,425 to 3,100 at 7:00), and it never left
home: our guess of its army was 2 to 2.5 times too high, so no attack looked good enough. By 10:00 its 88 drones had paid for more.

## Who beats it, and how

- 186 of these games had an early army in its half. 10 were won: 8 of 15 by Xena (13 Stalkers from gateways on one base by 4:00, the third
  hatchery dead by 4:05, the second one by 5:05), 2 by a bot with nothing but Zealots.
- Aeolus (12 of 68) and Deimos (16 of 87) attack without a break with Stalkers and Adepts.
- **Gas steal** (building on its geysers, something people do to each other too): one geyser taken is worthless, 1 win in 19 games, because
  since November its drone takes the other one a second later. Both taken before 0:53: 10 games in early November, 8 won, and in 7 of them it
  never built its spawning pool. In the only later one its zerglings had their speed at 4:39 instead of 3:38. Its author keeps working on
  it, so the first part is probably repaired by now.

## The early attack (`bot/four_gate.py`)

Only against Atlas. Two probes take both geysers in its main at 0:48 to 0:57. Three gateways on one base with 22 probes make 9 Stalkers by
3:40. A probe builds a pylon out of its sight where new ones arrive. They go for the third base together, step back while their guns
reload, and our second base follows at 4:00 to 4:40.

- **Stepping back:** staged fights in the open, slow zerglings. With the bot's normal control 8 Stalkers beat 28 zerglings once in four
  tries and 10 beat 36 once in four. With this control they win every time and 6.2 of 8 and 7.2 of 10 live. Units with a loaded gun stand
  and shoot, the others walk away together once a zergling is within 7 (3.5 and less is clearly worse).
- **A copy of Atlas** that follows its recorded economy and its rule for when to fight: six games on three maps. By 4:40 we had killed 7,700
  worth of units and buildings for 2,775 of ours (2.8 to 1). Zerglings are fast from 4:32 on, and then fights get expensive: by 5:20 it is
  1.4 to 1. A rule that makes separated groups walk to each other before anything else was worse (1.4 to 1 by 4:40) and is out.
- A small simulation of the opening says that a fourth gateway or no warpgates is not better: 5 to 6 Stalkers at 3:15, 8 to 9 at 3:30,
  11 at 3:45, 13 at 4:00.

What is not known: whether the real one still loses a minute to the gas steal, and what it does while its third base is under attack that the
copy doesn't. The next real match will say.
