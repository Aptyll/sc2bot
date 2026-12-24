# Attacking early when far ahead

Until 2026-12-24 the bot never left home before 8:30. Between 5:00 and 8:30 it now attacks when what it can send is worth
at least 1.35 times (1.15 against Protoss) the enemy's whole army at the time we get there, as far as our scouts know it, and they have just looked
(`early_lead` in `bot/strike.py`, `EARLY_LEAD_*` in `bot/config.py`, `BULWARK_EARLY_LEAD=0` turns it off). Everyone goes
except two units, sentries and slow zealots too. The group turns around when the scouts find more than they thought, when
the fight goes badly, or when a real attack reaches our bases.

## Why

- **We are often far ahead and do nothing with it.** In 63 ladder games our army was worth at least 1.5 times theirs in 43%
  of them at 5:00 and in 52% at 8:00. In the loss to yenniku (2026-12-23) our phoenix saw their whole army at 6:51,
  worth 425. Ours was worth 2,800 and stayed home; we lost at 15:30.
- **The best Protoss bots win in exactly this window.** The eight strongest ones on AI Arena attack with their whole army
  between 4:30 and 8:30 when they are ahead.
- **The lead has to be big.** 916 attacks between 4:30 and 9:00 in 585 bot games, all races, by army value at the start:

| Attacker's army / defender's | Attacks | Killed per lost | Killed more than it lost | Won the game |
| --- | --- | --- | --- | --- |
| under 0.75 | 125 | 0.8 | 24% | 24% |
| 0.75 to 1 | 151 | 1.4 | 45% | 47% |
| 1 to 1.25 | 161 | 2.0 | 48% | 55% |
| 1.25 to 1.5 | 106 | 2.0 | 48% | 56% |
| 1.5 to 2 | 119 | 2.7 | 61% | 71% |
| 2 to 3 | 111 | 3.2 | 72% | 78% |
| over 3 | 143 | 6.8 | 90% | 87% |

  The last column also says that whoever has that much more army wins anyway. "Killed" counts workers and buildings.

## Can the bot know it?

Yes, well enough. The bot's memory was run over our ladder replays with our own fog. Between 5:00 and 8:30 their real army
was 0.9 times our estimate (median) and 1.15 times in the worst tenth. A recent look at most of it was there 60 to 90%
of the time.
That is why 1.35 by our estimate is enough: it is about 1.5 in truth.

**Scouting phoenixes look at their army first** (`Recon.army_looks` in `bot/recon.py`, `SCOUT_ARMY_*`,
`BULWARK_SCOUT_ARMY=0` turns it off). The attack needs a recent look, and in 7 of 9 test games against copies of ladder
opponents there was none between 5:00 and 6:45. The second phoenix (5:10 to 5:55) went round expansions that nobody had
taken: a place never seen counted as the most urgent one. From 4:30 on a phoenix now goes to their army when most of it has
not been seen for 30 s: where it was last seen, in front of their natural, at the natural, then at their other bases. From
5:00 to 7:30 on the ladder half of their army or more stood in front of the natural in 41% of 128 looks, on our half in 22%
(our own units see it there), and mostly around the natural otherwise. It flies closer than before (7 instead of 10 away),
because from the edge of its sight it counted half of them. A group worth less than a quarter of all we know of is not
followed: one scout ran after a single zergling. The first phoenix (3:35) still goes for their main.

How much of the time the bot knew enough, in test games against copies of ladder opponents (one game each, a check every
15 s; Zerg copies were not played before the change):

| Opponent | 5:00 to 6:45 before | after | 6:45 to 8:30 before | after |
| --- | --- | --- | --- | --- |
| Terran (v1) | 0% (5 games) | 86%, 0%, 0% | 86% | 100% (3 games) |
| Protoss (NexusPrime) | 43% | 57% (2 games) | 100% | 100% |
| Zerg (Enyo) | | 71% | | 67% |
| Zerg (Murmur) | | 43% (3 games) | | 33%, 86%, 100% |
| Zerg (WITHOUTNUMBER) | | 57% | | 75% |

In the two Terran games without a look the copy's army stood at a third base we had not seen yet. On the ladder that was the
case in 2% of the looks.

## What it did in real games played on

Six moments from ladder losses, set up again as they were (units, buildings, workers, and what our scouts knew), then played
on for 200 seconds by the bot. The enemy army walks where it walked in the replay, and defends together once three of our
units reach one of its buildings. "Ahead" is our army + 50 per worker + 400 per base, minus theirs.

