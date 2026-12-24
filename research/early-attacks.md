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

## Lookouts: the ways in, not the shortest road (2026-12-24)

Lost ladder game against Minomega (Protoss, Magannatha, 10:15): 7 stalkers, an immortal and 3 zealots stood in front of our third base at
5:32, and we had noticed them 8 seconds before. Three stalkers and a zealot of ours were somewhere else on the map. Two reasons:

- **One lookout on the shortest road from their main sees little.** An army that comes from its own third base, or walks around, passes it.
  Every cell of a map lies on some way from their main to one of our bases, and the longer the detour, the less likely it is (a detour of
  6 cells counts half, more than 16 not at all). The cells at the same walking distance from our bases are a line across all these ways.
  `bot/lookouts.py` picks the places on such a line that together see most of it. Share of the ways that are seen, average of 14 maps:

  | Our bases | The old lookout | One at the new place | Two | Three | Two, worst map |
  |---|---|---|---|---|---|
  | 2 | 45% | 75% | 98% | 100% | 93% |
  | 3 | 38% | 57% | 87% | 96% | 68% |
  | 4 | 34% | 53% | 83% | 95% | 66% |
  | 5 | 25% | 46% | 72% | 88% | 60% |

- **At 5:00 nobody stood there at all.** The place on the road moved by 6 cells, which counted as a new place: its lookout went back to the
  army, and a zealot for a watchtower took the last free seat. Now a place that moves takes its lookout along, and the first places are
  filled first.

Also new, for armies below 16 units: everybody who is out comes home the moment a push is on its way, the guard in our main included.

The attack of that ladder game played again from 4:50 on: noticed at 5:15 instead of 5:24. Five other early Protoss attacks from ladder games,
copied, one game each: with Minomega's units the warning came at 5:04 instead of 5:16 (4,200 killed for 2,400 lost instead of 3,275), LiquidP and
Seraph about equal or a little better. The one-base attack of ProbePils at 4:00 comes before any lookout stands: four games, held once, with the old
lookouts, and lost three times, with old and new ones.

## Small fights against Protoss before 6:30 (2026-12-24)

Ten test matches against the ladder's ten best bots: 4 won, 6 lost, three of them before 9:00. Deimos and negativeZero (both Protoss)
came at about 4:00 with 4 to 10 units that shoot together, step out of reach while they reload and pull hurt ones out. They killed 7,275
of ours for 350 and 2,600 for 250. Our unit control is as good as theirs when everybody is there (5 Stalkers against 5 in the open:
438 killed for 306 lost). But ours were never all there: a unit went forward or stood depending on what it saw itself.

`bot/skirmish.py` (`BULWARK_SKIRMISH=0` turns it off) decides for the group, from the first enemy near us until the judge takes over at 6:30:
fight together, or go back together. `tools/restage.py --skilled` plays their army the way those two do (`tools/duelist.py`).

**Rounds at our real natural**, both sides get a new unit every 10 to 14 seconds, 45 seconds each. Worth killed / lost per round:

| Ours, then theirs | Before (3 rounds) | Now | Rounds |
|---|---|---|---|
| 5 Stalkers and 2 Zealots in two groups, against 4 Stalkers | 394 / 640 | 278 / 219 | 15 |
| 3 Stalkers, a Sentry and 2 Zealots, against 2 Stalkers and an Immortal | 314 / 674 | 249 / 405 | 28 |
| The same against 3 Stalkers and an Immortal | 235 / 1,001 | 192 / 988 | 3 |

**Their attacks played on** with today's bot for 110 seconds, army worth killed / lost:

| Attack | Before | Now, every run |
|---|---|---|
| Deimos 3:53, played with good control | 0 / 1,800 | 175 / 200, 175 / 200, 175 / 200, 0 / 1,450 |
| negativeZero 3:53, played with good control | 0 / 1,725 | 0 / 1,525, 0 / 1,450, 0 / 1,625, 700 / 1,375 |
| Deimos, plain attack orders | 2,100 / 450 | 1,925 / 200 |
| negativeZero, plain attack orders | 350 / 1,725 | 350 / 800 |

