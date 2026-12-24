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
- **Leave:** mining lost on the way there and back, less income while the other bases are crowded (the third probe on
  a patch earns a third, the fourth nothing), and some probes shot on the way. If the raiders come after them, all of
  it was for little. Whether a unit type does is a guess at first (40% for hellions, banshees, oracles and the like,
  15% for the rest) and known once we saw it.
- The line empties if leaving is at least 100 cheaper, and fills again when waiting costs more than going back.
- A nexus about to fall is left 8 seconds before.
- One weak unit doesn't stop a base: only the probe it hits runs. Unless it kills two probes in 6 seconds.
- Where the rush defense (`bot/rush.py`) fights together with the probes, nobody leaves.

Settings are the `RAID_*` block in `bot/config.py`. None of them is delicate: changing 17 of them one at a time moved
the result on the recorded games by -8% to +2%.

## Results

| | Raids | Probes lost per raid, without | with | Mined, without | with |
|---|---|---|---|---|---|
| Staged raids, all races (`tools/raid_lab.py --drill`) | 42 | 17.3 | 11.5 | 2,089 | 2,051 |
| Ladder raids played again from the replay | 12 | 18.6 | 16.6 | 3,024 | 2,842 |

Staged raids: worth 530 minerals each (standard error 126, 100 per probe), about the same against all three races, and
whether the raiders came after the probes or not.

Ladder raids: no clear gain. Many are attacks by the whole army, where everything dies in the end. They also showed a
bug: the bot kept pulling probes to fight at the base the others had just left, one by one, and nearly all of them
died. That is fixed, but the ladder raids were not counted again after the fix. The ladder will show it.

## What we tried that didn't work

- **Weapon numbers without the ladder data:** probes ran from everything, and mining lost more than they saved.
- **Running from raiders that follow at the same speed.** Two banshees flew after the probes from base to base. As
  many died as if they had stayed, and nobody mined. That is why the bot now learns who follows.
- **Going by "does the game call it a snapshot".** On the ladder's version (4.10) that only says whether we see the
  ground below. A cloaked Banshee behind the mineral line was ignored for its first six seconds.
- **Counting a death at the base the probe belongs to.** A probe that is hit belongs to the next base at once, so the
  raided base looked harmless and nobody left it.
- **Keeping a base empty while any raider is near.** One leftover marine kept 16 probes away for 30 seconds.
