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
  a patch earns a third, the fourth nothing, one that only waits nothing either), and some probes shot on the way. If the raiders come after them, all of
  it was for little. Whether a unit type does is a guess at first (40% for hellions, banshees, oracles and the like,
  15% for the rest) and known once we saw it.
- The line empties if leaving is at least 100 cheaper, and fills again when waiting costs more than going back.
- A nexus about to fall is left 8 seconds before.
- One weak unit doesn't stop a base: only the probe it hits runs. Unless it kills two probes in 6 seconds.
- **Stand:** where a few raiders are in a mineral line and no army is near, the probes attack them together, if that
  costs less than mining on or leaving. Details below.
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
died. That is fixed. Six other ladder raids played again on the version of 03:40 UTC, with everything the other threads
had merged by then: 48 probes lost, where 124 died in the real games in the same seconds.

The version that went live differs from the one counted above in one point: nobody goes to fight at a base the others
have left. A quick check on 21 of the staged raids gave 13.8 lost, against 16.4 without and 11.5 for the version above.
So the gain on staged raids is smaller than the table says. The difference comes mostly from raids by a whole army on a
nexus that the practice game puts back at once.

Three cloaked Banshees at 4:25, copied from a ladder opponent (`tools/rush_lab.py --rushes banshee`): 11 probes lost by
6:30 before, 1 by 7:00 with this and the earlier detection. One game each.

## Probes fight a lone raider together

In a replayed ladder raid one Adept killed 14 of 33 probes in 33 seconds. The other base was under attack, so there was
nowhere to run, and after 6:00 probes were never sent to fight. In 22 recorded ladder games only 65 of 1,317 lost probes
died like that, 30 of them to a single Reaper, which probes can't catch. A person who sees it will do it on purpose.

The rule adds up the fight for every number of probes and takes the cheapest one that wins. Not against flyers, splash, or
marines with a medivac. They go on as long as the raiders will be dead within 18 seconds at the speed they really go down.
If not, or if nobody has reached them after 6 seconds, they stop for 30 seconds, or 60 if the raiders are faster than they
are (Reapers, Stalkers). `BULWARK_PROBES_STAND=0` switches it off.

The first version:

| Raid, with none of our army at home | Raids | Probes lost per raid, before | with | Mined, before | with |
|---|---|---|---|---|---|
| One raider that shoots and can be caught (Marine, Marauder, Roach, Hydralisk) | 4 | 4.8 | 1.5 | 2,336 | 2,702 |
| 2 or 3 of those | 3 | 10.3 | 6.3 | 1,878 | 2,165 |
| 1 to 8 Zerglings, Zealots or Adepts | 8 | 5.1 | 3.5 | 2,410 | 2,506 |
| 6 Marines, 2 Reapers, 1 Stalker | 3 | 15.7 | 14.0 | 2,022 | 2,115 |
| All | 18 | 7.7 | 5.3 | 2,240 | 2,428 |

One game per race (`tools/raid_lab.py --drill 3`), so single rows are rough. Against Zerglings, Zealots and Adepts the
old rule already sent probes, but only before 6:00, and these raids came before that. The Adept raid from the ladder,
played again, cost 7 and 10 probes instead of 14.

## How probes fight

Watched five times a second, nine probes attacked one Adept in our mineral line. Four reached it. The other five stood
behind them until it was over, 9 seconds later. A probe with an attack order walks around other units, and between
nexus and patches there is no room for that. A probe on its way to mine walks through all units, ours and theirs.

So `bot/probe_fight.py` (`BULWARK_PROBE_FIGHT=0` switches it off):

- sends a probe that can't reach its enemy to mine at a patch, or home with its minerals, if that straight walk leads past
  the enemy. Once it is there it attacks.
- takes a probe out of the fight when the next shots would kill it. It keeps away until the raiders are gone, and a fresh one
  takes its place. Zerglings and Zealots hardly kill anyone that way.

Practice fights in the 4.10 client, in the mineral line, raiders that go for the weakest probe in reach:

| Raiders | Probes | Fights each | Lost, attack orders only | Lost now | Seconds, attack orders only | Seconds now |
|---|---|---|---|---|---|---|
| 1 Adept | 9 | 13 | 3.1 | 1.8 | 10.7 | 7.5 |
| 2 Adepts | 9 | 3 | 7.3 | 4.7 | 13.6 | 11.2 |
| 3 Marines | 14 | 9 | 3.2 | 1.6 | 7.5 | 4.3 |
| 1 Zealot | 9 | 13 | 2.4 | 0.1 | 8.6 | 6.1 |
| 2 Zealots | 14 | 3 | 9.3 | 1.0 | 17.7 | 13.8 |
| 5 Zerglings | 14 | 3 | 4.7 | 1.0 | 9.7 | 8.0 |
| 8 Zerglings | 14 | 6 | 6.5 | 2.3 | 11.4 | 8.9 |

With 141 more of them, 18 kinds of raids against groups of 6, 10 and 16 probes, the bot now knows what a fight costs
(`stand_fight`): each probe does 90% of what its weapon could, 14 have room around one raider, and a probe is out after
36 damage, or 65 if the raiders have no gun and must walk to the next one. Of the damage by raiders with a gun 85% ends in
dead probes, of that by Zerglings and Zealots 19%. It says the right winner for 53 of the 54 groups, and is off by 0.8
probes and 1.3 seconds on average.

The staged raids of the section above, live bot against this one, one game per race:

