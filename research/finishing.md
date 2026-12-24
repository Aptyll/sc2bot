# Turning a lead into a win

Question (2026-12-24): eight ladder losses went past 17:00 and one game tied at 45:00. Were we behind, or did we not finish?

**Half of the time we were clearly ahead, and it slipped away.** Compared by cost, our army was the bigger one in all eight at
some point between 9 and 13 minutes. Cost flatters Stalkers, so "strength" below also counts damage and hit points (the square
root of damage per second x hit points, ours against theirs, no upgrades or spells). By that measure four of the eight and
the tie were clear leads (1.4 or more). Each cell is our best moment from 9:00 to 13:00, read from the replays:

| Opponent, end | Cost, ours / theirs | Strength | |
| --- | --- | --- | --- |
| Vesper 18:36 | 3.10 | 2.37 | ahead |
| Voltron 35:29 | 2.09 | 1.72 | ahead |
| Blinkstep 21:10 | 1.68 | 1.63 | ahead |
| Prodoc 17:53 | 1.72 | 1.62 | ahead |
| PaperCuts 45:00 (tie) | 2.33 | 1.49 | ahead |
| LoveBuzz 25:24 | 1.87 | 1.31 | slightly ahead |
| v1 19:52 | 1.32 | 0.96 | about even at best |
| Vesper 31:42 | 1.29 | 0.93 | about even at best |
| Enyo 30:00 | 1.44 | 0.91 | behind until 13:00 |

Full supply is the best moment we get: our army can't grow any more, theirs can. Blinkstep's went from 5,800 to 11,050 while
ours stood at home with up to 10,700 in the bank. Six of the eight losses are older than the strikes of
`mid-game-strikes.md`, so part of this was already better.

## Why the lead was not used

1. **We guessed their army wrong.** The old rule took the biggest army ever seen, or a guess from the clock (9,000 from
   12:00), whichever was more. It does not go down when their army dies.
2. **Small raids called everyone home.** A quarter of our army's value near our buildings ended all six whole-army attacks
   in the Vesper and Voltron games, usually with 2 to 7 times their army on our side.
3. **Nothing finished a beaten enemy** unless the whole game's trade was 2 to 1. In the tie, 19 known buildings were never
   attacked.

## Knowing their army

New estimate: every army unit we have seen and not seen die, plus 10%, plus 500, plus growth since we last looked. Compared
with the true army in 12 ladder games, through our own fog (997 samples). 1.00 would be a perfect match:

| Game time | New: correlation with the truth | Old rule |
| --- | --- | --- |
| 7 to 9 min | 0.84 | 0.60 |
| 9 to 11 | 0.95 | 0.44 |
| 11 to 13 | 0.92 | 0.38 |
| 13 to 20 | 0.94 | 0.54 |

## How big a lead an attack needs

All 74 attacks past the middle of the map in 66 ladder games, 7:00 to 16:00, by the size of our army against their real one (cost,
everything on the map). Army units killed / lost, and killed per 1 lost:

| Our army | Against Protoss | Against Terran | Against Zerg |
| --- | --- | --- | --- |
| 1.0 to 1.5 times theirs | 9 attacks: 41,525 / 47,125, 0.88 | 3: 29,650 / 17,850, 1.66 | 7: 39,300 / 27,525, 1.43 |
| 1.5 to 2 times | 4: 13,825 / 20,000, 0.69 | 8: 47,050 / 42,125, 1.12 | 9: 70,350 / 27,600, 2.55 |
| 2 times or more | 12: 31,450 / 22,775, 1.38 | 16: 59,150 / 51,550, 1.15 | 3: 5,575 / 2,150, 2.59 |

(The other 3 were against a Random player.) Against Zerg a lead pays from 1.5 times on. Against Protoss it did not pay below 2 times:
Stalkers ran into Immortals. That army has changed since ([pvp-army.md](pvp-army.md)), so the ladder has to show what it needs now.
Against Terran the size of the lead said nothing about the trade. At home the size of the army decides much more: with the smaller
one we lost 123,150 for 60,850 killed, with the bigger one 43,100 for 58,900. So a lead is worth using while it is there. The
damage-and-hit-points measure predicts results no better than cost (0.90 against 0.88 for who wins, at 9:00), so the bot keeps
using cost here. Few attacks per cell, so take the numbers as a direction.

Correction, 2026-12-24: this table first had 33 attacks, with 1.8 killed per 1 lost from 1.5 times their army on and 0.9 below. By a
mistake in the script it had left out every Terran and every Zerg that built a Lair.

## What the bot does now (`BULWARK_LEAD=0` turns it all off)

- **Press a lead:** near full supply, 1.4 times our (careful) guess of their army, and a good part of it seen in the last 45 s:
  nearly everyone goes, all unit types. With 3,000 minerals banked 1.15 times is enough, with 10,000 (a whole new army) 0.7.
  Against Protoss 1.0 times is enough, and below that nobody goes instead of a part (`BULWARK_PVP_EVERYONE`,
  [mid-game-strikes.md](mid-game-strikes.md)).
