# Mid-game strikes

Why: enemies took the whole map with a small army while ours stood at home (Noah, 2026-12-22). `bot/strike.py` attacks
their most exposed base from 10:00 (8:30 if they are greedy) and keeps going. This is the evidence so far.

All games: built-in AI CheatInsane (it cheats on income), stopped at 20:00. "Macro" is its greedy build, "Timing"
attacks at a set time. Ratio = resources killed / lost over all games in the row.

| Test | Strikes | Games | Won | Lost | Undecided | Ratio |
| --- | --- | --- | --- | --- | --- | --- |
| Macro, Acropolis + Thunderbird, bot before the other army changes | off | 12 | 1 | 1 | 10 | 1.19 |
| | on | 12 | 4 | 0 | 8 | 1.64 |
| Macro, Ley Lines + Pylon, with army protection and the new base layout | off | 6 | 0 | 1 | 5 | 0.96 |
| | on | 6 | 1 | 2 | 3 | 1.51 |
| Macro on Thunderbird, Timing on Pylon, also with Blink stalkers first | off | 6 | 4 | 1 | 1 | 2.67 |
| | on | 6 | 3 | 1 | 2 | 1.60 |

These 48 games ran with the army protection of `research/army-losses.md` switched on. It ships switched off, so the
next test ran without it: the same 9 matchups (Macro on Ley Lines and Acropolis, Timing on Pylon).

| Version | Won | Lost | Undecided | Killed / lost |
| --- | --- | --- | --- | --- |
| No strikes | 3 | 2 | 4 | 1.49 |
| Strikes, plus the old whole-army attack when maxed | 3 | 2 | 4 | 1.83 |
| **Strikes, no whole-army attack into a bigger army** | **4** | **2** | **3** | **2.53** |

Wins are too few to tell the versions apart. The trades point the same way in most tests, so that is the better evidence.
All three versions lost the same two matchups: Terran on Ley Lines, and a Zerg timing attack that wins before 10:00.
Neither loss of the last version had a strike in it: strikes don't fix those, and don't cause them.

- The whole-army attack: in one Protoss game it lost 11,000 and killed 6,000 in a single trip at 17:11, after strikes had
  traded about even or better for seven minutes. `BULWARK_STRIKE_HOLD=0` brings it back for comparing.
- Only the full version (`BULWARK_STRIKE=2`) was measured. One base per trip (`1`) was not tested on its own.
- Built-in AI only. The ladder is the real test.

### Same random seeds (the fairest test)

The built-in AI decides at random whether it attacks early, which can hide or fake a difference. So the last test played each
matchup twice on the same seed, with and without strikes. Seeds 600 to 605 ran before the army split (PR 29) was merged in,
700 to 702 on the final version, where both halves gather before a strike leaves.

| Seed | Opponent, map | Without | With strikes |
| --- | --- | --- | --- |
| 600 | Macro Terran, Acropolis | won 12:19 | won 11:50 |
| 601 | Macro Protoss, Pylon | lost 17:28 | undecided |
| 602 | Macro Zerg, Acropolis | won 17:14 | won 18:17 |
| 603 | Timing Terran, Pylon | won 18:20 | won 17:44 |
| 604 | Timing Protoss, Acropolis | won 15:41 | won 13:59 |
| 605 | Macro Zerg, Pylon | undecided | won 15:09 |
| 700 | Macro Terran, Ley Lines | won 18:02 | won 17:05 |
| 701 | Timing Zerg, Pylon | undecided | undecided |
| 702 | Macro Protoss, Acropolis | won 19:50 | won 18:47 |

**With strikes 7 won, 0 lost, 2 undecided, 2.95 killed per 1 lost. Without: 6 won, 1 lost, 2 undecided, 2.34.** Strikes did better
or won sooner in 7 of 9 pairs and worse in 1. That is a consistent but modest gain, and 9 pairs are still few. The same seed
does not make the games identical: they drift apart once the bot acts differently.

What went wrong on the way, so nobody tries it again:

- Regrouping by walking to the middle of the group: two halves chased each other for a minute. Now the leaders wait.
- Waiting without a limit: 22 of 39 units stood still for 75 s because the others were stuck. Now at most 8 s.
- Coming home only once our buildings were hit: their army arrived long before the strike did. Now a big army on its way
  to us is enough.

Open: the Terran loss on Ley Lines, where the enemy attacks our bases from about 9:10 and most of our
army is dead by 10:00, before the first strike can leave.

