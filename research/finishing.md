# Turning a lead into a win

Question (2026-12-24): eight ladder losses went past 17:00 and one game tied at 45:00. Were we behind, or did we not finish?

**We were ahead.** In all eight losses our army was the bigger one when we first reached full supply, at 9 to 13 minutes.
In the tie we stood at 200/200 against 0 to 3 workers from 17:00 on. Army value, read from the replays:

| Opponent, end | Ours | Theirs |
| --- | --- | --- |
| Blinkstep 21:10 | 9,900 | 6,150 |
| Voltron 35:29 | 8,925 | 4,625 |
| Prodoc 17:53 | 8,950 | 5,100 |
| Vesper 31:42 | 9,725 | 7,325 |

Full supply is the best moment we get: our army can't grow any more, theirs can. Blinkstep's went from 5,800 to 11,050 while
ours stood at home with up to 10,700 in the bank. Six of the eight losses are older than the strikes of
`mid-game-strikes.md`, so part of this was already better.

## Why the lead was not used

1. **We guessed their army wrong.** The old rule took the biggest army ever seen, or a guess from the clock (9,000 from
   12:00), whichever was more. It does not go down when their army dies.
2. **Small raids called everyone home.** A quarter of our army's value near our buildings ended all six whole-army attacks
   in the Vesper and Voltron games, usually with 2 to 7 times their army on our side.
3. **Nothing finished a beaten enemy** unless the whole game's trade was 2 to 1. In the tie, 19 known buildings were never attacked.

## Knowing their army

New estimate: every army unit we have seen and not seen die, plus 10%, plus 500, plus growth since we last looked. Compared
with the true army in 12 ladder games, through our own fog (997 samples). 1.00 would be a perfect match:

| Game time | New: correlation with the truth | Old rule |
| --- | --- | --- |
| 7 to 9 min | 0.84 | 0.60 |
| 9 to 11 | 0.95 | 0.44 |
| 11 to 13 | 0.92 | 0.38 |
| 13 to 20 | 0.94 | 0.54 |

## What the bot does now (`BULWARK_LEAD=0` turns it all off)

- **Press a lead:** really near full supply, 5% more army than our guess of theirs (90% of it with 3,000 banked, 60% with 10,000), and a good part of their army seen in
  the last 45 s: nearly everyone goes, all unit types.
- **No blind early strike:** before 10:00 a strike needs a recent look at an army under 90% of ours. More bases alone is not
  enough. The review of the attack code counted 13 of 20 ladder games with a strike at 8:30 on that rule.
- **Home guard:** a raid during a whole-army attack gets about 1.5 times its value sent back. The rest goes on. If that would take over 45%
  of the army, everyone goes home.
- **Finish:** closing out starts when we have three times their army, not only at a 2 to 1 trade. Strikes go for any known
  building when no base is known. Phoenixes look for lifted buildings.

## Tests

`tools/ghost.py` plays the bot against a copy of a ladder opponent: same units, bases and workers at the same times as in the
replay. It does not dodge or cast like the real one, so it is easier to beat; `--strength 1.3` gives it 30% more army.