- **No blind early strike:** before 10:00 a strike needs a recent look at an army under 90% of ours. More bases alone is not
  enough. The review of the attack code counted 13 of 20 ladder games with a strike at 8:30 on that rule.
- **A share of everything stays home** during normal strikes. It was a share of what the last pack had left, down to 4 to 6 units.
- **Home guard:** a raid during an attack gets about 1.5 times its value sent back, and the rest goes on. If that would take
  over 45% of the army, everyone goes home. They go straight home (`BULWARK_GUARD_GOES_HOME`). With an attack order from the middle
  of our attack, 12 units joined the fights around them for 75 seconds while 40 staged zerglings killed 32 probes. Now the same
  raid cost 15 (one game each).
- **Flyers over our probes** (`bot/flak.py`, `BULWARK_FLAK`): in a ladder win (Reynard, 2026-12-24) two Banshees, not cloaked, killed
  67 probes from 7:30 to 11:00 above 8 to 16 of our Zealots, Colossi and Immortals. All Stalkers were at his base, the guard
  counted the Zealots as enough, and the gateways made 23 more of them and no Stalker. Now only units that can shoot up count.
  What is missing comes from the gateways, next to the base that is hit, after 3 seconds also from the attack, and some Stalkers
  stay home once flyers were here. Nobody walks below what he can't hit.
- **A raid that has its guard is no army on its way.** Six Mutalisks sent 14 units home, and then the other 34 as well.
- **No attack of everyone starts while a big raid is at home** (`BULWARK_RAID_FIRST`). It was called off in the same second, and the
  next one had to wait for a minute: all nine times in our test logs.
- **Finish:** closing out starts when we have three times their army, not only at a 2 to 1 trade. Strikes go for any known
  building when no base is known. Phoenixes look for lifted buildings.

## Flyers over our probes while the attack is out

Staged on 2026-12-24 with the debug interface: a few flyers appear at a base of ours once most of the attack is more than 50 cells
away. One game each, probes lost per raid:

| Raid | Before | With `bot/flak.py` |
| --- | --- | --- |
| Two Banshees | 20 and 26 | 13 and 6 |
| Six Mutalisks | 8 | 10 and 9, and the attack went on and won during the second raid |
| Two Oracles and two Void Rays | 4 | 4 |

The gain is against Banshees, which hover where nobody can hit them. Mutalisks kill 7 to 9 probes in the first ten seconds, before
anybody is there, and these staged ones always reach the mineral line. For a while the guard was there but the whole attack still
turned around for them: 25 probes lost, because everybody was on the road.

## Full supply, a full bank, and no attack possible

In 24 of our 55 ladder games of ten minutes or more we stood at full supply with at least 1,500 minerals for two minutes or longer,
up to 14,000 minerals in the bank: in every game we lost after 18 minutes, and in the 45-minute tie. The attacks wait because "they have
more army", or leave and turn round because the fight judge says no. At full supply the bank buys nothing.

`bot/runby.py` spends it (`BULWARK_RUNBY=0` turns it off): after ten seconds of that, 6 to 12 Zealots with Charge walk to the base of
theirs that is furthest from their army. The way leads around every group of theirs that could stop them. They kill workers, then the
townhall, then go on to the next base, and never come back. When their army comes they run to another base, if there is one. What dies is
replaced from the bank, usually by better units: in one test game the supply was full before the Templar Archives stood, and not one
Templar was made in five minutes.

One game each against the strongest computer, killed / lost at 14:00:

| Game | Without raids | With raids |
| --- | --- | --- |
| Torches, Terran with flyers: nobody could attack from 10:00 on | 1,975 / 900, 8,500 minerals banked | 30,650 / 9,425 (first version), 28,975 / 7,725 (this one) |
| Disco Bloodbath, Terran: attacks of 40 units left every 30 to 60 seconds and came home without a fight | 14,975 / 5,350 | 4,400 / 1,350 (first version) |
| Acropolis, Protoss: their army stood at the only way into their bases | no raid could leave | |

- In the second game six Zealots were on a raid when the attack of everyone left that won this game without them: 35 units turned round
  where 41 had fought. So raids now leave only while that attack can't leave because they have more army.
- The first raid on Torches killed 1,125 for 1,200. The gain came from what their army did meanwhile: it met ours in parts, and fell
  from 9,400 to 325 between 10:07 and 12:37.
- A raid tells how it went in the log ("runby #1 is over after 77 s: they killed 1125 and were worth 1200"), and "runby: no base to go to"
  says why none leaves.
- **They look at the way ahead** (added the same day). The way was planned once, around their army as it stood when the raid left. In a
  later game 12 Zealots walked into a whole Terran army that a scout had in sight, and died for 50 resources. Now the raid checks the next
  45 cells every two seconds and takes another way, another base, or goes home. It also waits up to 30 seconds longer while we don't know
  where most of their army is. Two games in which raids were made to leave from 7:20 on, against a whole army at home: on Pylon two raids
  killed 1,475 for 1,000 and 1,750 for 1,181. On Torches, where that army stood between our bases and all of theirs, three of four turned
  away and came home (400 killed, a few Zealots lost), and the fourth was caught between two halves of the army and lost all ten.

