# Which army against Protoss

`bot/pvp.py`, numbers in the `PVP_` block of `bot/config.py`, switch `BULWARK_PVP_ARMY` (`0` brings the old army back).
Only against Protoss; nothing changes against Terran and Zerg.

## Why

We lost 7 of 17 ladder games against Protoss (up to 2026-12-24). In those seven, enemy immortals did half of all the
killing: 113,000 of 225,000 resources. We had 40 to 46 stalkers, no archon and at most one or two immortals, although we
were ahead in probes and army value most of the time. Stalkers are armored, and an immortal does 50 instead of 20 damage
to armored units.

## What the bot builds now

| Time | Before | Now |
| --- | --- | --- |
| 3:20 | robotics facility at 5:30 | robotics facility, before the Twilight Council (gateways first while an early rush is expected) |
| about 4:55 | Blink from about 3:40 | the first immortal is out; the council starts with it, Blink with the second immortal |
| from 5:00 | stalkers | stalkers, and one immortal after the other with chrono boost: 3 to 4 by 7:00, about 8 by 9:00, 10 at most |
| 6:30 | charge at 9:00 | charge, done at about 8:15, before the first big fights |
| 6:30 | one robotics facility | a second one, with three bases |
| 7:00 | nothing | Robotics Bay, with three bases and two immortals; then 3 disruptors before the next immortal, the first at about 9:00 |
| from 7:20 | stalkers up to 200 supply | new units and losses: 5 stalkers, 4 zealots, 1 sentry in every 10. They stop at about 162 supply: the rest is for immortals, disruptors, archons and phoenix guards |
| from about 8:00 | nothing | Templar Archives from spare gas, then up to 6 archons (templar come in pairs and merge at once) |
| their army flies: Void Rays, Carriers, Tempests, a Mothership or a Fleet Beacon make up 35% of what we saw | the same | 80% stalkers, archons, 2 immortals |

## Real fights from the ladder, staged again

The same enemy units on the same spots as in our ranked games. Our side has the same total cost in every column, once
with the units we really had and once with the new mix, and is moved by the bot. The enemy attack-moves. All 32 fights
against Protoss in which their army was worth 40% to 160% of ours, one round each. Resources killed per 1 lost:

| Fights | Before | Immortals and stalkers | **With zealots and archons** |
| --- | --- | --- | --- |
| all 32 | 1.47 | 1.72 | **1.93** |
| 12 from the games we lost | 0.68 | 0.98 | **1.22** |
| 20 from the games we won | 3.75 | 3.34 | 3.18 |

Fight by fight the new mix was clearly better in 14 and worse in 8. A second round of the first 8 fights said the same
(1.04 before, 1.55 now). The biggest gain is against Vesper, who beat us twice with charging zealots, archons and
immortals. In the three fights against an army of Void Rays the old army was no worse.

## The same fights against an enemy that fights like we do

In the table above the enemy only attack-moves. With our own micro on their side (stepping back between shots, Blink) the
new mix is no better than the old army: 28 of those fights, one round each, killed per 1 lost 1.17 with the units we really
had, 1.13 with immortals and stalkers, 1.05 with zealots and archons. Charging zealots don't catch stalkers that step back.
Two full games against the version of the evening before said the same: both still even when they were stopped at 22:00.
So this army beats bots that walk at us, and is as good as the old one against good control.

## Disruptors

