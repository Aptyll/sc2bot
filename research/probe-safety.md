# Probes run from raids (2026-12-24)

The code is `bot/probe_safety.py`; `BULWARK_PROBE_SAFETY=0` switches it off.

## The problem

No probe ever left its mineral line, whatever was shooting at it. In 63 ladder games that cost 2,653 probes: 86 per
lost game, 16 per won one. Two out of three died at a base while another finished base of ours was quiet. One
cloaked Banshee killed 28 in 52 seconds. A marine and SCV rush killed all 37 while our stalkers were winning the
fight.

## What raiders really kill

Counted in 12 recorded ladder games: minerals of probes killed per second (100 per probe) against what the raiders'
weapons could do if they did nothing else.

| Weapons could kill, per second | 32 | 61 | 116 | 203 | 434 | 793 |
|---|---|---|---|---|---|---|
| Really killed, per second | 8 | 27 | 29 | 68 | 75 | 113 |

So about 2.2 x (weapons)^0.6. More raiders get in each other's way, shoot the same probe twice, and shoot at the army.

## The rule

Every 0.18 s, for every base, in minerals:

- **Stay:** kills per second x how long the raid goes on, but not more than all probes there. The rate starts at the
  table above and moves towards what these raiders killed in the last 6 seconds. The raid lasts until our units nearby
  have won, 20 s if they can't, 40 s for cloaked units we can't detect.
- **Leave:** mining lost on the way there and back, 60% less income while two lines share one base, and some probes
  shot on the way. If the raiders come after them, all of it was for little. Whether a unit type does is a guess at
  first (40% for hellions, banshees, oracles and the like, 15% for the rest) and known once we saw it.
- The line empties if leaving is at least 100 cheaper, and fills again when waiting costs more than going back.
- A nexus about to fall is left 8 seconds before.
- One weak unit doesn't stop a base: only the probe it hits runs.

Settings are the `RAID_*` block in `bot/config.py`. None of them is delicate: changing 17 of them one at a time moved
the result on the recorded games by -8% to +2%.

## What we tried that didn't work

- **Weapon numbers without the ladder data:** probes ran from everything, and mining lost more than they saved.
- **Running from raiders that follow at the same speed.** Two banshees flew after the probes from base to base. As
  many died as if they had stayed, and nobody mined. That is why the bot now learns who follows.
- **Going by "does the game call it a snapshot".** On the ladder's version (4.10) that only says whether we see the
  ground below. A cloaked Banshee behind the mineral line was ignored for its first six seconds.
- **Counting a death at the base the probe belongs to.** A probe that is hit belongs to the next base at once, so the
  raided base looked harmless and nobody left it.
- **Keeping a base empty while any raider is near.** One leftover marine kept 16 probes away for 30 seconds.
