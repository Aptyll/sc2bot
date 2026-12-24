# Which fights to take

2026-12-24. Why our army lost mid-game fights it should have won, and what the bot now does once two armies meet
(`bot/judge.py`, `bot/fight_sim.py`, `bot/answer.py`, `bot/way_home.py`).

## What went wrong

From 59 ladder replays we cut 545 fights, 248 of them big (at least 1,500 resources lost by both sides in 25 seconds).

**Army cost, which the bot decided on, says little about who wins a big fight.** Even with four times their army we lost more than we killed:

| Our army cost against theirs | Big fights | We lost | We killed | Won |
| --- | ---: | ---: | ---: | ---: |
| smaller | 53 | 82,575 | 75,775 | 40% |
| 1 to 2 times | 99 | 168,825 | 185,825 | 64% |
| 2 to 4 times | 57 | 60,350 | 93,725 | 68% |
| more than 4 times | 39 | 51,325 | 39,300 | 51% |

Stepping through the worst ones, it is nearly always one of these:

1. **Nobody decides for the whole army.** Every stalker steps back while it reloads, so a big army stops at the edge of its range.
   Only 25 to 35% of the units shot in the lost fights after 9:00. Tungsten, 11:57: 48 stalkers stood below a ramp and died to two siege tanks.
2. **Walking home without shooting.** In the losses to Enyo and yenniku, 1 unit fell before the army turned round and 62 in the 45 seconds after.
   "Home" was the rally point, and that jumped to another base halfway.
3. **The whole army turns round for a raid.** The target was the enemy closest to the middle of our bases. Against Prodoc the
   army turned round 24 times in two minutes, and 28 units chased 4 zealots while the real army shot at them.
4. **Leaving a fight we are winning.** The retreat rule compared the units within 14 of the army's middle, which is empty ground when the army is in
   two parts (Vesper, 10:04).

## What the bot does now

**Once armies meet, it plays the fight out in its head** (`fight_sim.simulate`, once a second, about 40 ms): both armies walk at each other over the real
terrain, block each other and the ramp, shoot what is in range, and splash hits neighbours. That and the plain strength of both sides
(damage per second times hit points) give one score, roughly log2(killed / lost). From 6:30 on.

**It counts the enemies it can't see.** At the first contact we see about a quarter of the army we will be fighting 12 seconds later.
What the fight really was, in 193 first contacts from 63 ladder games, against what we could have counted:

| Counted at first contact | Share of the real enemy army | Correlation with it |
| --- | ---: | ---: |
| Enemies in sight | 23% | 0.35 |
| Seen in the last 10 seconds (the first version) | 40% | 0.50 |
| Seen in the last 60 seconds and close enough to have walked here | 89% | 0.71 |
| **The same, last 120 seconds** | **100%** | **0.73** |

| Score | Everyone |
| --- | --- |
| 0.4 and up (1.0 against short-ranged enemies) | **goes in**. Nobody steps back, so everyone shoots |
| in between | **keeps the distance**, the old micro: step back while reloading |
| below 0 (-0.5 once fighting) | **leaves**, all together, shooting whenever a shot is ready. Not at our own base: behind us are only probes |

- Short-ranged enemies (zerglings, roaches, zealots, banelings) move both bars away from the middle by up to 0.6: they pay for every step
  back, and they run down whoever leaves. In a test game 61 units that went in against ultralisks and banelings lost 29 in 15 seconds.
- **Waiting for the tail** (`BULWARK_JOIN`): when only the head of a long column has met them and would lose, but everyone together would win, the head
  steps back to the rest for up to 8 seconds. Before, one such moment sent a whole attack home.
- Full supply and money in the bank lower it by 0.5: we rebuild what we lose.
- If a fight goes much worse than predicted (a fifth of the group lost in 12 seconds, for less than half of that), it is called off anyway.
- After leaving, the next attack goes somewhere else for 90 seconds.
- **One way home** (`way_home.py`): to one finished base that isn't behind the enemy, and to the same one until the army is there.
- **Raids** (`answer.py`): enemies that stand together are one group. The army goes to the most valuable one, and each small group gets a few units, 1.6 to 2.5 times its worth.
  Units seen near a group in the last 20 seconds count for it: of 482 small groups near our bases (63 ladder games) 138 were the front of an army 10
  seconds later. That rule recognises 85 of them and takes 18 of the 344 raids for an army. With 12 seconds and half the distance it was 40 and 2.

Switches: `BULWARK_JUDGE=0`, `BULWARK_ANSWER=0`, `BULWARK_JOIN=0`. The bars are the `JUDGE_*` numbers in `bot/config.py`.

## How it was tested

`tools/restage_fights.py` puts 237 of those ladder fights back on the map: the same units on the same spots, our bot against an enemy that attacks
without micro. That compares two versions of our bot. It doesn't predict a ladder result.

**Going in or keeping the distance** (102 fights, nobody leaves):

