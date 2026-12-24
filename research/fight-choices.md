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
(damage per second times hit points) give one score, roughly log2(killed / lost).

| Score | Everyone |
| --- | --- |
| 0.4 and up | **goes in**. Nobody steps back, so everyone shoots |
| in between | **keeps the distance**, the old micro: step back while reloading |
| below 0 (-0.5 once fighting) | **leaves**, all together, shooting whenever a shot is ready. Not at our own base: behind us are only probes |

- Short-ranged enemies (zerglings, roaches, zealots) move the lower bar down by up to 0.6: they pay for every step back, and they run down whoever leaves.
- Full supply and money in the bank lower it by 0.5: we rebuild what we lose.
- If a fight goes much worse than predicted (a fifth of the group lost in 12 seconds, for less than half of that), it is called off anyway.
- After leaving, the next attack goes somewhere else for 90 seconds.
- **One way home** (`way_home.py`): to one finished base that isn't behind the enemy, and to the same one until the army is there.
- **Raids** (`answer.py`): enemies that stand together are one group. The army goes to the most valuable one, and each small group gets a few units, 1.6 to 2.5 times its worth.

Switches: `BULWARK_JUDGE=0`, `BULWARK_ANSWER=0`. The bars are the `JUDGE_*` numbers in `bot/config.py`.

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

FULLGAMES
