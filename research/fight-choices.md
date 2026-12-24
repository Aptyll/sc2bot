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
| The same, last 120 seconds | 100% | 0.73 |

"Close enough" meant 30 cells and 3.5 more for each second since then, so after half a minute the whole map. Whoever was seen far away mostly stayed there: in
all 1,687 contacts (also during a fight) counting no more than 10 seconds of walking is off by 634 resources on average instead of 723, and it takes a small
group for an army 118 times instead of 170. That is the rule now.

| Score | Everyone |
| --- | --- |
| 0.4 and up (1.0 against short-ranged enemies, 1.4 against Marines and Marauders) | **goes in**. Nobody steps back, so everyone shoots |
| in between | **keeps the distance**, the old micro: step back while reloading |
| below 0 (-0.5 once fighting) | **leaves**, all together, shooting whenever a shot is ready. Not at our own base: behind us are only probes |

- **Further than 20 from our bases it takes 0.4 more** to go on, and up to 0.6 more on top against Immortals, tanks, Colossi, Archons and Lurkers (see
  "The first ladder loss" below).
- **A charge stays a charge.** One look differs from the next by 0.5 and more, because units walk in and out of the circle. In 14 test games the army changed from
  charging to stepping back 54 times, often after one second. Now half of the last score stays in, and a charge ends at 0 instead of 0.3.

- **Far more than they have there, away from home:** an even trade is good enough (`BULWARK_JUDGE_LEAD`). At a score of log2(theirs / ours) everybody dies on both
  sides; 0.5 above that we stay. Up to 1.4 times their army this changes nothing, at twice their army the bar is 0.5 lower, at three times 1.1. See
  "Going home from a fight we could afford" below.
- Short-ranged enemies (zerglings, roaches, zealots, banelings) move both bars away from the middle by up to 0.6: they pay for every step
  back, and they run down whoever leaves. In a test game 61 units that went in against ultralisks and banelings lost 29 in 15 seconds.
- **Waiting for the tail** (`BULWARK_JOIN`): when only the head of a long column has met them and would lose, but everyone together would win, the head
  steps back to the rest for up to 8 seconds. Before, one such moment sent a whole attack home.
- Full supply and money in the bank lower it by 0.5: we rebuild what we lose. With more bases than they have it is up to 1.5 more, as far as
  the bank and the gateways replace the losses within a minute, and never when they could finish us after the fight (`BULWARK_BANK_PAYS`, see
  "Full supply and a full bank" in [spending.md](spending.md)).
- If a fight goes much worse than predicted (a fifth of the group lost in 12 seconds, for less than half of that), it is called off, unless the forecast is
  still good enough after how badly it went is taken off (`BULWARK_WRONG_ASKS`). With more of ours a few seconds away the group steps back to them first.
- After leaving, the next attack goes somewhere else for 90 seconds.
- **One way home** (`way_home.py`): to one finished base that isn't behind the enemy, and to the same one until the army is there.
- **Raids** (`answer.py`): enemies that stand together are one group. The army goes to the most valuable one, and each small group gets a few units, 1.6 to 2.5 times its worth.
  Units seen near a group in the last 20 seconds count for it: of 482 small groups near our bases (63 ladder games) 138 were the front of an army 10
  seconds later. That rule recognises 85 of them and takes 18 of the 344 raids for an army. With 12 seconds and half the distance it was 40 and 2.

- **Once they are upon us, everybody fights** (`BULWARK_UPON_US`). We don't walk out of our bases to an even fight: below a score of 0.4 the army waits at the base they come for.
  That "no" ends when a good part of their army is near most of ours. See "Walking back while the front row fights" and "Everybody stays until they are upon us" below.

- **All of our groups in one fight count together** (`BULWARK_JUDGE_TOGETHER`), and **a fight that goes better than forecast isn't called off so easily**
  (`BULWARK_JUDGE_TREND`, 0 is off). See "Leaving fights we were winning" below.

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
  The guard and the recall now count who was seen right behind a raid, like `bot/answer.py` does. Not when most of them are in a
  fight with our attack: one zergling took half of the army out of a fight we were winning (`BULWARK_FOUGHT`, see against-zerg.md).
