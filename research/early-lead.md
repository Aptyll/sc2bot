# Attacking early when far ahead

Until 2026-12-24 the bot never left home before 8:30. Between 5:00 and 8:30 it now attacks when what it can send is worth
at least 1.35 times the enemy's whole army, as far as our scouts know it, and they have just looked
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