| | We lost | We killed | Killed per lost |
| --- | ---: | ---: | ---: |
| Main: always keep the distance | 120,425 | 242,175 | 2.01 |
| Always go in | 138,075 | 250,450 | 1.81 |
| Go in from a score of 0.4, else keep the distance | 114,100 | 259,575 | **2.27** |

Per fight that is 233 resources better than main (standard error 81). The gain is largest against Terran (1.24 to 1.47) and Zerg (3.90 to 4.89). Against Protoss there is none (22 fights).

**The prediction** was checked on fights it was not fitted to: it named the winning side in 90% of them. On the replays themselves it does
much worse (it separates won from lost big fights only slightly better than army cost, 0.60 against 0.57 where 0.5 is a coin flip),
because there the result also depends on who walked away halfway.

**Leaving:**

- Before the shooting starts it costs almost nothing: 1 to 5% of the army in 42 fights we would have won. In the 5 worst fights it cost 37%: zerglings catch us.
- Six seconds into a fight it costs about a quarter of what is left, whatever we do. Shooting on the way decides what we get for it (19 fights each):

| Way home | Lost on the way | Killed on the way |
| --- | ---: | ---: |
| Main: walk without shooting | 23,750 | 5,075 |
| Fire every shot that is ready | 23,900 | **13,750** |
| The same, and all stalkers blink away first | 23,700 | 13,275 |

- In all 6 fights against Zerg that looked even or lost, fighting on at a distance came out better than leaving. That is why the bar is lower against short-ranged units.

**Tried and dropped:** stepping back between shots while going in (no difference in 69 fights), blinking away together (table above), leaving fights at our own
base (lost a game that main holds), a fight score fitted per race (no better choices).

**Full games: not shown to be better.** Six pairs against the built-in AI (CheatInsane, same seeds, up to 16:40) with a version before the last two
fixes: 141,300 killed for 115,950 lost (1.22) against 141,125 for 84,950 (1.66) for main, 2 wins and 1 loss against 1 and 1. Two causes turned up:

- It went in against ultralisks and banelings, where keeping the distance loses almost nothing. The bar to go in is higher now.
- It judged a fight by the few enemies in sight. Of 6 fights it scored between 1 and 2, all together ended 11,900 killed for 13,000 lost. Now it
  counts those out of sight too (table above).

Both are fixed. Three of these games were played again to look for errors, by then with dodging and better sight merged in as well:

| Same map, opponent and seed | Main before | First version | With the fixes |
| --- | --- | --- | --- |
| Terran, Persephone | 26,750 for 13,450, undecided | 20,550 for 21,725, undecided | 18,750 for 4,325, **won at 11:52** |
| Zerg, Ley Lines | 37,850 for 12,125, undecided | 19,075 for 28,000, undecided | 49,525 for 9,025, undecided |
| Protoss, Incorporeal | 14,475 for 13,800, undecided | 29,525 for 36,250, undecided | 43,075 for 22,925, undecided |

Three more with the merged version (PR 48) were less good:

| Same map, opponent and seed | Main before | First version | As merged |
| --- | --- | --- | --- |
| Terran, Torches | 21,425 for 24,125, undecided | 33,000 for 6,625, won | 27,000 for 3,300, **won at 14:00** |
| Zerg, Magannatha | 38,400 for 7,250, won at 15:31 | 37,125 for 10,600, won | 37,275 for 26,025, undecided |
| Protoss, Incorporeal | 14,475 for 13,800, undecided | 29,525 for 36,250, undecided | 12,775 for 33,900, **lost at 15:33** |

All six together: 1.89 killed per lost against 1.81 for main. So in full games the fight choices are **neither better nor worse so far**. One fight can
move such a game by 10,000. **The ladder decides.** Compare trades from 6:30 on with the games before, and switch it off if they got worse.

**What went wrong in the lost Protoss game**, and in replays of its 10:00 attack (12,000 of theirs against 11,000 of ours):

- The army left our bases to meet an attack that looked even. 24 units met 44 of theirs 14 away from the closest base and were
  pushed back to it: 3,000 lost for 1,100 in 20 seconds. The old rules wait at home unless we have 1.15 times their army. Now the forecast has to be clearly good (`JUDGE_GO_OUT`), except against
  tanks and lurkers, which shell us from where they stand.
- An attack that is called off within 20 of one of our bases now stays and defends it. Before, the army could walk to another base and give this one
  away. Leaving a fight at our own base had already lost a test game that the old rules hold (see "Tried and dropped").
- While the army was away, a guard of 1, 5, 9, 14 units went back one after the other against a "raid" worth 900 to 1,700. It was the front of 12,000.
  The guard and the recall now count who was seen right behind a raid, like `bot/answer.py` does.
- 4 of 19 units were sent round their army to a single Stalker behind it. No squad goes to a group beside or behind the big one any more, or to one
  that is mostly out of sight.
- In an even fight one to three units at a time still left for single enemies, because 12% of the army was always free to go: 13 times in 46 seconds in a
  copy of a ladder attack (Slenderina). Now only what is left over beyond 1.3 times the big group may leave.