- 4 of 19 units were sent round their army to a single Stalker behind it. No squad goes to a group beside or behind the big one any more, or to one
  that is mostly out of sight.
- In an even fight one to three units at a time still left for single enemies, because 12% of the army was always free to go: 13 times in 46 seconds in a
  copy of a ladder attack (Slenderina). Now only what is left over beyond 1.3 times the big group may leave.

## The first ladder loss with it: NexusPrime

Protoss, 23:06, 249 army units lost. At 9:46 a strike of 50 met their army of 31 at a ramp, 63 cells from our closest base. The forecast said 0.6 to 0.9: go in. After ten seconds it said
0, the army stepped back to the foot of the ramp and stayed there. A third of it shot, 6 Immortals did the rest: 6,575 lost for 2,650. Four more attacks went the same way.

So how good is the forecast in real ladder fights? 248 big ones of the 63 games, all fought by the bot before this change:

| Where | Fights | Score said | It was (log2 of killed / lost) |
| --- | ---: | ---: | ---: |
| within 20 of one of our bases | 93 | 0.20 | 0.44 |
| 20 to 40 away | 59 | 0.81 | -0.01 |
| further | 96 | 1.46 | 0.34 |

At home it is right. Out there it promises too much. Taken apart over 205 fights with a score between -0.5 and 2 (errors from drawing whole games again):

| | Result against the score |
| --- | ---: |
| further than 20 from our bases | -0.4 +- 0.2 |
| at least 15% of their army are Immortals | -0.6 +- 0.2 |
| at least 20% are tanks, Colossi, Archons, Disruptors or Lurkers | -0.5 +- 0.3 |
| they stand on higher ground | -0.2 +- 0.4, so nothing we can see |

- New units explain little of it: within 25 seconds they add 31% to their side and 17% to ours.
- The simulation of the fight itself is not wrong: the same units on the same spots, both sides attacking, did better than the score out there. What the ladder bots do with
  Immortals and tanks, and what our army did far from home (arriving in parts, turning back halfway), is not in it.
- What asking for more would have changed in the 276 away fights, with the numbers for each game taken from the other games:

| Start a fight away from home at | Taken | Killed per lost | Declined | Killed per lost |
| --- | ---: | ---: | ---: | ---: |
| score 0, as before | 231 | 1.27 | 45 | 0.86 |
| **score 0 after these corrections** | 194 | **1.50** | 82 | 0.81 |

- With the Immortal's Barrier in the simulation (100 more hit points while its shields are full) the numbers stay the same: 0.4 and 0.6 decline 80 of the 276, 0.79 killed per lost.
- **The steadier charge** was played in 43 staged ladder fights: 2.33 killed per lost against 2.16 before, 150 resources better per fight (standard error 95). All of the
  gain is against Zerg (2.90 to 3.76, 21 fights), against Protoss and Terran there is none. The army turned round 10 times instead of 29.
- **Tried and dropped:** letting units walk 3.5 cells a second when `answer.py` looks for the army behind a raid. It finds 18 more of the 138 fronts, and takes 45 more of the 344 real raids for one.
- **Tried and dropped:** learning from the earlier fights of the same game. How much worse than its score one fight went says next to nothing about the next one (correlation 0.08 to 0.14).

Three games with all of this in, stopped after 1,000 seconds at the latest, one each and without errors:

| Against | Killed | Lost | |
| --- | ---: | ---: | --- |
| a copy of NexusPrime (`tools/ghost.py`, its whole army from the replay) | 25,975 | 5,900 | won at 13:28; it had also been beaten twice just before this change |
| built-in AI with double income, Zerg | 29,600 | 8,515 | undecided |
| the same, Terran | 11,850 | 8,925 | undecided |

The Terran game shows the risk. Three strikes met a whole army between 10:47 and 12:52. Two turned back at first contact, one was called home to defend, and together they killed 2,650 and lost nothing.
By 14:00 the bot guessed the Terran army at 1.3 times ours, and the next strike left at 15:04. The version before this change killed 36,750 for 14,225 there, in a game that went differently
from the start.