What was missing is something that good control doesn't solve as easily. `bot/nova.py` rolls the shot of a disruptor into
the thickest clump and steers it until it goes off. Measured in the 4.10 client: the ball rolls 5.95 a second for 2.1 s, so
faster than a stalker walks (4.1), goes off only when its time is over, and kills every stalker, zealot and templar whose
edge is within 1.5 of it. A shot into 12 standing stalkers killed 7. (The live game does 100 damage and 100 more against
shields instead of 145 and 55, [says Liquipedia](https://liquipedia.net/starcraft2/Disruptors), which kills the same units.)

The fights from 9:30 on again, same minerals and gas in every column. Three disruptors take the place of one immortal, an
archon and a few stalkers. Killed per 1 lost, one round each:

| Enemy | Fights | Without | **3 disruptors** | Templar with Psionic Storm instead of archons |
| --- | --- | --- | --- | --- |
| walks at us, ground army | 15 | 1.49 | **2.63** | 1.41 |
| our own micro, and steps out of shots and storms, ground army | 9 | 0.70 | **1.12** | 0.76 |
| walks at us, a third or more flies | 5 | 0.91 | 0.55 | 0.73 |

- Fight by fight, against ground armies: better in 21 of 24, worse in 3.
- Against flyers they hit nothing, so the plan has none when 35% of their army flies.
- More of them in place of immortals gained nothing: with the same number of robotics units in all, 3, 5 or 7 of them
  disruptors, 0.89, 0.96 and 0.87 killed per 1 lost (the same eleven fights each, against our own micro).
- One shot destroys 500 resources of an army that walks at us and 49 of ours (30 shots). Against an army that steps out of
  shots it is 164 and 22, and 20 of 36 destroy nothing. They probably still help there: whoever runs from the ball does not
  shoot.
- Tried and dropped: holding the ball back until 0.9 s before it goes off, so that nobody runs from it early. 9 of 10 shots
  then destroyed nothing (0.81 killed per 1 lost instead of 1.17 in the same three fights). Also dropped: a clump of its own
  for every disruptor. When they all shoot at once they often take the same clump if it is walking, which looks like a
  waste, but splitting them up won nothing: 2.02 killed per 1 lost instead of 2.16 against armies that walk at us (nine
  fights), 1.13 instead of 1.17 against our own micro (13 fights).
- Two quick full games with it, one each: the copy of Blinkstep lost at 10:54 instead of 14:13, the copy of NexusPrime at
  13:31 instead of 13:36. First disruptor at 9:00, shots worth 375 to 1,492 resources each.
- Two full games against the bot without them, both sides with our own control, once from each corner: won at 13:49 (26,900
  killed for 14,175 lost) and at 16:00 (29,475 for 21,775). At 9:00, before the first shot, it was ahead in one and behind
  in the other. Two games are a good sign, not a proof.
- Full games also showed that a Robotics Bay always researched the longer range for colossi, 300 resources for nothing
  against Protoss. Not any more.

## Staged fights with equal supply or cost

Value left at the end, ours minus theirs, as a share of the whole army. +1.00 is a win without a loss, 0 a draw.
Both sides have Blink, charge and the first upgrades. The first two enemies are moved by our own bot, the others
attack-move. Each number is the mean of 2 to 3 rounds; a single round varies by about 0.3.

| Our army at 200 supply | 36 stalkers, 6 immortals | 43 stalkers, 5 sentries, 3 zealots | 22 zealots, 8 immortals, 5 archons, 5 stalkers | mixed with 3 colossi | 8 Void Rays, 20 stalkers, 4 templar | 5 Carriers, 6 Void Rays, 16 stalkers |
| --- | --- | --- | --- | --- | --- | --- |
| 43 stalkers, 5 sentries, 3 zealots (before) | -0.49 | 0.0 | -0.42 | -0.45 | +0.08 | -0.82 |
| 10 immortals, 24 stalkers, 6 zealots, 3 sentries | +0.21 | +0.56 | -0.42 | -0.35 | +0.49 | -0.47 |
| **10 immortals, 5 archons, 14 stalkers, 10 zealots** | **+0.39** | **+0.47** | **-0.26** | **+0.07** | **+0.53** | **-0.39** |
| 8 immortals, 22 zealots, 5 archons, 5 stalkers | +0.38 | +0.45 | -0.25 | -0.16 | -0.45 | -0.60 |

At 9:00, about 8,600 resources on both sides:

| Our army | 34 stalkers, 6 immortals, 4 zealots | 20 zealots, 7 immortals, 6 archons, 9 stalkers | 22 stalkers, 14 zealots, 6 immortals, 5 sentries |
| --- | --- | --- | --- |
| 8 immortals, 28 stalkers, 3 zealots, 3 sentries | -0.06 | -0.50 | -0.28 |
| **8 immortals, 21 stalkers, 15 zealots, 3 sentries** | **+0.12** | **-0.37** | **+0.22** |
| 8 immortals, 2 archons, 21 stalkers, 7 zealots, 3 sentries | +0.03 | -0.38 | +0.03 |

## When the robotics facility goes up

Army value in games against the built-in AI (Macro build, same seeds, nobody attacks before 7:00), Persephone / Ultralove:

| Robotics | 5:00 | 5:30 | 6:00 | 6:30 | 7:00 |
| --- | --- | --- | --- | --- | --- |
| before (5:30, first immortals after 9:00) | 2,150 / 1,975 | 2,500 / 2,425 | 3,275 / 2,925 | 3,900 / 3,625 | 4,600 / 4,600 |
| 3:20 | 1,625 / 1,450 | 2,525 / 2,525 | 3,400 / 2,850 | 4,300 / 3,925 | 5,200 / 5,175 |
| **3:50** | **2,150 / 1,800** | **2,150 / 2,250** | **3,025 / 2,750** | **3,925 / 3,825** | **5,000 / 5,075** |

Whenever it comes, about 600 resources are missing for a minute. At 3:20 that hits the smallest army. Against a copy of
Seraph's attack at 4:35 we stood there with 925 instead of 1,625 at 5:00 and were nearly dead at 7:20. That is one game
for each version, and they started in different corners, so it is a hint and no proof. 3:50 keeps the army of 5:00 nearly
as it was.

**Later the same day it went back to 3:20**, but in place of the council and Blink, which used to be paid for at the same time. That keeps the army of 5:00 as big as with 3:50: [An attack from two bases](#an-attack-from-two-bases-by-somebody-who-fights-like-a-person).

- In games between two of our versions it came at 5:13 to 6:00 all the same, until hallucinated phoenixes stopped counting
  as an attack ([early-scouting.md](early-scouting.md#fake-phoenixes)). Now it is 4:08 and 4:26.
- Two robotics facilities before 6:00 left us 5 to 6 stalkers short at 6:00. One with chrono boost makes an immortal
  every 28 seconds, which is enough until 6:30.
- A later third nexus gained nothing: at 4:45 gas is what runs out, not minerals.
- In small fights (5:00, about 1,800 resources) an immortal is worth no more than the stalkers it replaces. It starts to
  pay from about 7:00.

## The first immortal, and fights before 6:30

The second ladder game with this army was lost (24 December, Minomega, 10:15). Two bases, at 5:33 seven stalkers, an immortal
and three zealots. We had as much army, but four of our fourteen units stood elsewhere, and three things went wrong:

- **Our first immortal came at 6:08**, 72 seconds after the robotics facility stood: it built an observer first, then waited 15
  seconds for gas that went into the first weapon upgrade. Now the immortal's money is kept from 12 seconds before the facility
  is finished, and the observer and the upgrade come after it. The observer still comes first when something cloaked is expected,
  or when there is no gas. A copy of that attack in a full game: the immortal starts at 5:05 instead of 6:05. A Dark Templar
  opening was held with one probe lost. `BULWARK_PVP_IMMORTAL_FIRST=0` turns it off.
- **Part of the army was sent to its meeting point in the middle of the fight**, past the enemy. "Once they are upon us,
  everybody fights" ([fight-choices.md](fight-choices.md)) now holds before 6:30 too (all races, `BULWARK_UPON_US_EARLY`). The lost
  position itself played on four times went no better with it: 5,238 lost and 3,619 killed, before 5,275 and 3,425.
- **Our stalkers stepped back from three zealots**, each in its own direction, while seven stalkers and an immortal shot at them.

**Stand or step back.** Fights of 2,000 to 2,800 resources a side without upgrades on Magannatha and Pylon. Army left over at the
end (share of its cost, ours minus theirs), six fights for each number (three in the last three rows), against an enemy that walks
at us / one with our own control:

| Ours | Theirs | Step back | Stand and shoot |
| --- | --- | --- | --- |
| 12 stalkers, 2 sentries | 10 stalkers, immortal | -0.14 / -0.24 | **+0.28 / +0.07** |
| 9 stalkers, 2 sentries, 2 zealots | 9 stalkers, sentry, 2 zealots | +0.16 / -0.08 | **+0.39 / +0.23** |
| 10 stalkers, 2 sentries, immortal, zealot | 8 stalkers, immortal, 4 zealots | +0.01 / +0.04 | **+0.29 / +0.02** |
| 10 stalkers, 2 sentries, immortal | 8 stalkers, sentry, immortal, 3 zealots | **-0.05 / -0.16** | -0.26 / -0.18 |
| 12 stalkers, 2 sentries, immortal | 10 stalkers, 4 adepts, immortal, 2 zealots | **-0.22 / -0.19** | -0.30 / -0.45 |
| 10 stalkers, 2 sentries, immortal, 2 zealots | 9 stalkers, sentry, immortal, 5 zealots | -0.17 / -0.15 | -0.31 / **+0.06** |
| 8 stalkers, 2 sentries, 2 immortals | 8 stalkers, immortal, 4 zealots | -0.17 / -0.20 | -0.31 / -0.19 |
| 14 stalkers, 2 sentries | 10 stalkers, 2 immortals | -0.35 / -0.41 | **-0.25 / -0.36** |

With nobody in front, or against five zealots and more, stepping back was better by 0.3 to 0.7 (on an open field). So before
6:30 stalkers now stand and shoot when the enemy has no zealots, or when two or more of our zealots and immortals, and half as
many as they have zealots, stand in front of them and zealots are at most a quarter of their army (`pvp.stand`,
`BULWARK_PVP_STAND=0`). The gain is clear without zealots and with one of ours for each of theirs, and small in between.

**Not after 6:30.** The same rule looked just as good in staged fights with the armies of 8:00 (+0.24 of the army). But in the
ten closest ladder fights after 7:00, set up again with both armies where they were, it was worse against an enemy with our own
control (0.81 killed per lost instead of 0.94, 1 to 3 rounds each) and no better against one that walks at us (32 fights, 1.92 and 1.93).

`tools/ladder_attacks.json` has five more early Protoss attacks from the ladder: Minomega, NexusPrime, LiquidP-2, ProbePils and
Seraph-2. The version before this change held all of them in full games, so it copes when it sees them coming.

## An attack from two bases by somebody who fights like a person

Copies of ladder attacks only attack-move, and the bot beat all of them. So our own bot became the attacker: 34 to 38 probes, two
bases, a pylon in front of our second base, everything it has goes, and it fights with our own unit control. Three kinds: six gateways
leaving at 4:35, four gateways and a robotics facility leaving at 5:15, six gateways and Blink leaving at 5:30. The version before this
change (PR 131) lost two of four such games. It had read the attack at about 4:05 every time and went on as planned: between 3:40 and
6:10 it spent 3,475 of 6,500 on its army, the attacker 4,800 of 6,075.

What helped, one after the other:

1. **All money into units is not enough.** No third nexus, no Blink, no upgrades and no probes past 42 while the attack is on its way:
   650 more army at 6:00, one lost game held, but one that was held lost.
2. **Immortals decide it.** Fights at equal cost (4,250) without upgrades, both sides with our control, share of the army left at the
   end, ours minus theirs, five fights each against 18 stalkers, 8 zealots, 2 sentries:

   | Ours | Left |
   | --- | --- |
   | the same army | -0.01 |
   | the same army, our sentries without energy for Guardian Shield | -0.07 |
   | one immortal in place of stalkers and zealots of the same price | +0.11 (four of five won) |
   | two immortals (14 stalkers, 6 zealots, 2 sentries beside them) | **+0.31** (five of five won) |
   | three immortals | **+0.36** (five of five won) |
   | four immortals | **+0.41** (five of five won) |

   So the robotics facility now comes before the Twilight Council (3:20 instead of 3:50), the council after the first immortal has been
   begun and Blink after the second. The first immortal is out at about 4:50 instead of 5:40, the second at 5:20, the third at 6:00, and
   Blink a minute later than before. It costs nothing at 5:00: the money is the same (`BULWARK_PVP_ROBO_FIRST=0`). While such an attack
   is on its way the observer waits for the third immortal: in one lost game it was built 15 seconds after the first one, and the second
   immortal came out in the middle of the fight.
3. **The size of their army says more than their gateways.** In one game we never saw the fourth gateway, and nothing happened. In our 22
   ladder games against Protoss their army came close to ours (within a tenth) between 4:15 and 6:45 in 14, and 10 of those attacked before
   7:10. In the other eight only smaller armies came. So that counts as an attack too while they have two bases. The alarm ends at 6:45, with
   their third base, or when a look at their army shows that ours is worth 1.7 times as much (1.3 when only the size spoke for it).
4. **Our army left its place before every bad fight**, and arrived one unit after the other:
   - On Torches and Persephone the main lies behind a cliff that faces the enemy. The bot took the base nearest to the attackers as the
     crow flies for their goal, so all units left the opening of the second base for the main. Now it is the base they walk to first
     (all races, `BULWARK_FIRST_ON_FOOT=0`).
   - It counted only the enemies in sight, and walked out 30 cells to "beat" the first stalkers of 4,400. Now everybody seen in the last
     half minute who could be there counts (all races, before 6:30, `BULWARK_EARLY_BEHIND=0`), and their whole army during such an alarm.
   - 13 units went out for the pylon in front of our base and met all of them 10 seconds before the attack. Not during such an alarm.
   - It followed them when they stepped back, once up to 33 cells from our second base, while four new stalkers stood at home. Now nobody
     fights further than 16 cells from where the army waits (`BULWARK_PVP_TETHER=0`).
   - One Phoenix or one probe that came to look was enough to pull everybody out. That fault was live since PR 124: "stand and shoot when
     they have no zealots" also made the army walk to the closest enemy, and a lone Phoenix has no zealots with it. Now only soldiers on
     the ground count for that rule, and it follows nobody. A Phoenix that may be a hallucination starts no fight at all, and units that
     can't shoot up stay where they are when only flyers come (`BULWARK_NOT_AFTER_SCOUTS=0`, `BULWARK_NOT_AFTER_FLYERS=0`).
   - With three bases the army waits between the two outer ones. On Magannatha it stood there, level with theirs (4,975 against 4,450).
     Five seconds into the fight everybody left for the rally point, 13 cells along our front at another base, with ten Zealots behind
     them: 1,725 lost for 575. "Fall back" meant that rally point, wherever we stood, and so did "how far is it from where we wait". Now
     both mean the place where we stood when they came (`BULWARK_PVP_KEEP_PLACE=0`).
5. **No attack of our own while theirs is on its way.** In a copy of Minomega's ladder attack 20 units left for the enemy base at 5:26:
   the first five of theirs were all we had seen, so we seemed twice as strong. The rest met the attack alone, 3,375 lost for 1,400. Now
   nobody leaves during such an alarm, and a few units in front of our base no longer count as a look at their army.
6. **The price is a false alarm.** In a quiet game between two of our versions it lasted from 4:15 to 6:45: at 8:00 we had 47 probes and two
   bases against 64 and three, and the bigger army (8,200 against 7,200). At 11:00 that game was even. So the scouts now look for their
   third base first, every 40 seconds (in the next two quiet games the alarm ended after 4 and 25 seconds), and our own third nexus is only
   cancelled when we have seen the gateways for such an attack, not for the size of their army alone. In another quiet game the scout turned
   around at the first shot, 21 cells short of their third base: the alarm lasted 65 seconds, ours was begun 110 seconds after theirs, and
   at 9:00 we had 9% less army. Scouts now fly through fire to such a place (a hallucination lives 43 seconds anyway), and the first one
   looks at 4:05, just before the size of their army can start the alarm. Three quiet games with that: no alarm at all in one, 28 and 33
   seconds in the others, our third nexus 40 to 65 seconds after theirs.
7. **The weaker we were, the longer we kept the nexus.** Cancelling it was a part of the building plan for such an attack, and that plan
   stops while units come first (`Macro.units_first`, on when the army we know of is much bigger than ours). On Acropolis the third nexus
   was begun at 3:56, the alarm came at 4:08 with 825 of ours against about 2,342, and the nexus stayed. At 5:08 our army stood between
   the two bases, was cut off from the second one, and the game was lost at 7:02 (2,200 killed, 7,475 lost). Now it is cancelled either
   way. The same attack again: cancelled at 4:12, met in front of the second base, won at 7:14 (8,450 killed, 2,050 lost). One game each.

One game each, our army against theirs at 7:00, and what we had killed and lost by then:

| Attack | Map | Before (PR 131) | Now |
| --- | --- | --- | --- |
| four gateways and robotics, 5:15 | Pylon | **100 v 4,442**, 2,625 / 5,750, lost at 7:43 | 3,096 v 623, 6,375 / 3,525 |
| six gateways and Blink, 5:30 | Torches | **1,466 v 2,255**, 3,825 / 5,000, all but lost at 9:00 | 3,012 v 2,005, 4,375 / 3,225 |
| six gateways, 4:35 | Ley Lines | 2,996 v 752, 6,800 / 2,425 | 2,678 v 866, 6,575 / 4,225; 2,928 v 1,050, 6,150 / 4,300; 2,725 v 677, 6,950 / 2,925 |
| six gateways, 4:35 | Persephone | 1,824 v 2,638, 4,225 / 3,300, held | 2,832 v 2,965, 3,875 / 4,400 |
| six gateways, 4:35 | Incorporeal | not played | 2,834 v 918, 6,375 / 3,800 |
| four gateways and robotics, 5:15 | Magannatha | not played | 1,628 v 1,248, 5,575 / 4,950: the game with three bases above |

Eight more with the last rule of point 4, two on each of Incorporeal, Persephone, Magannatha and Torches: seven held, two of those attackers
had nothing left before 8:00. The attack with a robotics facility on Magannatha won one of its two: 5,325 of ours against 4,750 met it in
front of our second base, and five Zealots ran ahead of everybody else.

**The first seconds, set up again.** A whole game is one fight and a lot of luck. So 20 of these attacks (4:46 to 6:31, all three kinds, six
maps) were set up again four seconds before the armies met: the same units in the same places, both sides complete bots with their own unit
control, nobody builds anything, 45 seconds. Share of our army left minus share of theirs:

| 20 fights a round | Round 1 | Round 2 |
| --- | --- | --- |
| as it was | -0.00, 9 won | +0.02, 10 won |
| **Zealots wait for the others** | **+0.08, 13 won** | **+0.07, 13 won** |
| 16 probes help | +0.06, 12 won, 5 probes fewer at the end | |
| everybody steps up to them from 16 cells instead of 12 | +0.01, 8 of 19 won | |
| Zealots wait, and everybody steps up from 9 | +0.10, 12 of 18 won, no better than the first in the same fights | |

While our army waits for a bigger one, a Zealot used to run at everybody within 12 cells, alone. Now it goes only for those that two of our
shooters have within 7.5 cells, or that are upon it (`BULWARK_PVP_ZEALOTS_WAIT=0` is the old rule). Fight by fight that is 0.06 better with
a standard error of 0.02. Played back, the Zealots now stand in line with the stalkers when it begins. Once the fight has come to half of our
army everybody goes in as before, and after 6:30 nothing changes: there the same idea failed three times
([army-losses.md](army-losses.md)). The four fights lost in both rounds are attacks of six gateways that met 0.79 to 0.95 times
their army. In a real game new units arrive in those 45 seconds.

Six gateways alone were no problem before either. Two of our versions in between lost such a game, and that led to the last rules of
point 4. Single games differ a lot from one to the next, so this shows that the two attacks that beat us no longer do, and no more.

Two quiet games against the version before (Magannatha and Ultralove) were level in probes and army at 8:00 and at 12:00. In between this
one had up to 10% less army and its fourth base a minute later: its third nexus comes about 45 seconds later.

## Whole games against the bot without it

Six games of new against old, with the robotics facility at 3:20 and small differences in the mix: 3 won (11:29, 11:51,
12:38), 1 lost (12:30), 2 stopped undecided. Too few to say more than that nothing broke.

## A leak one full game showed

Against the built-in AI (Persephone, Macro) all 12 warpgates stood idle from 13:00 to 14:00, with 5,000 to 6,500 minerals
in the bank since 11:00. The robotics facility was waiting for 100 gas for the next immortal, and money that is held back
for something may not be spent. A zealot costs no gas, but with 80 gas in the bank and 100 held back it was refused as
well. Now held-back gas only stops what needs gas (against every race), and against Protoss the gateways switch to zealots
when more than 400 minerals are left over. The same game with the fix (one game each):

| at 14:00 | Killed | Lost | Army left |
| --- | --- | --- | --- |
| before | 22,025 | 21,350 | 2,667 |
| after | 38,350 | 14,275 | 8,393 |

## Joined with the other changes of the same night

Quick full games of the joined version against the built-in AI, one each:

- When scouting reads an early timing attack, gateways come first and the robotics facility waits. It came at 5:09
  (Persephone) and 6:22 (Ultralove) instead of 3:50. We had 0 to 2 immortals at 8:00 instead of 3 to 5, and 5 to 8 at
  10:00. The army as a whole was bigger from 5:00 to 7:00, so this stays.
- While units come first the warpgates took all the money, and the robotics facility stood idle for 38 s at 6:16. The
  next immortal now gets its money before that. It does not when no gas is coming in or the facility has no power: then
  nothing would ever have been built again.
- Against a Stargate opponent (Pylon) it switched to stalkers, archons and 2 immortals at 4:26 and won at 14:54 with 39,715
  killed for 6,800 lost.

One game each against copies of six Protoss bots that beat us on the ladder (tools/ghost.py, seed 1). A copy has their
units, buildings and timing but no micro, no spells and no upgrades, so this only says that nothing is broken:

| Copy of | Result | Killed | Lost | Immortals at 8:00 / 10:00 |
| --- | --- | --- | --- | --- |
| Seraph | won, 13:11 | 20,475 | 4,200 | 2 / 5 |
| Slenderina | won, 13:23 | 20,300 | 4,675 | 5 / 10 |
| LiquidP | ahead at 14:00 | 23,600 | 8,000 | 2 / 7 |
| Vesper | won, 11:11 | 21,250 | 3,075 | 3 / 8 |
| Blinkstep | won, 14:13 | 22,200 | 3,575 | 2 / 7 |
| NexusPrime | won, 13:36 | 26,125 | 6,100 | 3 / 6 |

NexusPrime had beaten the old army a few hours earlier (match 5228722, 23:06): 44 stalkers against 6 to 14 immortals, more
army than them until 19:00, and still 44,800 lost for 31,000 killed.

Those games also showed templar that stood around for up to two minutes before they became an archon: the army's formation
gave them a new order every second. Now nobody else commands a pair that is joining (against every race). Seconds until two
templar joined at home, one try each: 6 apart 55 before and 3 now, 20 apart 13 and 4, 45 apart 19 and 9.

The fight decisions (bot/judge.py) overrated us against immortals because they didn't know the barrier, 100 damage taken
before the shields. 32 ladder fights against Protoss staged with the old and the new army, 64 in all, everyone made to stay:
three were called "go in" and lost badly, one of them 3,300 against 5 immortals and a stalker with 3,150 lost for 925
killed. With the barrier counted none is, and the score at the start agrees a little better with the result (correlation
0.78 instead of 0.76, and 0.88 instead of 0.83 against four or more immortals).

Shield batteries at their bases are not the reason our attacks trade badly: in 97 ladder fights against Protoss from 6:00
on (old army), 13 were at one of their bases, 5 of those with a battery in reach, and these went no worse. Most was lost in
the middle of the map: 55 fights, 0.90 killed per lost although our whole army was worth 1.5 times theirs.

## The last supply is for the better units

In four games with everything of that night merged we were full at 200 supply by 9:00, with 20 to 22 zealots, 3 to 5 of
the 10 immortals, no more than 2 disruptors and no archon. Both robotics facilities then stood idle for one to two
minutes, on 2,000 to 2,700 minerals and 860 to 1,270 gas: a full army does not change until somebody fights. The gateways
left only 4 supply for each finished robotics facility, the second one stood at 8:16 when we already had 194, and archons
got their room only once the archives stood.

Now the second one comes at 6:30, and from 7:20 on the gateways leave 12 supply for each robotics facility (also one that
is being built), 8 for two archons and 2 for each missing phoenix guard. Not while we are being beaten or rebuilding, and
not when there is no gas for an immortal. `BULWARK_PVP_ROOM=0` brings the old rule back.

One game each against a copy of NexusPrime (match 5228722), who does not attack before 10:00:

| Version | Army 8:00 | 9:00 | 10:00 | At 10:00 | Gas in the bank |
| --- | --- | --- | --- | --- | --- |
| before | 7,975 | 9,075 | 9,075 | 4 immortals, 1 disruptor, 27 stalkers, 22 zealots | 872 |
| 8 supply for each robotics facility, second one still at 7:30 | 7,800 | 8,450 | 9,350 | 5 immortals, 3 disruptors, 26 stalkers, 17 zealots | 634 |
| the same, second one at 6:30, a third at 7:30 | 7,075 | 8,875 | 9,575 | 9 immortals, 25 stalkers, 16 zealots | 872 |
| the same without the third | 7,675 | 9,025 | 9,675 | 9 immortals, 1 disruptor, 25 stalkers, 14 zealots | 782 |
| and room for the archons from 7:20 on | 7,225 | 8,275 | 9,375 | 8 immortals, 1 disruptor, 1 archon, 25 stalkers, 10 zealots | 364 |
| **and 12 supply for each robotics facility** | **6,900** | **8,550** | **9,400** | **6 immortals, 3 disruptors, 2 archons, 22 stalkers, 12 zealots** | **174** |

- The price: about 1,000 less army at 8:00, because the money goes into the second robotics facility, the bay and the
  archives. If attacks at 7:30 to 8:30 start to hurt on the ladder, look here first.
- The second row played the version before it on Ley Lines from both corners, one game each, stopped at 18:00: army 7,461
  against 1,862 and 5,803 against 1,576. The dead zealots were replaced by immortals.
- The last row against the one above it on Persephone, both corners: ahead in army value at 10:00 and 11:00 in both.
- Gas is now what runs out, not supply. Minerals still pile up (2,000 at 10:00).

**In a war** (a tenth of our army died in the last 20 seconds, whoever is winning) the gateways fill every place: the same
rule kept 32 supply empty for minutes there while both armies ground each other down, on 9,000 minerals. Zealots that die
on a raid (`bot/runby.py`) don't count, they are meant to. From 10:00 on, 2,000 and 4,000 minerals in the bank buy a third
and a fourth robotics facility (`BULWARK_PVP_BANK_ROBOS=0` turns that off). Four games on Persephone against the version
before, two from each corner, stopped at 18:00, show no gain: 91,900 killed for 90,100 lost, 3,200 of army rebuilt per
minute of war against 3,150, and 30,700 of army left against 34,300 (one of our four sides never got its Templar Archives,
see below). What holds both versions back is the number of gateways: 9 to 13, on 3,000 to 9,000 minerals.

**A place in the main for every tech building.** The main has 14 to 19 places, and gateways used to take the last ones at
8:00 to 9:00. In 19 looks the Templar Archives started by 8:30 in eleven, between 8:51 and 10:40 in seven, and never in one:
that side had 5,600 gas in the bank at 18:00 and not one archon. Now a gateway or forge leaves the last places to the
robotics facilities, the bay, the archives and the stargate that are still to come. Archives at 8:24 instead of 10:04 on
Persephone and at 8:19 on Ley Lines, for one gateway less at 9:00.

**A few flyers are no air force.** Phoenixes and Oracles used to count like Void Rays, and the Stargate on top of them. In the
ladder win over LiquidP (24 December) one Oracle, three Phoenixes (two of them fake) and a Stargate next to 2,600 on the ground
were "35% flying" at 6:05. That gave us two immortals, one robotics facility, no disruptor and charge at 10:41, until the
Oracle died at 9:02. Now Phoenixes and Oracles for up to 1,000 resources count for nothing, and a Stargate only until its ships
are seen. On all 21 ladder games against Protoss, with everything they had known to us, the plan now changes for the four real
fleets only, and as early as before (DemsToss at 4:55 instead of 4:00, with the second Void Ray).

## A fleet behind cannons and shield batteries

No ladder opponent does this well, a person might: our own bot as a practice opponent that builds cannons, batteries and Carriers.
On two maps the version before (main 3ebef1b) could not beat it. It had 5 Carriers at 11:00 and 14 at 15:00, and we stood beside it
with a full army that can't shoot up (9 immortals, 4 disruptors and zealots) and 3,600 to 9,000 minerals in the bank.

**Interceptors were counted as enemies of their own.** `bot/judge.py` gives a Carrier 60 damage, so its Interceptors are in that
number. Once they were in the air, 14 Carriers became "51 of ours against 122", and the army walked home from fights it was winning.
The same 57 units (50 stalkers, 4 sentries, 3 archons) against 14 Carriers, 4 Void Rays, 9 stalkers and 3 sentries on open ground:
the version before lost all of them for a fifth of the fleet, now they kill all of it and keep a third.

**In or out, nothing in between.** Stepping back between two shots gets nobody away from Interceptors: they follow up to 14 away
from their Carrier. From 20% Carriers on we go in or leave. Leaving at first sight is cheap (1 to 3 of 30 stalkers died on the way).

**Which army.** One to three staged fights each at equal supply (119 to 124), the fleet walks at us, share of each army left:

| Ours | Ours left | Fleet left |
|---|---|---|
| 60 stalkers | 0.28 to 0.31 | 0 |
| 54 stalkers, 6 sentries | 0.31 to 0.34 | 0 |
| 48 to 50 stalkers, 4 to 6 sentries, 3 archons | 0.28 to 0.37 | 0 |
| 45 stalkers, 5 sentries, 5 archons | 0.31 | 0 |
| 40 stalkers, 10 archons | 0.06 to 0.17 | 0 |
| 34 stalkers, 5 archons, 5 immortals, 3 sentries, a zealot, a disruptor | 0 | 0.22 to 0.31 |
| 32 to 36 stalkers, 10 to 11 Tempests | 0 | 0.61 to 0.66 |
| 24 Tempests | 0 | 0.85 |
| 30 Void Rays | 0 | 0.79 to 0.84 |

So stalkers with a few archons and sentries once they fly, and no immortal, zealot or disruptor any more. Tempests lose with the
control we have for them (they come as close as for a target on the ground), which says little about Tempests in better hands.

**Guardian Shield** was never cast against Interceptors, because their range reads 2.0 and a Carrier's 0. It takes 2 off each of
their hits of 5: an archon under it lost 26% less in 11 seconds. In the staged fights it made no difference anyone could see.

**Attack when full and rich.** With 4 cannons and 4 batteries under the fleet the same armies trade about evenly (8,700 lost for
9,200 killed, and 8,400 for 7,200 with the old mix at 0.9 times their army). A Carrier takes 64 seconds and 600 resources, 13
gateways make that much every 10 seconds, so an even trade is a good one. From 1,500 minerals in the bank on we attack at 0.75
times what we think they have (our guess is 15 to 20% too high here).

Both games again with all of it, one each: 10,430 of army against 5,158 at 15:00 on Ley Lines (before: 8,525 against 9,686), and
9,462 against 6,032 with two of their bases gone on Magannatha (before: 10,632 against 12,175).

## Tempests that keep their distance

ArgoBot, test match 5231592 on Pylon, 2026-12-24. We won at 22:10, and it should have been over ten minutes earlier: from 6:40 to
12:00 six Tempests killed 12,350 of our units and lost 1,425. He had one base and 23 probes until 7:20.

**What happened.** A Tempest shoots 10 far at the ground, and his stayed 20 to 30 cells from our third base. We only counted enemies
within 20 cells of our buildings as attackers. So 15 to 20 Stalkers walked up to them, the Tempests flew off with us nearly in range, and
in that moment nobody was attacking us any more: the whole army turned round and was shot in the back. Then the same again.

**What a Stalker can do.** It walks 4.13 a second, a Tempest flies 3.15. In range it hits every 1.34 s, and a Tempest that turns round
to shoot (every 2.36 s) loses more way than the Stalker that stops for its own shot. Who has caught one keeps it. The way there costs one
or two Stalkers.

**What the bot does now** (`bot/tempests.py`, `BULWARK_TEMPEST_HUNT`):

- When Tempests come near one of our bases or units, all free Stalkers, Archons and Void Rays within 45 cells belong to the hunt, if
  together they are 1.3 times as strong as all Tempests we know of, plus the units, cannons and batteries beside them.
- They wait for each other 14 cells away, out of reach, and go in once those who are there are 1.8 times as strong (13 Stalkers for 5
  Tempests), or after 8 seconds. Going in five at a time as they came lost 4,925 and 5,900 in the moment below.
- Everybody goes for the Tempest closest to himself. When all went for the same one, the others turned round and shot: after 31 seconds
  two Tempests were dead for six Stalkers, now four for three.
- They stay on their heels wherever the Tempests fly, until those are dead, or we are weaker than 0.7 times what is there, or nobody
  has hit one for 12 seconds. Blink closes the gap, and saves who is hurt.
- Without Blink nobody goes in while a cliff is in between, that is, while the way to where a Stalker reaches them is 10 cells longer on foot
  than straight. In one of the games below twelve Stalkers had walked along such an edge and died one by one.
- Zealots, Immortals and everybody else take no notice: they can't hit a Tempest.
- With more ground army beside the Tempests than they are worth themselves, or with others attacking somewhere else, nothing changes: all of
  ours meet that army as before.

The moment at 6:32 played on for 160 to 200 seconds (`tools/restage.py --skilled`, whose Tempests now shoot and step back like his),
army value lost for army and buildings killed, one entry for each game:

| | before | the hunt, first versions | as it is now |
|---|---|---|---|
| with Blink | 4,000 for 4,350, 3,925 for 4,150 | 1,225 for 3,625, 1,050 for 4,100, 175 for 3,700 | 350 for 2,725 |
| without Blink | 6,375 for 2,225, 7,350 for 850 | 875 for 2,950, 1,250 for 4,050, 1,225 for 2,950, 1,850 for 3,925, 1,925 for 4,175, 975 for 3,275, 3,500 for 4,300 | 875 for 3,650, 1,475 for 3,575, 2,400 for 3,775 |
| without Blink, his cannons and batteries stand | 6,725 for 1,875, 4,750 for 3,250 | 2,225 for 5,125, 1,250 for 6,975, 3,775 for 3,950, 2,075 for 4,725, 2,525 for 4,725, 2,150 for 5,725 | 2,175 for 6,150, 2,675 for 4,800 |

His Tempests are 2,125 to 2,550 of what we kill, and nearly always all of them die.

The same match at 12:00, 44 Stalkers against 13 Tempests, played on for 215 seconds. In the real game we lost 12,375 there and killed 5,725.
Without the hunt it is 12,700 for 6,725, so the practice Tempests come close to the real ones. With it 5,775 and 5,075 for 7,475, everything
he had, and the game is over at 14:26 and 13:58 instead of 22:10.

A copy of ArgoBot from the start of the game (`tools/ghost.py`, its Tempests come to our bases from the third on): five games won at 8:29 to
10:24 with 1,400 to 3,550 lost. Without the hunt at 11:27 with 5,000 lost.

## Tried and dropped

- Charging zealots with immortals and hardly any stalkers from the first minutes on: lost to the built-in AI at 12:29,
  helpless against anything that flies.
- Colossi (3 or 4): no better than stalkers with immortals, and they die to the immortals and stalkers of the enemy.
- Immortals and stalkers only, no archons: much better than stalkers alone against stalkers and immortals, no better
  against zealots, archons and immortals.
- Pulling immortals and stalkers back together: no change.
- Zealots and archons that wait for the shooters before they charge: no better in six staged fights. Zealots still trade
  badly (0.37 killed per lost in full games) because they arrive first and alone.

## What top Protoss bots do

110 ladder games between the best Protoss bots: the winner's robotics facility comes at 3:14 (median), the third nexus at
6:44 (ours at 4:20), and the winner's army at 9:00 is worth 3,700. Ours is worth 8,000 or more by then, so units alone do
not decide these games: how and when we fight does.