**A won fight is no reason to go home.** An attack goes home when it loses units to something it can't see. The rule compared what fell
in the last six seconds with the enemies in sight, and after a won fight few are left: in 5 of 110 test games it turned round after
killing two to eight times what it lost (4,900 for 1,050 in one, with four enemies left). Now what it killed in these seconds counts too.
That was not enough: units that were hurt early on fall at the end of a fight, when there is little left to kill. 6 of 10 staged attacks
that had won against 59 Terran units (4,150 to 4,775 killed, 2,650 to 4,200 lost) were still called off. In the six seconds before, they
had killed 0.7 to 0.8 times what they lost. In five practice games where Dark Templar, tanks or a turret did it, that was 0.05 to 0.55.
So now the attack goes home when what it sees and kills is worth less than 0.6 times what it loses.

## Tests

`tools/ghost.py` plays the bot against a copy of a ladder opponent: same units, bases and workers at the same times as in the
replay. It does not dodge or cast like the real one, so it is easier to beat; `--strength 1.3` gives it 30% more army.

Old against new on eight copied opponents with 30% more army, same seed, stopped at 18:00:

| Copy of | Old bot | Killed / lost | New bot | Killed / lost |
| --- | --- | --- | --- | --- |
| Vesper (31:42) | not finished | 61,450 / 27,750 | won 12:31 | 37,675 / 6,250 |
| LoveBuzz | not finished | 45,925 / 16,275 | won 15:06 | 32,375 / 10,525 |
| Blinkstep | won 16:40 | 30,200 / 13,950 | won 15:14 | 27,875 / 9,200 |
| PaperCuts | won 14:25 | 28,100 / 10,325 | won 13:41 | 26,750 / 6,575 |
| v1 | won 17:10 | 32,975 / 17,275 | won 16:40 | 35,650 / 16,925 |
| Prodoc | won 14:35 | 30,675 / 5,500 | won 13:49 | 30,425 / 12,550 |
| Murmur | won 13:18 | 21,550 / 3,375 | won 13:13 | 21,175 / 4,900 |
| Voltron | not finished | 37,225 / 16,875 | not finished | 10,475 / 2,950 |

**New: 7 of 8 won, 3.2 killed per 1 lost. Old: 5 of 8 won, 2.6.** One game each, so this shows the direction, not the size. In
the Voltron copy the new bot stood at full supply with up to 23,000 banked against an army of the same size. Since then a
big bank lowers the lead it asks for. `tools/finish_lab.py` (an enemy that lifts its last buildings to where nobody can
walk) was won at 10:07.

**Still open: about even armies and a big bank.** The Voltron copy again, now with the lower bar: everyone left at 12:57 and
killed 9,150 for 17,025 lost by 17:51, again no winner at 18:00. The old bot had gone with everyone at 10:31, when their army was
smaller (6,900 instead of 9,100), and killed 29,000 for 16,000 from there on. So the good moment is early, and with even
armies later on a bank alone does not win the fight.

**Together with the other changes that were live by then** (fight judge, recall, packs, spending, probes that run; main 76928fa)
the bot played three of the copies again, same strength and seed. This is one game each and says nothing about which change did it:

| Copy of | Bot from before | Killed / lost | This change alone | Killed / lost | All together | Killed / lost |
| --- | --- | --- | --- | --- | --- | --- |
| Voltron | not finished | 37,225 / 16,875 | not finished | 19,250 / 17,600 | not finished, 10,025 army against 275 | 27,775 / 9,050 |
| Vesper (31:42) | not finished | 61,450 / 27,750 | won 12:31 | 37,675 / 6,250 | won 14:29 | 42,825 / 10,125 |
| Blinkstep | won 16:40 | 30,200 / 13,950 | won 15:14 | 27,875 / 9,200 | won 14:27 | 27,575 / 4,925 |

In the Voltron copy the strikes now took eight bases for 450 lost before the first big fight, because they leave when the fight judge
says so, and the bank stayed under 6,000. Joining the parts also showed a bug that none showed alone: a strike of 26 went home
because one unit on its way to it met an enemy and was judged as if it were the whole group.

**A lead lost on the ladder, played again.** NexusPrime (Protoss, Ultralove) beat the version of 03:47 UTC at 23:06, although we had
1.4 to 1.8 times their army from 9:00 to 18:00. Five attacks near their bases killed 18,175 for 27,100 lost: about 40 Stalkers against
6 to 13 Immortals. The bot of an hour later (main a40c542, with this change, the new army against Protoss and the early attacks) won
both copies of that game: at 13:48 against the same units (26,625 killed / 4,800 lost), and at 11:24 against 30% more of them that also
lost what the real ones had lost by then (19,850 / 3,675). Again one game each.

What went wrong on the way, so nobody tries it again:

- Attacking at 1.05 times their army: strikes turned round at their army again and again, and the Blinkstep copy was not
  finished at 18:00 with 23,000 lost, against 9,200 with 1.4.
- Attacking on an old look: at 8:12 their army was already on its way past ours. A good part of it must have been seen lately.
- Closing out by kills against losses alone: once it sent everyone, without retreat, into an army that had grown back.