These numbers come from fights of the old bot, which stepped back in every fight. The new one may do better out there. If it does, or if ladder logs show strikes that keep turning back at first contact and
none that lands, `JUDGE_AWAY` and `JUDGE_HARD` in `bot/config.py` are the numbers to lower.

## Against Protoss the score is right now (2026-12-24)

It does better out there. [mid-game-strikes.md](mid-game-strikes.md) lists six things an attack threw away once it was there, all fixed the same day. After that we took 28 attacks between
6:30 and 9:40 against a practice Protoss, with an army like that of the strongest human players, and played each on for 60 seconds:

| 28 attacks | log2(killed / lost) |
| --- | ---: |
| what the score had said | 1.7 |
| what the bot made of it (0.4 less far from home, up to 0.6 less against Immortals) | 0.7 to 0.9 |
| what really happened | **1.6** |

So the bot asked for twice the odds it needed. Eleven attacks that had gone home in whole games were played on both ways, one to two times each, for 60 seconds (killed minus lost):

| Attack | Stay | Go home |
| --- | ---: | ---: |
| World of Sleepers, 7:16 | +4,750 | +2,812 |
| five on Incorporeal and Magannatha, 6:44 to 12:25 | +3,828 | +1,700 |
| Torches 10:13, Incorporeal 10:53, World of Sleepers 13:48 | +6,075 | +3,283 |
| Pylon 10:10, five units left | -650 | +450 |
| World of Sleepers 11:10, their whole army stood there | -175 | +6,163 |

Now it is 0.2, and up to 0.2 more against Immortals, only against Protoss (`BULWARK_PVP_AWAY`, `BULWARK_PVP_HARD`). Not zero, because the practice Protoss doesn't do what a good person does: hold the
top of a ramp, use batteries, storms or Disruptors. One test game says the score is too careful against Terran, too. That is not enough to change it there.

The last line is why the score still decides. There it said 0.0, and the new version left as well: +5,375, twice played.

**A bad start.** The attack on World of Sleepers had 36 units (6,160) against 3,850. Its first ten came through a narrow way and lost 1,575 for 525 in six seconds, and the rule for fights that go
wrong sent everybody home, whatever the forecast said (1.3). The first ones of a long column always trade badly. Now that rule asks the forecast, less what the last 12 seconds say about it:
with 22 left against 12 we stay, with 22 against 22 we leave, and after half of the army died for nothing we leave in any case.

Whole games on the maps of the friend, same practice Protoss: won at 7:20 (Ephemeron) and 8:53 (Triton), undecided at 14:00 on World of Sleepers, where nobody attacked before 10:00.
Tried and dropped: the head of the column steps back until all are there. In seven attacks played on it killed 24,575 more than it lost, without it 27,354.

## Going home from a fight we could afford

Against a copy of yenniku (Terran) an attack with 4,450 met 2,325 at 7:40 and left without a shot: the fight would have cost 3,106 for 1,231. The same attack in
another run stayed, lost 1,400 for 2,800 and destroyed the base. Whoever has twice their army and trades evenly stands alone in their base afterwards, with more units
on the way. Hence the lower bar.

53 of the restaged ladder fights in which we had 1.35 to 3 times what they had, one run each with and without it:

| | Fights | Called off | Lost | Killed | Killed minus lost, per fight |
| --- | ---: | --- | --- | --- | ---: |
| we attack | 19 | 3 -> 1 | 6,700 -> 8,625 | 53,700 -> 60,975 | +282 (standard error 255) |
| they attack | 34 | 11 -> 8 | 20,775 -> 24,525 | 77,650 -> 80,700 | -21 (standard error 54) |

Nearly all of the gain is one fight that used to be called off (+4,825 against LFUX). So it is rare and not worse, more these fights can't say. At home it gains nothing, and
the rule is only for fights away from our bases. Four early ladder moments played on for 200 seconds were about equal (+130 on average).

## Stimpack: counted, tested, left out

20 of 27 Terran opponents on the ladder had it. Marines and Marauders with Stimpack run and shoot half as fast again, for 10 and 20 hit points. The simulation knows
that only while they are using it. A version that remembered it for the rest of the game and counted it for all of them was built and tested on 78 ladder fights with a score between
-0.5 and 2, against Terrans who had it and at least 30% Marines and Marauders. Off = what really happened minus the score, in the same log2 numbers:

