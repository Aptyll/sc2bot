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
deciding test was a new one, on the code that ships: the same 9 matchups (Macro on Ley Lines and Acropolis, Timing on Pylon).

| Version | Won | Lost | Undecided | Killed / lost |
| --- | --- | --- | --- | --- |
| No strikes | 3 | 2 | 4 | 1.49 |
| Strikes, plus the old whole-army attack when maxed | 3 | 2 | 4 | 1.83 |
| **Strikes, no whole-army attack into a bigger army (ships)** | **4** | **2** | **3** | **2.53** |

Wins are too few to tell the versions apart. The trades point the same way in most tests, so that is the better evidence.
All three versions lost the same two matchups: Terran on Ley Lines, and a Zerg timing attack that wins before 10:00.
Neither loss of the shipping version had a strike in it: strikes don't fix those, and don't cause them.

- The whole-army attack: in one Protoss game it lost 11,000 and killed 6,000 in a single trip at 17:11, after strikes had
  traded about even or better for seven minutes. `BULWARK_STRIKE_HOLD=0` brings it back for comparing.
- Only the full version (`BULWARK_STRIKE=2`) was measured. One base per trip (`1`) was not tested on its own.
- Built-in AI only. The ladder is the real test.

What went wrong on the way, so nobody tries it again:

- Regrouping by walking to the middle of the group: two halves chased each other for a minute. Now the leaders wait.
- Waiting without a limit: 22 of 39 units stood still for 75 s because the others were stuck. Now at most 8 s.
- Coming home only once our buildings were hit: their army arrived long before the strike did. Now a big army on its way
  to us is enough.

Open: the Terran loss on Ley Lines, where the enemy attacks our bases from about 9:10 and most of our
army is dead by 10:00, before the first strike can leave.
