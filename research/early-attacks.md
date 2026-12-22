# Early attacks and where the first units stand (2026-12-22)

Noah's ask: list the common attacks of the first minutes, where they come from, and stand accordingly.
The code is `bot/early_positions.py`. Nothing is set per map.

## The attacks

Arrival times are **estimates**: build and unit times plus travel, not measured in human games. Travel is
measured: a reaper needs 21-29 s from the enemy main to ours on the 8 AI Arena maps, going by a debug-spawned
reaper on the 4.10 client. Web guides mostly give start times, not arrival times.

| # | Race | Attack | Arrives about | Comes in through | Who meets it |
|---|---|---|---|---|---|
| 1 | Terran | Reaper | 2:25-2:45 | Main cliff, or ramp | Guard stalker at the main minerals |
| 2 | Terran | Proxy marauders and marines | 2:45-3:30 | Natural opening | Army at the opening |
| 3 | Terran | Hellion run-by | 3:30-4:00 | Natural opening, then up the ramp | Army, then the guard |
| 4 | Terran | Banshee, mine or marine drop | 4:30-5:30 | Air, main edge | Guard (2 once air is seen) |
| 5 | Terran | Tank and marine push | 5:00-6:00 | Sets up outside the natural | Army goes out if it wins the fight |
| 6 | Zerg | 12-pool zerglings | 1:55-2:15 | Natural opening, ramp | Before our first stalker: zealot and probes |
| 7 | Zerg | Roach or ravager rush | 3:00-4:00 | Natural opening | Army at the opening |
| 8 | Protoss | Proxy gateway zealots, adepts | 2:00-3:30 | Natural opening | Army at the opening |
| 9 | Protoss | Oracle | 3:30-4:30 | Air, straight to a mineral line | Guard stalker, from 3:15 |
| 10 | Protoss | 4-gate | 4:30-5:30 | Natural opening, warp-ins at a pylon | Army at the opening |

## Where we stand

- **Army:** in an arc behind the natural's opening. Zealots 2 steps back, stalkers 4, sentries 6.
- **Guard:** one stalker beside the main mineral line, on the side where a reaper gets in. From the first
  stalker vs Terran (and vs Random until the race is seen), from 3:15 vs Protoss, only vs air for Zerg.
- The guard handles a lone reaper, oracle or banshee; the army stays at the opening. For anything
  the guard can't beat, or a real attack elsewhere, it joins the army.
- All of this ends at 6:30, when phoenixes and the bigger army take over.

## Why the units sat in the main

The front base was the one closest to the enemy in a straight line. On Torches and Persephone the main is
closer than the natural that way (111 vs 113 and 111 vs 118 cells), but further on foot (130 vs 120 and
168 vs 145). So on two bases the army stood in the main, 37 cells from the natural's opening. Bases are now
compared by ground distance.

## Reaper route check

| Map | Predicted entry vs real reaper |
|---|---|
| Persephone, Pylon | 1 cell off |
| Ley Lines, Magannatha, Ultralove | 2 cells off |
| Incorporeal, Torches | 4 cells off |
| Site Delta | 15 cells off (it came over the cliff from the natural) |

## Staged attacks, old positions against new

Each attack is debug-spawned at the enemy main at a fixed time and scripted to attack. Same build (main after
PR 26) apart from the positions, 2 maps (Torches, Ley Lines), 4 games per cell. Average lost by us:

| Attack | Probes, old | Probes, new | Army value, old | Army value, new |
|---|---|---|---|---|
| 1 reaper (2:02) | 2.8 | 1.5 | 0 | 0 |
| 12 zerglings (2:30) | 8.2 | 8.5 | 25 | 106 |
| 3 marauders, 4 marines (2:45) | 9.0 | 7.2 | 462 | 650 |
| 7 roaches (3:10) | 16.8 | 14.2 | 356 | 506 |
| 4 hellions (3:15) | 20.2 | 17.0 | 0 | 0 |
| 1 oracle (3:30) | 8.8 | 9.8 | 0 | 0 |

- Four games per cell is noise-level: single results range from 10 to 21 probes in the same cell.
- Read it as **about even**: slightly fewer probes lost, slightly more army lost. Standing at the opening does
  not win these fights by itself, because we only have 1 to 4 units there at that time.
- Hellions still get past 3 units and kill 12-19 probes. More units by 3:30, or a zealot holding the gap,
  is the next thing to try.
- A guard alone let staged reapers escape. So with fewer than 4 other units, they help the guard.

## Rushing AI, old positions against new

CheatInsane AI set to `AIBuild.Rush`, capped at 7:30. "Wiped out" means we have at most 7 probes left at the end.

| Comparison | Old wiped out | New wiped out |
|---|---|---|
| Protoss, main after PR 27, same seed per pair, Torches and Ley Lines | 6 of 8 | 4 of 8 |
| All races, main after PR 26, unpaired | 2 of 12 | 3 of 12 |
| All races, on the unmerged army preservation branch, same seed per pair | 6 of 16 | 6 of 16 |

- No clear difference in wins. The change puts units where Noah wants them without making rushes worse.
- **The real problem is army size vs a Protoss rush:** 2 or 3 units meet about 5 stalkers and 2 zealots at 3:45,
  then new units walk in one at a time. Better positions can't fix that. CheatInsane gets extra income, so a
  human rush is smaller.
- Always set the AI's build (`Computer(race, difficulty, AIBuild.Rush)`) and the seed when comparing. With the
  build left random, one side faced early attacks the other never saw, and the comparison misled us at first.