| | Off, all | Off, at home | Off, away |
| --- | ---: | ---: | ---: |
| Stimpack not counted | -0.30 (standard error 0.13) | -0.02 | -0.46 |
| counted | -0.07 (standard error 0.14) | +0.13 | -0.19 |

**The score gets more honest, the choices don't get better.** The bot already asks for more odds away from home, and that covers it: of 127 away fights against Terran it takes 84 at 1.30 killed per
lost and declines 43 at 0.81. With Stimpack counted and half of the extra odds it would take 85 at 1.27 and decline 42 at 0.83.

Staged fights against a Terran who steps back between shots like a person: 54 Marines, 16 Marauders, 6 Medivacs and 3 tanks, worth 6,725, everything upgraded. Share of our army that was left,
average of two to six rounds (theirs in brackets if any was left; one round differs from the next by about 6%):

| Our army | Worth | Nobody goes in | Everybody goes in | The bot as it is | Stimpack counted, goes in later |
| --- | ---: | ---: | ---: | ---: | ---: |
| Stalkers, Zealots, Immortals, Sentries | 7,400 | 0 (39%) | 0 (53%) | 0 (35%) | 0 (42%) |
| four Colossi in it | 9,050 | 52% | 28% (15%) | 43% (1%) | 44% |
| bigger | 11,225 | 33% | 21% (6%) | 35% | 33% |
| twice their army | 13,450 | 49% | 50% | 50% | 46% |

- **Running into stimmed Marines is wrong** unless we have twice their army, and even then it gains nothing. The table above says the bot loses little by it. 114 more
  staged fights say it loses a lot (killed / lost per fight, 12 to 18 fights each, error 100 to 330):

| Fight | The bot decides | Nobody goes in |
| --- | ---: | ---: |
| 13 Stalkers, 4 Zealots, 2 Colossi against 32 Marines, 7 Marauders, 3 Medivacs, a tank that step back between shots | 2,880 / 2,610 | **3,230 / 1,990** |
| 20 Stalkers, 14 Zealots, 3 Colossi against 50 Marines, 14 Marauders, 5 Medivacs, 2 tanks that step back between shots | 4,790 / 4,980 | **5,220 / 4,015** |
| the first one against the same army that only attack-moves | 3,340 / 1,860 | 3,340 / 1,760 |
| the second one, only attack-moves | 5,420 / 4,140 | 5,480 / 4,040 |

  So since 2026-12-24, 12:00 UTC, the bar to go in is 1.0 higher against an army that is at least 70% Marines, Marauders and Medivacs (`JUDGE_CLOSE_IN_BIO`,
  `BULWARK_CLOSE_IN_BIO=0` for the old rule), and nothing changes below 40%.
- An army worth 10% more than such a push loses everything and leaves them a third. Only Colossi changed that.
- **Looked at and dropped:** counting a fight 20 to 25 cells from our bases as one at home. 26 ladder fights there went 0.60 worse than their score (standard error 0.20), like all others away from home.

## Bases with a Planetary Fortress, cannons, bunkers or spines

2026-12-24, a test game on Ephemeron against the computer with double income. At 14:02 a strike of 22 units left a base because of "losses to something we can't see", at 14:27 the
whole army of 35. Both times the only thing that shot at them was a Planetary Fortress, with 238 and 510 of its 1,500 health left.

- **A lone building was no enemy.** The judge looked for units only. Without one in sight, losing three Stalkers counted as an invisible attacker, and everybody left.
- **Most of the army stood outside.** With an attack order the first ones stop at the edge of their range and shut the others out: 5 to 10 of 32 units shot at the fortress.
- **SCVs repair it faster than 20 Stalkers shoot it down.** Ten of them kept it above 1,400 health while 22 Stalkers fired at it. Each SCV dies from three or four shots.

Now (`BULWARK_FORTS=0` for the old rules): buildings that shoot are part of the fight the judge plays out, also alone. The share of one that we shot away counts as killed, because the score of
the game shows nothing until it falls. Units with nothing else in front of them shoot the workers beside it first, and step closer while they reload when we are clearly stronger.