## Everyone or nobody (2026-12-24)

Until now an attack below full supply left with three quarters of the army at most, whatever the odds, and with less in practice: hurt units, lookouts and squads stay home too.
All 88 attacks of ours that left between 7:00 and 16:00 in 63 ladder games, by the size of our whole army against their real one (cost, read from the replays).
"Nearly everyone" = at least 80% of our army was in it. Losses at home during the attack count as well:

| Our army when it left | Who went | Attacks | Army killed / lost | Bases destroyed | Workers killed |
| --- | --- | ---: | --- | ---: | ---: |
| under 1.35 times theirs, below full supply | a part | 8 | 16,800 / 31,500 = 0.53 | 0 | 0 |
| under 1.35 times, full | a part | 4 | 14,500 / 11,175 = 1.30 | 0 | 0 |
| | nearly everyone | 2 | 12,975 / 8,675 = 1.50 | 5 | 51 |
| 1.35 to 3 times | a part | 27 | 86,050 / 65,400 = 1.32 | 18 | 290 |
| | **nearly everyone** | 24 | 182,100 / 104,100 = **1.75** | **68** | 949 |
| more than 3 times | a part | 4 | 6,650 / 1,675 = 3.97 | 5 | 94 |
| | nearly everyone | 19 | 49,250 / 41,300 = 1.19 | 33 | 460 |

**With the same lead, everyone destroys four times as many bases per attack as a part does.** And a part that leaves without a lead only loses units. The version of tonight still did both: against TYPHON
(Zerg, 5229771) seven attacks with 1,950 to 4,200 of about 7,000 left from 9:04 to 12:34, five of them lost at least as much as they killed. At 12:45 nearly everyone went, killed 10,150 for 4,150 and won.

Now (`BULWARK_ALL_OR_NOBODY`):

- **The rule of the early attacks goes on after 10:00, at any supply:** nearly everyone goes when that group is worth 1.35 times their whole army as it will be 45 seconds later, and we have just seen it.
- **Below full supply nobody goes** while our guess of their army says that everyone would be too few. If everyone should be enough but we have lost sight of their army, a part still leaves and looks.
- At full supply nothing changes: everyone from 1.4 times their army on (less with a full bank), else a part, because we can't grow any more. (Not against Protoss any more, see the end.)

How well the bot knows their army when it decides was checked by running its rule over 67 ladder games: from 8:00 to 15:00 its guess is 3% to 5% too high in the middle, between 0.8 and 1.4 times the truth in
eight of ten cases. From 10:00 to 16:00 the new rule would have sent everyone 29 times below full supply. 35 seconds later the group was worth 1.5 times their real army in the middle, and less than
1.1 times in 4 of 25 cases.

What the rule would have said to the 17 attacks of ours in which a part left below full supply (8:30 to 16:00):

| The guess says | Attacks | Army killed / lost | Bases destroyed | Workers killed |
| --- | ---: | --- | ---: | ---: |
| not enough: nobody goes | 11 | 23,950 / 37,100 = 0.65 | 3 | 34 |
| enough: everyone goes, or a part if we lost sight of them | 6 | 19,325 / 13,000 = 1.49 | 8 | 128 |

The first version held them back only while the last look at their army was fresh. In a test game against a Protoss with double income it said "not enough" at 11:19, the look got too old one second later,
and 19 units left all the same. Now the guess alone decides.

What this can't show: nearly all attacks with everyone left at full supply, because the old rule asked for that, and the opponents were not the same. Six more attacks of that size are not worth waiting for,
so the ladder decides.


## New units arrive at the front (2026-12-24)

Our big attacks fight about 64 cells from home. In 27 of them on the ladder 10 to 12 gateways stood ready while units died at the front, and up to 57 new units were warped in at
home meanwhile. Each of them walked 20 seconds or more, after waiting for seven others. Now a warp prism flies with the attack (`bot/front_prism.py`, `BULWARK_FRONT_PRISM`).

Measured in the 4.10 client:

- The power field has a radius of 3.75. A unit is ready 3.6 seconds after the order, as fast as beside a nexus.
- The prism opens and folds in 1.1 seconds. A move order in between stops it.
- Folding while units are still being warped in costs nothing: they vanish, their price comes back, and the gateways are ready again.