| Game | Moment | Stays home: killed / lost, ahead | Attacks: killed / lost, ahead |
| --- | --- | --- | --- |
| yenniku (Terran) | 6:46 | 3,625 / 275, +1,765 | 5,000 / 1,125, **+3,180** |
| PaperCuts (Terran) | 5:27 | 1,475 / 1,250, +3,310 | 1,225 / 1,350, **+3,520** |
| Enyo (Zerg) | 5:39 | 4,100 / 2,250, +1,667 | 4,400 / 1,600, **+2,461** |
| LoveBuzz (Terran) | 7:29 | 5,775 / 4,550, +4,309 | 5,800 / 3,925, **+4,775** |
| Voltron (Terran) | 5:51 | 1,325 / 1,175, **+3,393** | 850 / 650, +3,095 |
| Enyo (Zerg) | 5:58 | 5,400 / 3,500, **+116** | 5,800 / 4,275, -299 |

Better in 4 of 6, by 362 on average. That is a hint, not proof: the spread is almost as big (+-281). The full game against a
copy of yenniku was won at 12:43; the real one was lost at 15:30. The ladder has to judge the rest.

## The first one on the ladder, and what it changed

Slenderina (Protoss), 2026-12-24 04:36Z, won at 10:27. Our first early attack left at 5:08 and arrived at 5:35 with 1,500
against 450 and a shield battery. It went home at 6:12 with next to nothing killed. The replay shows why:

- **Zealots ran after probes and stalkers.** A zealot without Charge walks 3.15 cells a second, a probe 3.94, a stalker 4.13.
  Our zealots spent 150 seconds together with an order on one of them and hit something in a third of that time.
- **Two stalkers shot one pylon for 20 seconds.** An attack order stops at every building on the way.
- **Ten new units stood at home**, because reinforcements wait for six that home can spare.

Playing that moment on with today's bot showed two more:

- **It turned back halfway for nothing.** The guess of their army grows by 15 a second since the last look. For a group of
  1,150 that is enough to call it off while it walks.
- **It left a won fight** because it lost one stalker to shots from high ground. One stalker is 15% of such a group, and that
  rule was made for lurkers and big groups.

Now (`BULWARK_EARLY_HITS`, `BULWARK_CHASE`): a zealot that runs for two seconds and gets no closer tears down a building for
eight, unless something comes within reach (cannons and batteries first, then pylons). The group walks past buildings that
can't shoot, takes a base it comes across on the way first, and turns back only for what somebody has seen. New units follow in
fours, all but two. Leaving, they shoot what is in range.

Six ladder moments played on for 200 seconds, one run each, this time against an army whose ranged units step back from our
zealots and workers that run from them:

| Game | Moment | Before: killed / lost, ahead | Now: killed / lost, ahead |
| --- | --- | --- | --- |
| Slenderina (Protoss) | 5:03 | 375 / 100, +4,181 | 1,925 / 200, **+7,639** (their only base gone at 6:30) |
| yenniku (Terran) | 6:46 | 4,225 / 950, +2,336 | 4,400 / 1,150, +2,297 |
| PaperCuts (Terran) | 5:27 | 4,200 / 4,000, +4,214 | 4,075 / 2,975, +4,448 |
| Enyo (Zerg) | 5:39 | 5,175 / 1,525, +3,274 | 5,150 / 2,100, +3,182 |
| Voltron (Terran) | 5:51 | 325 / 100, +2,847 | 275 / 0, +2,677 |
| Enyo (Zerg) | 5:58 | 9,450 / 1,175, +7,589 | 8,300 / 2,125, +5,398 |

One clear win and four about equal. In the last one both versions called the attack off at 6:23. The old one then went out
again at 7:15, the new one had no fresh look at their army and stayed. Single runs: equal ones differ by that much too.

One full game with everything in it, against the copy of that opponent: won at 9:54, 10,800 killed for 925 lost, no errors.
Its first attack still did little (5:50 to 6:41, 100 killed for 350 lost): it turned to the closer base at 6:23 and was called
off by the fight forecast at 6:41, with six more units ten seconds away.

## A third of the army stayed behind

"Everyone but two units goes" was the plan, and the paper test above counted it that way. In a real game five to seven
stalkers are out as lookouts, rovers and tower watchers by 6:00. They were neither counted nor sent:

| Copy of | At 6:00 we have / they have | Counted as "could go" | With the lookouts |
| --- | --- | --- | --- |
| yenniku (Terran) | 3,175 / 1,400 | 1,850 | 2,750 |
| Slenderina (Protoss) | 3,141 / 450 | 1,525 (what had left) | 1,521 left at 5:00 instead of 5:50 |

On the 50 ladder games of the paper test that is the difference between attacking early in 12 games, with 3.6 times their army
at home and 2.2 times in the group, and in 29 games, with 1.8 times at home and 1.6 times in the group. Now they go along, and
nobody is sent out to watch while the attack lasts (`BULWARK_EARLY_EVERYONE`). The stalkers that guard the mineral line stay.