Staged with the whole bot, a strike of 22 Stalkers (3,850) next to the base, all upgrades on both sides, two games each (script: fort_lab.py in the project files):

| The base | Before | Now |
| --- | --- | --- |
| Planetary Fortress, SCVs repair it | gave up twice, lost 525 and 1,050, killed 150 and 250 | fell in both, lost 525 and 700, killed 1,300 |
| the same with 12 Marines and 3 Marauders | gave up twice, lost 700, killed 975 | fell in both, lost 700, killed 2,275 |
| two bunkers with 8 Marines | gave up once, 700 lost | fell in both, 525 lost, 15 seconds sooner |
| four cannons and two batteries | fell, 525 lost | fell 7 to 10 seconds sooner, 350 lost |
| four spines and two Queens | fell, 350 lost | fell 3 to 4 seconds sooner, 175 and 350 lost |
| Planetary Fortress with 28 Marines and Marauders and 3 sieged tanks | leaves, about half lost | the same |

Ten Stalkers are too few for a fortress that is being repaired, before and now. They leave, but take ten SCVs with them.

## Walking back while the front row fights

Found by the thread that works on Terran, in every recorded push of its practice opponent (`tools/bio_lab.py`): their army came at us, the judge said "not worth walking out for", and the army's target
was our base. Units with an enemy within 12 fought, everybody else walked back. At 8:41 that was 32 of 42 units for 3.2 seconds, and after a second of "yes" 14 of 36 for another 4.2.

Now the fight is on as soon as half of the army has an enemy within 15, and for 4 seconds after that. The same three pushes at 8:20 to 9:10, one game each, what stood at 10:20:

| Seed | Before: killed / lost | Our army v theirs | Now: killed / lost | Our army v theirs |
| --- | --- | --- | --- | --- |
| 4 | 8,025 / 6,600 | 7,375 v 850 | 7,925 / 6,150 | 7,725 v 775 |
| 5 | 6,200 / 7,075 | 7,700 v 2,775 | 8,425 / 3,300 | 8,550 v 0 |
| 6 | 6,150 / 7,700 | 4,500 v 3,525 | 7,950 / 1,975 | 8,175 v 1,725 |
| All | 20,375 / 21,375 = 0.95 | | 24,300 / 11,425 = **2.13** | |

In home fights out of ladder games it hardly matters, because there we were mostly stronger and the judge said yes anyway: of 9 played on for a minute the army had walked back in 3, and the trade was
about the same (4.23 killed per lost against 4.11).

## Everybody stays until they are upon us

The practice Terran pushes at 8:20 to 9:00 on the seven maps where our friend will play were held 7 of 7 times, but most trades were about even: 6,000 killed for 9,050 lost on Disco Bloodbath, with
more army than he had. Two reasons, both seen second by second in the replays:

- **The push stops 12 to 20 cells in front of us**, just outside the 20 cells around our buildings where an enemy counts as an attacker. Our army had the order to stay, but each unit still went for
  whoever came within 12 of it. Thirteen Zealots left one after the other and were dead after 8 seconds, 14 cells in front of the Colossi and Immortals, which had nobody near and stayed at home. In these
  8 seconds 55% of their shooters could shoot, and 4 to 7% of ours.
- **The judge counted only those it saw.** The first few stand in the light in front of our base, the others come behind them in the dark. We knew a third to a half of their army when it said "go".

Now, after 6:30 and against every race:

- When it is not worth walking out, the army waits **where it stood**, in its rows, also while they are still outside (`BULWARK_WAIT_LATE`; before 6:30 it already did, against Protoss and Terran).
- While only the first few are near, the rows **stand still and shoot** (`BULWARK_BRACE`). When 40% of the army they may have here is within 9 of one of ours, everybody fights as usual for 3 seconds. If
  they step back, so do we. Nobody stands there for more than 8 seconds while they are near, or while something hits us from where we can't answer.
