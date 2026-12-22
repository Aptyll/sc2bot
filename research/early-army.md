# More units by 3:45, and holding an early pool (2026-12-22)

Early rushes were the bot's weakest spot. No shield batteries or cannons (Noah's rule), so this is about the
build order, what we buy once a rush is seen, and probes helping.

## What was wrong

1. **The 4:41 ladder loss** (supavibe-random, Magannatha) was a pool at 0:17. 12 zerglings reached our main at
   ~2:35 and killed 20 probes in 15 seconds. The probes kept mining: the old rule only pulled them against 8
   zerglings or fewer.
2. **The early pool was not recognised.** The scout arrives at ~1:20, when that pool has long finished, and the
   rule asked when we *saw* it. It now works out when it was *started*.
3. **Money sat unused.** 450 minerals at 1:24, because the nexus waited for the core. Later no unit was made from
   3:00 to 3:35 while Twilight and Blink were paid for.
4. **The scout looked for the enemy natural in the wrong place.** It took the closest base in a straight line. On
   Torches that one is behind a cliff and the probe got stuck there. It is now the mirror image of our own natural.
5. **A rush was read at ~5:20**, after it had hit. The scout now checks the natural at 2:10.

## What changed

- **Opening:** gateway, nexus (~1:15), core (~1:35), 2nd gateway in the main (~1:58), 3rd at the natural. Third gas
  at 3:20. Against Zerg or Random the nexus waits a few seconds for the scout.
- **Twilight and Blink** wait for 8 army supply against every race, not only Zerg.
- **Early pool:** 2-3 gateways at once, one zealot before the core, 5 zealots at most, natural later.
- **Rush seen or losing at home:** no forge, tech or nexus, stalkers before sentries, another gateway when money piles up.
- **Probes** join against zerglings, zealots and adepts when they make the fight a clear win (`probes_needed`).

## Results

Old is main at PR 32. Each pair uses the same map, AI build and seed.

**Rushes, CheatInsane AI set to Rush, first 7 minutes**

| | Games each | Wiped out, old / new | Units at 4:30, old / new |
|---|---|---|---|
| Protoss | 8 | 3 / 1 | 3.9 / 7.0 |
| Zerg | 4 | 0 / 0 | 6.8 / 11.3 |
| Terran (never really attacked) | 2 | 0 / 0 | 8.0 / 9.0 |

"Wiped out" means 7 probes or fewer left. The Torches game with seed 3 is still lost.

**The 12-zergling rush** (`tools/pool_rush.py`, 3 maps, 5 minutes): probes lost 10 / 4 / 11 old, 3 / 8 / 1 new
(Magannatha / Pylon / Torches). Better on two maps, worse on Pylon. Neither version lost a game to it, so the practice
bot is weaker than the ladder opponent was.

**Economy, 6 normal games each (Elite AI set to Macro)**

| Time | Probes, old / new | Collected, old / new | Units, old / new |
|---|---|---|---|
| 3:45 | 32.3 / 30.7 | 4,461 / 4,652 | 3.5 / 4.8 |
| 4:30 | 40.5 / 36.5 | 6,192 / 6,288 | 8.2 / 10.0 |
| 6:00 | 57.3 / 53.0 | 10,360 / 10,266 | 17.5 / 19.0 |
| 8:00 | 72.3 / 71.3 | 18,103 / 17,826 | 39.0 / 37.5 |
| 9:50 | 70.5 / 71.2 | 25,683 / 25,220 | 52.0 / 52.7 |

- Most of that cost comes from this AI expanding late: 4 of the 6 games were read as a one-base rush. In the game
  with no such read (Persephone) we had collected more at every point.
- **Blink** finishes at about 5:56 instead of 5:15 against Terran and Protoss, and at 5:55 instead of 6:22 against Zerg.

## Not known

- Few games per cell, and built-in AIs only. The ladder will show whether it holds against real bots.
- At 3:00 we have 1 unit instead of 2, because the core starts about 7 s later. A proxy attack at 2:45 is untested.
