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

**Total: strikes on 8 won, 3 lost, 13 undecided; off 5 won, 3 lost, 16 undecided.** That leans towards strikes but is not
proof: with 24 games a side, luck alone can do this. In the newest version, strikes made no visible difference.

- All three losses with strikes on were decided at home: two at about 10:45 against a full enemy army, one before any strike left.
- The strikes themselves: 72 trips destroyed 35 bases. While they were out we killed 123,000 and the strike groups lost
  34,000. The first number includes kills at home, so the true ratio is lower.
- Only the full version (`BULWARK_STRIKE=2`) was measured. One base per trip (`1`) was not tested on its own.

What went wrong on the way, so nobody tries it again:

- Regrouping by walking to the middle of the group: two halves chased each other for a minute. Now the leaders wait.
- Waiting without a limit: 22 of 39 units stood still for 75 s because the others were stuck. Now at most 8 s.
- Coming home only once our buildings were hit: their army arrived long before the strike did. Now a big army on its way
  to us is enough.

Open: when strikes are on, the bot still sends the whole army when it is maxed with a big bank, even into a bigger enemy.
Several of the most expensive fights started that way. Try holding that attack back and hitting bases away from their army.
