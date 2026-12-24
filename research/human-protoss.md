# Against strong human Protoss players

Same source and same warning as in [human-zergs.md](human-zergs.md): ladder games between people that Blizzard published for AI research, patch 3.16.1 (summer
2017), both players rated 4,700 or more. There was a mothership core and no shield battery, so the numbers are a yardstick, not a copy of 2026. We played 100
Protoss mirrors again (200 players, 98 games long enough to count) and wrote down armies, probes and buildings. The replays stay out of this repository.

## What they have

| Time | Probes, middle and top 10% | Army: middle | top quarter | top 10% | biggest |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3:30 | | 500 | 700 | 700 | 850 |
| 4:00 | 25, 29 | 700 | 875 | 1,000 | 1,400 |
| 4:30 | | 975 | 1,175 | 1,400 | 2,275 |
| 5:00 | 30, 37 | 1,125 | 1,425 | 1,775 | 2,500 |
| 6:00 | 38, 46 | 1,575 | 1,975 | 2,275 | 2,925 |
| 7:00 | 43, 53 | 2,050 | 2,450 | 2,950 | 4,100 |
| 8:00 | 47, 62 | 2,775 | 3,425 | 3,975 | 6,075 |
| 9:00 | 51, 68 | 3,475 | 4,275 | 5,175 | 6,550 |

- Second nexus in 76% of the games, half of them by 3:10. Third nexus 47% (6:20), robotics facility 65% (3:50), Twilight Council 56% (3:55), stargate 32% (2:45),
  dark shrine 14% (5:50).
- Attacks (at least a third of an army near an enemy base): 21 between 3:00 and 4:00 with 1,350 worth of units in the middle and 2,600 at most, and the attacker won
  67% of those games. 26 between 4:00 and 5:00, 29 between 5:00 and 6:00, 36 between 6:00 and 7:00.
- Units: Phoenixes in 42% of the games, Adepts 41%, a Warp Prism 31%, an Oracle 16%, Void Rays 11%, Dark Templar 9%, Carriers 1%.

So before 4:30 a good attack can be bigger than what we have, and from 6:00 on we are ahead of nearly everybody. The dangerous time is early.

## Two early gateways

Two thirds of these players start a second gateway by 1:15 (134 of 200, they won 60 of their games), and none of them had a second nexus by 1:45. By 2:30 it
was 9, by 3:30 90, half of them by 3:15. Their army at 4:00: 700 in the middle, 1,050 for the top tenth, 1,400 at most.

Two of the ladder's ten best bots play it harder. negativeZero and Deimos stay on one base with 22 to 24 probes and put everything into units: 1,800 and 1,425 at
4:00. Both beat us in test matches on 24 December, in front of our second base at 3:50 to 3:55, where we had 800 to 900. Our scout had seen the second gateway at
0:58, and we bought our nexus at 1:14 as always. The core then came at 1:45, and until 2:50 one gateway did all the work.

**It is common on the ladder too.** In 108 games of the best Protoss bots (216 players) 92 start the second gateway by 1:15. 28 of those have their second nexus by
1:45, and of the other 64 only 8 have one by 3:30. Those 64 don't all attack. Their armies: 700 in the middle and 1,300 for the top tenth at 4:00, 1,150 and 2,200 at
5:00. In our own ranked games against Protoss it was 4 of 22.

**What the bot does now** (`bot/two_gates.py`, off with `BULWARK_TWO_GATES=0`). A Protoss with a second gateway by 1:15 and no second base yet:

- Our second gateway comes at once, then gas, core, units from both without a break, and the robotics facility. 23 probes.
- Our second base comes as soon as we see theirs, else from 2:30 on once 250 minerals lie there. That was at about 2:40 in ten practice games and at 3:34 in two: one base
  brings in a little more than two gateways and a robotics facility use up. If their army shows up while it is being built, we cancel it and 300 of the 400 minerals
  come back.
- The army waits on top of our ramp, until 6:45 as long as we know of only one base of theirs. Nobody goes further than 10 cells from there unless we are 1.35 times as
  strong or only a few of them stand at our second base. That base may fall, and its probes mine in the main meanwhile.
- Up to two sentries from gas that would lie there. Their hallucinated Phoenix looks for a second base.

One practice game for each row, against our own bot playing that build (our unit control, 22 probes, about 1,500 worth of units at 4:00 and 2,800 at 5:00, so as much as
the best of those 64). "Before" is the version of PR 152:

| Opponent | Before | Now |
| --- | --- | --- |
| one base, comes at 3:55, four maps | two of four lost, with 17 and 20 probes dead | all four held, killed for lost 6,725 for 975 (won at 7:05), 4,925 for 2,275, 3,750 for 850 and 2,525 for 2,350, at most 3 probes lost |
| one base, comes at 4:45 | held | held, 5,400 for 4,275, then 40 probes against 22 |
| four gateways hidden near our base, four gateways at home (tools/rush_lab.py) | held | held, at most 1 probe lost |

**The price** in games where nobody attacks: he starts two gateways, takes his second base at about 3:45 and has 44 probes at 6:00. Our army, average of two or three
games:

| | 6:00 | 7:00 | 8:00 |
| --- | ---: | ---: | ---: |
| without the rule | 4,800 | 6,400 | 6,550 |
| with it | 3,550 | 4,750 | 6,200 |
| his (our own bot, same number of probes) | 3,450 | 5,100 | 6,650 |
| the best tenth of the human players above | 2,275 | 2,950 | 3,975 |

What went wrong on the way, so that nobody tries it again:

- Going down from the ramp too early, twice. 2,675 of ours left it for 1,800 that stood below the cliff, walked 30 cells around it in ones and twos, and lost 1,425 for
  725. In another game the rule ended at 5:30, 2,400 of ours walked into 3,200 at our second base, and 300 were left after 25 seconds.
- The second base only once our army is as big as our guess of theirs. That guess is 1.3 to 1.75 times too high this early, and the base came at 5:05 to 5:36.
- The second base after the first immortal (3:30 to 3:45). Safe too, but 350 to 480 minerals lay there from 2:50 on, and in quiet games the army at 8:00 was 500 to 900
  smaller than with the base at 2:40.
- New probes for a second base that is under attack. They were made there and sent there, and ten died one by one. No base that the army has given up for the moment gets
  probes now, in any game.
