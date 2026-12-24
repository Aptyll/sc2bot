# Stepping out of storms and shots

Until 2026-12-24 nothing in the bot looked at spells: stalkers stood in a Psionic Storm until it was over.
`bot/dodge.py` now runs last in every step and sends units out of storms (ours too), ravager shots, disruptor shots,
nukes and blinding clouds, whatever the rest of the bot told them.

## What it saves

Staged fights with `tools/dodge_lab.py`: our stalkers against an enemy that casts at the biggest clump as soon as it can.
Same fights with and without dodging. Values are minerals plus gas per fight.

| Enemy has | Fights each | Without: killed / lost | With: killed / lost |
| --- | --- | --- | --- |
| 3 disruptors | 6 | 2,525 / 2,042 | 2,575 / **700** |
| 3 High Templar with storm | 14 | 2,600 / 1,962 | 2,516 / **1,525** |
| 7 ravagers | 14 | 2,329 / 1,537 | 2,371 / 1,638 |

- **Disruptors:** clear. Stalkers blink away from the ball when Blink is ready, everything else runs.
- **Storm:** a gain of about 350 per fight, give or take 220. It should matter more against people: the game's storm
  is wider now and does 110 damage over 6 s (patches [5.0.15](https://news.blizzard.com/en-us/article/24225313/starcraft-ii-5-0-15-patch-notes)
  to [5.0.17](https://news.blizzard.com/en-us/article/24309308/starcraft-ii-5-0-17-patch-notes)), so leaving early
  saves most of it. The 4.10 test client has 80 damage over 3 s.
- **Ravagers:** no difference. Our stalkers move all the time anyway, so most shots miss. It costs nothing either, and
  helps units that stand still.

Measured in the 4.10 client: a ravager's spot shows up 1.34 s before the shot lands, a storm stays 2.4 s.

**Banelings** (added later on 2026-12-24): only probes run from them, and only near our bases. The army shoots them. Twelve
attacks by four banelings each killed 7 probes instead of 34. See [early-rushes.md](early-rushes.md).

## What it does not do

- Leave a liberator's circle: standing in one is sometimes right, because stalkers can shoot the liberator.
- Dodge lurker spines, fungal growth or a widow mine's rocket.
- Split up before a disruptor shot is fired.