- "They are upon us" asks for the same 40% (`BULWARK_UPON_US_MASS`), no longer for the first two of them.
- Before we walk out, or go in at home, the judge adds the part of their army we don't see: our guess of all of it, times 0.9, without those we just saw too far away
  (`BULWARK_JUDGE_WHOLE_ARMY`). Our guess was 1.24 times the real army from 5:00 to 6:30, 1.12 until 8:00 and 1.07 until 10:00 (practice Terrans). Not from 180 supply on.
- Nobody waits for what reaches further than we do: siege tanks, Cyclones, Liberators, Lurkers, Brood Lords, Tempests, Disruptors.

Staged fights, 26 seconds each, our real army step against a push that walks in with a quarter of it in front, uses Stimpack and steps back between shots. Both armies are those of the two worst practice
games. Net is killed minus lost.

| Our army | | Fights | Killed | Lost | Net |
| --- | --- | ---: | ---: | ---: | ---: |
| 19 Stalkers, 5 Zealots, 3 Colossi, 3 Immortals | before | 16 | 4,253 | 4,578 | -325 |
| | rows that wait, not standing still | 16 | 4,500 | 3,253 | **+1,247** |
| 14 Stalkers, 13 Zealots, 3 Colossi, 2 Immortals | before | 16 | 3,589 | 5,222 | -1,633 |
| | rows that wait, not standing still | 16 | 3,719 | 4,795 | -1,077 |
| | standing still first (now) | 24 | 4,052 | 4,130 | **-78** |

The error of each net is 85 to 240. Five more fights of the first army with standing still came out at +1,935. The second army against others, 12 fights each: a Protoss army +2,740 now and +1,600 before,
Roaches and Hydralisks +1,723 and +1,454, Zerglings and Hydralisks +1,579 and +1,492.

The two full games played again, one each: Disco Bloodbath 4,100 killed for 6,075 lost (before 6,000 for 9,050), Thunderbird 3,150 for 2,925 (before 4,575 for 5,125). Both pushes went home without a
base or more than one probe. So it is a smaller loss, not a crushing win: thirteen Zealots at 8:40 are the wrong half of an army against Marauders, however they stand.

Tried in the same way and worse: standing still to the end (-3,566), until 55% are near (-1,534), until 25% are near (-606), everybody running at them once 40% are
near (-479), Zealots that only go for enemies within 4.5 of two shooters (-721), a plain attack order when they come within 10 to 13 (-2,900 and worse).

**Nobody is sent at the first few of an army** (`BULWARK_ANSWER_FRONTS`). A small group near our bases gets a squad, and the others stay in position. But the first few of an army look like a raid. In 180
practice games 143 of 558 squads after 6:30 went for a few that had an army behind them within 10 seconds, worth at least 2.5 times as much: nine units for three Marines on Disco Bloodbath, with 56 more
a second behind; 12, 17 and 23 units one after the other on Thunderbird, where five Zealots died out there alone. The older rule, which counts whoever we saw near a group in the last 20 seconds, doesn't
help when we saw nobody. Now such a group gets no squad while it is within 28 cells of the place where our army waits, not yet within 12 of a nexus or 8 of another building of ours, and as much as half of
our army's worth of theirs may be behind it. The same holds for the last few of a push that we already face: as 60 of them arrived, 11 of our 26 left for two groups that walked 28 cells behind, and met the
60 on their way.

**One place** (`BULWARK_ONE_PLACE`). Two practice games on Thunderbird were lost that way: a push with 6,150 against our 7,650 at 9:00 cost us 12,225 for 5,475, and a Terran who camps in front of our
third base 5,925 for 3,175. The version that played was made to watch its own replays, and printed where it wanted the army: four places in the 10 seconds before the push arrived. `Posts` had chosen the
point between our two outermost bases, but an older rule, from the time before that, sent everybody to whichever base the first few enemies seemed to walk to. Worth 10% of our army was enough, and the few
changed their direction every other second. So the fight began with our army on the road, 8 to 14 of 35 units in range. Now the older rule only counts while we have fewer than three bases. `Posts` itself
stays where it is when another place would win less than 2 seconds, and when they could be there in less than 6 seconds.

In three ladder games watched the same way the place jumped 36 times in 21 minutes at home, with the older rule 89 times. Six times an army came at a base that was not one of the two: five times that was
a nexus still being built, once our natural, 19 cells from the place. Nobody goes to a nexus being built any more to wait for them. Once they are 20 cells from it, the usual rules of a home fight decide.