The first version hardly did anything. In three practice games of 15 minutes 7 of 193 gateway units arrived at the front, and only two of the three games had a prism before 13:52:

| What went wrong | What we do now |
| --- | --- |
| We attack with full supply, so a new unit needs one that died. The gateways used that room at home within a second, long before the prism was open. | They wait for the prism, 5 seconds at most. |
| The next move order stopped the opening, 25 times in a game. | No order for 1.4 seconds after opening or folding. |
| It flew over a missile turret and died two and a half minutes after it was built. | It keeps 2 cells outside the reach of everything that shoots up, turrets, spores and cannons included, and goes home while its shield is low. |
| It waited for eight Colossi and Immortals, and came after the attack. | From 8:15 with 150 supply it comes after three (seven with the Disruptors against Protoss, where those decide the first fights), or, except against Protoss, when no bigger robot fits below 200 supply. |

One game each with the rules on the right, to 14:00, against the strongest computer:

| Game | Units from gateways after 9:00 that arrived at the front, first version (to 15:00) | Now | Killed / lost, first version | Now |
| --- | ---: | ---: | --- | --- |
| Ley Lines, Protoss, 14:00 | 5 of 69 | 20 of 77 | 35,950 / 10,925 | 35,550 / 10,150 |
| Pylon, Terran, 14:00 | 2 of 59 | 6 of 41 | 35,125 / 14,650 | 35,225 / 10,025 |
| Persephone, Zerg, 13:00 | 0 of 65 | 0 of 21 | 12,050 / 7,950 | 13,150 / 5,775 |

So it does its job in a long attack in which units die, as against the Protoss: from 10:20 on 20 units arrived at the front and 38 at home, 8 of those Templar for Archons. Against the Terran
hardly anything died, and against the Zerg the attacks turned round before new units were needed. Nothing got worse, and one game each doesn't show that it wins more. The ladder decides.

It opens only with ground around it from which units reach the fight, so it never drops them below a cliff. It doesn't open while a raid is at our bases, or while fewer units
are at home than an attack leaves there. What arrives belongs to the attack at once.

## An attack arrives together (2026-12-24)

Stalkers walk 4.1 cells a second, Colossi, Immortals, Sentries and Zealots without Charge 3.15. Over 60 cells that is a gap of 14, and
nobody stands in it when the first Stalkers meet the enemy. Counted in our 12 won ladder games of the 24th, every fight that began
further than 25 cells from our bases, 30 in all:

| Share of the attack's worth that was there at first contact | Fights | Lost in the next 15 seconds |
| --- | ---: | ---: |
| 75% or less | 12 | 990 on average |
| more | 18 | 490 on average |

The clearest one: against Voltron at 7:44 thirteen Stalkers fought two dug-in tanks alone, and three Colossi, a third of the attack's
worth, came 8 seconds later. Other causes play a part in these numbers too, for example a bigger army that meets us halfway.

There was a rule for this, but it counted heads and ignored the last quarter of the units: three Colossi out of 24 units didn't count.
And it was only for strikes, not for attacks of the whole army.

Now (`bot/march.py`, `BULWARK_MARCH_TOGETHER=0` brings the old rule back) every attack is measured by worth and by walking distance to the target.
Whoever is further in front of the last tenth of the attack than 9 cells (12 units) to 13 cells (40 units) stands still until the others are closer. Nobody
waits:

- in a fight: enemies within 14 cells worth a tenth of ours, or something armed that was built there
- for 6 seconds after a waiting unit was hit, for example by a tank we don't see
- after 10 seconds of standing, for the next 20
- on a ramp, or within 15 cells of the target
- for units more than 30 cells behind the middle: those are the next group

Ladder moments played on with today's bot, once each (`tools/restage.py`), so the killed and lost columns are only a hint:

| Moment | Worth of the attack within 10 cells of one unit on the way, old rule | New rule | Killed / lost, old rule | New rule |
| --- | ---: | ---: | --- | --- |
| BigCheese (Terran), 6:56 | 90% | 90% | 4,325 / 350 | 4,325 / 0 |
| Voltron (Terran), 13:58, whole army | 80% | 84% | 9,775 / 2,000 | 10,275 / 950 |
| LFUX (Terran), 12:32, whole army | 77%, called off on the way | 92% | 375 / 1,450 | 7,350 / 1,400 |

Against BigCheese the difference is the first contact: four lookouts met the enemy with 16% of the attack there, now 97% was. The attack
arrived at the same time as before: the lookouts stood still for a few seconds while the others walked on.