| Raid, with none of our army at home | Raids | Probes lost per raid, before | with | Killed, before | with |
|---|---|---|---|---|---|
| 1 Marine, Marauder, Roach, Hydralisk or Stalker | 5 | 2.8 | 1.2 | 425 | 600 |
| 2 Marauders, 2 Roaches or 3 Marines | 3 | 6.7 | 5.0 | 600 | 600 |
| 1 to 8 Zerglings, Zealots or Adepts | 8 | 4.8 | 2.5 | 1,150 | 1,350 |
| 6 Marines, 2 Reapers | 2 | 11.0 | 9.0 | 0 | 500 |
| All | 18 | 5.2 | 3.3 | 2,175 | 3,050 |

Two versions before this one showed what goes wrong when probes stop too early. A Stalker with 20 of 160 hit points left
was let go and killed 5 more. A Marauder and a Roach were let go before the probes had reached them, and killed 8 and 5.

Still bad: 6 Marines with nobody at home kill about as many probes as before (16 and 11, one raid each), but now all six
die. Two Adepts shoot every probe twice at the same moment, so nobody can step out: 7 lost.

The probes that help in the rush defense fight the same way. Practice rushes with it, one game each: an early pool and a
Zergling flood, both held with 2 probes lost.

## Safe ways: around the raiders, or out of sight

The first ladder game with running probes (NexusPrime, 5228722) showed the next leak: they ran past the enemy army. In 24
recorded ladder games every road out led past the raiders in 28 of 73 raids. In one replayed raid 10 of 12 fleeing
probes died that way, in another 13 that only changed from a crowded base to one with room.

Now one search over the walkable map (`bot/safe_way.py`, 5 ms, only while raiders are near) answers for every probe at
once. What a way costs is counted in seconds of one probe's work: walking, less work at a crowded base or none while
waiting, and its share of the probes that get shot. So the answer is the cheapest of three things:

- the way to the next base, around the raiders if the detour is worth it;
- a spot to wait. It costs more the closer raiders are, and the further it is on their side of our bases, because their
  next units come from there;
- a walk past the raiders, if they are weak.

Probes on such a way get new orders whenever the picture changes. After 25 seconds of waiting they take any base they can
reach without being shot. `BULWARK_SAFE_WAYS=0` switches all of this off, and the rest of this section with it.

Watching the first version in eight raids showed that it helped a lot in two and not at all in six. What was wrong:

- **A fallen nexus sees nothing.** The moment it fell, its killers were out of sight, and the hidden probes went back to
  work through them. Raiders that went out of sight now count for 15 more seconds where they were last seen.
- **"At least 16 away" was too strict.** In a dead end 14 away from five Marauders the probes ran past them to get further
  away, and seven died. That is why the distance is a price now and not a limit.
- **A move order gets stuck.** Probes on their way to mine walk through other units, probes with a move order don't: in a
  third of their last seconds they stood still or crawled between fighting units. Now they are sent to mine at a far
  mineral field whose way starts like theirs, wherever there is one (about 6 of 10 times).
- **Others walked in.** Builders went to put a pylon where the raid was, the nexus probe went to its spot, the third probe
  on a patch changed to a base with room, and the warp prism dropped its probes among the raiders. Builders and base
  changes now need a road nobody shoots at, and the prism turns back.

The biggest raids from our recorded ladder games again, 80 seconds each, one run per version. The enemy units walk where
they walked then and go for probes when they did then:

| Raid | Probes lost, before | with safe ways | Mined, before | with safe ways |
|---|---|---|---|---|
| Zerg, 11:17 | 23 | 11 | 2,919 | 3,454 |
| Zerg, 12:47 | 28 | 3 | 1,343 | 1,626 |
| Terran (yenniku), 5:12 | 10 | 9 | 2,910 | 2,725 |
| Terran (yenniku), 10:05 | 17 | 2 | 4,151 | 4,252 |
| Terran (yenniku), 12:36 | 31 | 3 | 3,094 | 3,394 |
| Protoss, 7:52 | 7 | 10 | 1,702 | 1,625 |
| Protoss, 15:56 | 13 | 1 | 2,420 | 2,779 |
| Protoss, 19:21 | 23 | 8 | 1,790 | 1,862 |
| Protoss (NexusPrime), 20:06 | 10 | 10 | 4,475 | 3,608 |

All nine together: 57 probes lost instead of 162, and 2% more mined. The same version can lose 10 or 24 probes in the same
raid, so single rows say little.

Still open: a dead end that the raiders walk into (NexusPrime, 20:06). The probes would have to leave before they arrive.

## Stalkers next to an intruder keep shooting it

The guards of the main mineral line take care of small raids alone, so that the army holds its place. In the loss to
yenniku four stalkers were shooting at a Banshee when it came close enough to the main to be the guards' business. They
walked back to their posts, it cloaked, and it killed 28 of 37 probes. Now every stalker within 12 of an intruder it can
see helps the guards (`EarlyPositions.leave_to_guards`).

## What we tried that didn't work

- **Weapon numbers without the ladder data:** probes ran from everything, and mining lost more than they saved.
- **Running from raiders that follow at the same speed.** Two banshees flew after the probes from base to base. As
  many died as if they had stayed, and nobody mined. That is why the bot now learns who follows.
- **Going by "does the game call it a snapshot".** On the ladder's version (4.10) that only says whether we see the
  ground below. A cloaked Banshee behind the mineral line was ignored for its first six seconds.
- **Counting a death at the base the probe belongs to.** A probe that is hit belongs to the next base at once, so the
  raided base looked harmless and nobody left it.
- **Keeping a base empty while any raider is near.** One leftover marine kept 16 probes away for 30 seconds.