The two games played again, and two more pushes, one each:

| Practice Terran on Thunderbird | Army when they met, ours / theirs | Killed / lost, first attack |
| --- | ---: | ---: |
| Push at 8:20 | 6,825 / 6,150 | 4,525 / 5,725 (before 5,475 / 12,225) |
| Camps outside from 7:30 on | 5,575 / 4,550 | 3,850 / 3,775 (before 3,175 / 5,925) |
| Push at 7:20 | 6,050 / 5,075 | 2,900 / 4,125 |
| Push at 8:20, last few left alone as well | 7,100 / 6,300 | 5,825 / 7,525 |

No base fell, and 5 probes at most. It is the disaster that is gone, not the uneven trade: these armies lose about even fights against Marauders at equal cost (research/against-terran.md).

**Everyone takes part** (`BULWARK_TO_THE_FIGHT`). In that same game against the camping Terran our attack met his army on its way: 31 units worth 7,890 against 6,500. It lost 6,675 and
killed 2,700. A drawing of where everybody stood shows why: six Colossi walked past the fight, 15 to 25 cells beside it, while the Immortals stood alone in front. Whoever had no enemy
within 12 kept its order to go to the base. Only when we went in (`Way.CLOSE_IN`) did everybody get a target. In 11 fights away from home of five ladder games a third of our army had nobody
within 12 at any moment, and Colossi nearly half of the time. Now, once we have decided to stay in a fight, everyone within 30 cells of it goes to its closest enemy, and nobody stands still
to wait for the rest. The same attack staged on the spot (59 Terran units that fight like a person's, all upgrades, five times each, all of them died every time):

| Our attack | Lost with the rule | Lost without |
| --- | ---: | ---: |
| The 31 units that went, 7,950 | 3,735 | 4,250 |
| 40 units, 9,450 (three times each) | 2,775 | 2,950 |

An eighth less, in every one of the eight pairs.

## On the ladder, the first night

Fourteen games from 03:41 to 15:00 UTC on 2026-12-24, against the 59 before. This counts everything that changed in that night, not only the fight choices. Units lost and
killed from 6:30 on, in resources:

| | Games | Won | Killed per lost | 80% range | Middle game |
| --- | ---: | ---: | ---: | --- | ---: |
| Before | 59 | 38 | 1.19 | 1.07 to 1.34 | 1.50 |
| Since | 14 | 12 | 1.40 | 1.13 to 1.78 | 1.77 |

Against Terran 1.66 (before 1.15), Zerg 1.89 (1.69), Protoss 0.90 (0.88). Fights away from home 1.44 (1.19), at home 1.24 (1.13).

## Leaving fights we were winning

In the win against Voltron (5231268, 11:12 to 12:39) the bot broke off several fights that went well. Two reasons:

1. **Every group was judged alone.** A strike and the main army stood in the same fight, 5,025 and 3,700 of ours against 5,700. Each of them was too weak alone, so both left. In 32 test
   games 26 of 90 calls to leave came with another group of ours right there (within 20 cells and 15 seconds). Now everybody who fights there counts, for the forecast and for the losses
   that call a fight off.
2. **It ignored how the fight had gone so far.** In 375 moments of 77 ladder games, all away from home, we compared the next 25 seconds with the forecast and with the last 12 seconds. When the
   forecast is close (-1.5 to 1.5), a point of the last 12 seconds, less what the forecast had promised for them, says three times as much about what comes as a point of the forecast (0.36 against 0.12).

What the second rule changes is small on purpose: of 472 such moments it keeps us in 8 that we left before, and these went on at 1.44 killed per lost.

| 472 moments away from home | Moments | Killed per lost in the next 25 s |
| --- | ---: | ---: |
| The bot stays | 391 | 1.38 |
| The bot leaves | 81 | 0.59 |
| Of these, now it stays | 8 | 1.44 |

The other direction, leaving a fight that goes a little worse than forecast, is left out. It would have been 12 moments at 0.62, and leaving costs about a quarter of the army by itself. Fights that go much
worse were called off before, too.