What the ladder says, in the 21 games after the change (19 of them test matches against the strongest bots) and 12 games before it:

| | Before | Since |
| --- | ---: | ---: |
| Length of the attack on its way, without its first and last tenth | 16.5 cells | 12.2 cells |
| Share of the time on its way in which it was strung out (less than 60% of its worth within 10 cells of one unit) | 10% | 2% |
| Fights with 75% or less of the worth there at first contact | 12 of 30 | 11 of 39 |
| Length and width of the group at first contact, more than 40 cells from home | 15.4 x 6.2 cells | 15.3 x 6.6 cells |

So the rule does its work on the way and next to nothing for the moment that counts. It stays on, because it did no harm either: no army
stood around on the map, and no more units than before were without a target in a fight. What is missing is width. Six seconds after
contact only a quarter to a third of an attack on ground units has somebody in reach.

## What an attack threw away once it was there (2026-12-24)

Our early attacks had one and a half times their army on the spot and still traded about even. Against a practice Protoss with an army as big as that of the
strongest human players (research/human-protoss.md) we cut four of these attacks out of the games and played each on, again and again, for 60 seconds. Pictures of
who stood where showed six reasons, none of them in the forecast of the fight:

1. **Half of the attack ran after one Zealot.** It walked by 12 cells beside the column, and everybody who had nobody closer went for it: 13 of 37 units with
   four Immortals, around a rock. The first 12 met 4,300 around the next corner. Now an enemy that is nearly alone gets the two or three closest of ours
   (`BULWARK_LURES`).
2. **The Nexus was never hit.** Their army went up the ramp behind it, and 27 of ours followed, a few at a time into all of them: 1,900 lost for 500. Now nobody
   follows up or down a ramp while a town hall stands in front of us (`BULWARK_HALL_FIRST`). The Nexus fell three to six seconds after we arrived, for next to nothing.
3. **It turned round half way up the ramp**, because the forecast changed its mind there. With 1.5 to 1.7 times their army, five attacks that turned round killed 750
   and lost 1,250 each from then on, and 19 up the same ramp that went on killed 3,550 and lost 1,600. Now only real losses end it (`BULWARK_JUDGE_LEAD_IN`).
4. **It went home for what it had lost before.** Two rules counted losses that were over: "bad trade" since the attack had left home (`BULWARK_TRADE_LOOKS_AHEAD`), and what
   the head of the column had lost while it waited for the others (`BULWARK_JOINED`).
5. **It went home to meet the army it was fighting.** 37 of ours turned round twice, because the enemies in front of them "were on the way to our bases" (`Strike._meets`, part of
   `BULWARK_FOUGHT`).
6. **Immortals stood in each other's way.** They stopped at the edge of their range and shut out those behind: 4 of 10 could shoot (`BULWARK_IMMORTALS_CLOSE_IN`).

| Attack, 60 seconds played on | Ours / theirs | Killed / lost before | Now |
| --- | --- | ---: | ---: |
| Incorporeal, 6:26, second base | 4,800 / 2,700 to 3,100 | 2,517 / 1,825 (3 games) | 4,119 / 975 (4) |
| Incorporeal, 6:49, their army around a corner | 5,775 / 3,500 to 4,000 | 1,383 / 1,308 (3) | 4,225 / 1,400 (3) |
| Magannatha, 7:05, second base | 5,875 / 3,600 | 4,638 / 1,038 (2) | 6,350 / 688 (2) |
| Magannatha, 9:38, everybody | 7,250 | 6,908 / 2,067 (3) | 8,288 / 2,488 (2) |

Whole games, one each: on Persephone the attack of 6:02 won the game (their army gone at 8:20, before even at 13:00), on Pylon the one of 6:45 (over at 9:01, before
undecided at 13:00). The practice Protoss controls its units like we do, but it does not hold the top of its ramp. A person who does will make the third point more
expensive.

Not solved: at first contact 12 to 14 of 31 to 35 units can shoot, because the attack arrives as a column 20 cells long. Two thirds of theirs can.

## Against Protoss no part goes at full supply either (2026-12-24)

Of 25 attacks that left at full supply from 9:40 on in our practice games against a Protoss, 19 were weaker than the army they met: 0.61 to 0.95 times. Everyone together would have been 1.05 to 1.35 times
as strong. The bar for everyone was 1.4 times our guess of their army, and that guess is about 1.2 times the truth at that time, so it asked for 1.7 times their real army. Below that three
quarters of ours went, and "nobody" was only a choice below full supply.