**Bigger armies**: 22 recorded attacks at 3:50 to 5:30, both sides played by a complete bot with what they had, 45 seconds, nobody builds
(`/mnt/project-files/pvp-army/fight-tools`). Share of our army left minus share of theirs: +0.09 with the rule, +0.03 without, better in 16
of 22, a difference of 0.06 ± 0.03. So it helps a little there too, and it hurts nowhere clearly.

- Single runs swing a lot: the same version lost 275 in one run and 1,000 in the next.
- **Control doesn't replace units.** negativeZero has an Immortal at 3:55 and twice our army at 4:30, from more gateways. That is still lost.
- **Only against Protoss.** With it, early Roaches (built-in AI, four games) killed our natural twice and the whole bot once, without it never:
  Stalkers shoot further than Roaches and walk faster, so each one can shoot and step back for as long as it likes. Against early Marines,
  Hellions and Cyclones there was no gain either.
- Tried and left out: probes that join at the nexus (they died for nothing: 414 / 1,947 instead of 211 / 1,528), hurt units that always
  leave (an even fight was lost without them), and going up our ramp as soon as we are at 0.6 of their strength (the natural fell in fights
  that we could hold). Below 0.45 everybody goes up the ramp.
- Tried and left out: an all or nothing choice when they stand in front of our place, fight to the end from 0.8 of their strength on, below that
  leave up the ramp before they shoot. The same in the small rounds (287 / 322 instead of 249 / 405), worse in the fights with bigger armies
  (0.07 ± 0.04 worse in 9 of them, better in 2).

## A few runners before 6:30 (2026-12-24)

Before 6:30 the whole army went for the enemy closest to our bases. So one Zergling that ran through them had all of our Stalkers behind it. In
our first match against Atlas (the best bot of the ladder) 13 Stalkers followed one Zergling from the third base into the main at 5:47, while
three Zealots stood alone against 14 others. Seconds with enemies near our bases before 6:30, and how many of them the whole army spent on a
group worth at most 6% of it:

| Games | With enemies near | Led around |
|---|---|---|
| Atlas, 6 matches (lost all) | 407 s | 240 s |
| 23 ladder games against Zerg | 508 s | 106 s |
| 23 ladder games against Protoss | 928 s | 65 s |

Now the rule from after 6:30 (a few units go to each small raid, the army stays, `bot/answer.py`) also holds earlier, once we have 7 units and only
for such tiny groups. A squad is at least 1.5 times as strong as its raid, and Zealots go last: they catch nobody.

**Practice**: from 4:00 on one enemy runs from base to base and never fights, at 5:30 an attack comes at the base our army is furthest
from. Until 6:30, army worth lost / killed:

| Runner, then the attack | Before | Now |
|---|---|---|
| Zergling, 36 Zerglings (Pylon) | 250 / 1,300, 4 probes lost | 350 / 1,125, no probe lost |
| Zergling, 36 Zerglings (Torches) | 0 / 50 | 0 / 125 |
| Reaper, 18 Marines (Persephone) | 600 / 3,000 | 600 / 3,500 |
| Adept, 5 Zealots and 3 Stalkers (Ley Lines) | 200 / 1,775 | 0 / 3,525 |

**The rush defence did the same.** It gathers everybody in the mineral line when our units near a base are weaker than the attackers, and counted
only those within 25 cells of it. So with the army at the natural one Zergling in the main was stronger than nobody, and all 14 units ran to it.
Now it stays out when all of ours, wherever they stand, are 3 times as strong (`BULWARK_RUSH_CRUSH`). Two Zerglings, then 28 on Magannatha: 2
probes lost, before 9 and 10.

One game each, so this only says that nothing got worse. Tried and left out: squads for bigger raids as after 6:30 (up to 14% of our army): 9
Stalkers met 16 Zerglings and lost one, where all 15 of ours together lost none.