Quick games with it, one or two each, killed / lost, no errors:

| Copy of | Without | With the lookouts |
| --- | --- | --- |
| Slenderina (Protoss) | won at 9:54, 10,800 / 925 | won at 8:55, 6,425 / 625 |
| Enyo (Zerg) | 15,275 / 2,400 at 11:00, two bases left | 14,525 / 625 at 10:00, no base since 9:30 |
| yenniku (Terran) | 13,175 / 350 at 11:00, no base since 10:00 | 13,000 / 1,400 and 11,400 / 2,675 at 10:00 |

Against the copy of yenniku it does not help: there the guess of their army is the brake (2,400 instead of 1,400 at 6:00).

## 27 units that stood together, counted as 16

One of these games showed an attack with 4,650 turning around for 2,700. An attack on its way checks who is together, and lets the
rest catch up. That check took the first unit with more than half of the others within 12 cells of it, and from a unit at the
edge that was 16 of 27 that stood close together. The other 11 were "stragglers", the seconds of gathering counted as waiting
for them, so they were left behind at the first look, and the 16 were worth less than 1.1 times their army. In 21 of 59 log
lines of quick games less than 80% of an attack was "together". Now it is the biggest group around any unit, gathering is no
waiting, and whoever follows counts. This was in every attack since strikes exist, not only in the early ones.

## They go on building while we walk

Playing ladder moments on showed attacks that left with 1.8 times their army and stood in an even fight 35 seconds later: 2,450
against about 1,250 at 5:58, 2,300 against 2,200 at 6:36 (copy of Enyo, Zerg). Going home from there cost 700 to 1,300 more.
So the rule was run again over our fogged memory of 50 ladder games, and their true army looked up 45 seconds after leaving:

| Our group must be worth | Attacks before 10:00 | 1.35 times their army on arrival | Less than their army on arrival | Median on arrival |
| --- | --- | --- | --- | --- |
| 1.35x the guess (before) | 30 of 50 games | 15 | 7 | 1.37 |
| 1.35x (the guess + 35 s of building) | 20 | 15 | 1 | 1.69 |
| **1.35x (the guess + 50 s)** | 19 | 15 | 1 | 1.79 |
| 1.5x the guess | 24 | 16 | 5 | 1.65 |
| 1.5x (the guess + 35 s) | 18 | 15 | 1 | 1.79 |

We use 45 s (`EARLY_LEAD_WALK`, `BULWARK_EARLY_WALK=0` is the old rule), about 10 s to gather and 35 s to walk. The 11 attacks
that no longer happen were worth 0.66 to 1.31 times their army on arrival, five of them in games we lost (Enyo twice, Voltron,
Prodoc, Blinkstep). The good ones leave at the same time or up to 86 s later (19 s in the median). Against Zerg hardly any
early attack is left: they build fastest, and none of the attacks before 8:30 had 1.35 times their army on arrival, whatever the rule.

This counts armies, it says nothing about the fights. An attack we don't make can't surprise anyone either.

## Against Protoss 1.15 is enough (2026-12-24)

A practice Protoss with an army like the best tenth of strong human players ([human-protoss.md](human-protoss.md)), controlled by our own bot, one game on each map of the friend.
The attacks fight better since the repairs in [mid-game-strikes.md](mid-game-strikes.md) and [fight-choices.md](fight-choices.md), so we asked again how big the lead has to be:

| Map | 1.35 | 1.15 |
| --- | --- | --- |
| Ephemeron | won at 7:20 | won at 7:58 |
| Acropolis | won at 8:24 | won at 8:28 |
| Triton | won at 8:53 | won at 9:52 |
| Thunderbird | won at 9:08 | won at 9:13 |
| World of Sleepers | **even at 14:00** | won at 8:34 |
| Disco Bloodbath | **even at 14:00** | won at 8:49 |
| Winter's Gate | not played | won at 9:54 |

On World of Sleepers we had 1.9 times their real army at 6:22 and still 1.5 times at 8:10, and nobody left until 10:00, because three margins came on top of each other: our guess is 1.15 times
their real army (middle of 229 fresh looks between 5:00 and 8:00), 675 more for what they build while we walk, and then 1.35. The smaller bar makes the first fight worse and the game
shorter: on Winter's Gate the attack of 5:50 killed 4,425 for 3,800, the next one two minutes later ended it. On arrival it is about 1.3 times their real army now.

One game per map can't tell 8:24 from 8:28. It does show that waiting for a better moment cost two games their moment. Terran and Zerg keep 1.35: they build faster, and nobody has asked them again.
`BULWARK_PVP_EARLY_RATIO=1.35` is the old rule.