Five such moments, cut out just before the attack left and played on for 110 seconds, killed minus lost:

| Moment | Everyone | A part, as before |
| --- | ---: | ---: |
| Disco Bloodbath, 9:41 | +9,775, +8,075 | +1,650, +7,800 |
| World of Sleepers, 10:00 | +3,650, +8,650 | +5,600, +1,025 |
| Torches, 10:00 | +8,775, +8,200 | +5,500, +6,600 |
| Incorporeal, 10:00 | +7,750, +2,400 | +6,025, +5,050 |
| Torches, 11:14 | +5,475 | +4,275 |
| **All nine** | **+62,750** | **+43,525** |

Now (`BULWARK_PVP_EVERYONE`, only against Protoss): at full supply everyone goes from 1.0 times our guess on (`PVP_PRESS_LEAD`), less with more than 5,300 minerals banked, and nobody goes below that.
While nobody goes and the bank is full, Zealots raid their bases as before (`bot/runby.py`).

Whole games against a practice Protoss with 30% more army than the strongest tenth of human players: won at 8:35 on World of Sleepers, 8:59 on Triton and 14:34 on Disco Bloodbath. The first two were over
before full supply, so only the third shows the new rule at work. The version before was still undecided there at 16:00, after five attacks with 26 to 30 units, each into their whole army.

Not tested: a person who sits at 200 supply behind Shield Batteries with as much army as we have. Then nobody goes until the bank is big enough.

## Against Protoss: walking into a base that is held (2026-12-24)

On World of Sleepers an attack of 36 units at 7:12 took a second base behind three Shield Batteries from a practice Protoss, but 1,150 of ours died before the first of theirs. The first 7 to 10
came through the opening of the natural 8 seconds before the others, against 18. The column had been 13 cells long until it met three Stalkers on the way. Those counted as contact with the enemy, the forecast
said "go in", and from there everybody ran the last 40 cells at his own speed: Stalkers 4.1 cells a second, Zealots without Charge and Immortals 3.15.

To test this we cut out seven attacks at 6:00 to 7:30 just before they arrive and played both sides on for 60 seconds, with our bot in both armies: one attacks, one holds its base.
A recorded army can't do that, it walks its old way whatever we do. Killed minus lost:

| Attack | Before | Now |
| --- | ---: | ---: |
| World of Sleepers, 7:12, three batteries | +2,800, +2,325 | +3,125, +2,375 |
| Triton, 6:14, three batteries | +1,450, +2,200 | +2,425, +2,200 |
| Ephemeron, 6:00 | +1,625, +1,975 | +1,600, +1,125 |
| Winter's Gate, 6:18 | +2,375, +2,550 | +2,950, +3,350 |
| Acropolis, 6:12 | +1,525, +1,125 | +1,925, +1,750 |
| Triton, 7:02, against 30% more | +1,925, +1,425 | +2,575, +2,350 |
| Disco Bloodbath, 7:29 | +2,850, +3,375 | +3,500, +3,550 |
| **All 14** | **+29,525** | **+34,800** |

(Ephemeron says the least: a mistake in the test tool let a small loss end that attack, in both versions. It cost the second run of the new one.)

What is new, only against Protoss:

- **The front row walks in front** (`BULWARK_FRONT_ROW`). Zealots, Immortals and Archons are slow and have to be close to shoot. The others stay 4 cells behind them on the whole way, and the column is
  8 cells long with 25 units instead of 11 to 12. Whoever waits only stops. On "hold position" nobody can push him aside, and the front row comes from behind.
- **Lookouts are no fight** (`BULWARK_LOOKOUTS`). Who has one in range shoots it, and the others keep walking in one piece. "Their army is near" from a third of all we know of within 14 cells
  on, or a fifth of what we bring.

Tried on the same seven attacks and dropped: stopping in front of the entrance to gather once their army is near (+18,900, on that day's version +23,650 in the same test), and everybody timing
his walk so that all arrive in the same second (the fast ones stood in the opening, in the way of the slow ones, were shot at and went home).

It is a small gain, about a sixth. The first ten seconds are still an even trade: 11 to 17 of 30 can shoot at first, because the attack is deeper than it is wide.
