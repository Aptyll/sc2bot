# Where our army dies, and how the bot now protects it

Review of the three latest ladder losses on 2026-12-22 (LiquidZ, LiquidP and Neonka, all around 12-13 minutes).
Repeat it any time with `python tools/army_losses.py`.

## What happened

All 15 ranked games before PRs 19 and 20 were wins. Of the 19 after them, 14 were losses. That is a strong hint, not proof:
the opponents also got stronger as the bot moved from division 7 to 5.

| Game | Our army before the key fight | Where | Then |
| --- | --- | --- | --- |
| LiquidZ (Zerg) | 4,125 against 4,625 at 7:00 | in front of the 4th base, 1 battery in reach and 4 full ones elsewhere | 28 units lost in 50 s |
| LiquidP (Protoss) | 3,450 against 3,525 at 7:00 | in front of the 3rd base, 1 empty battery in reach and 3 full ones elsewhere | 18 of 19 units lost in 17 s |
| Neonka (Terran) | 1,450 against 1,200 at 5:00 | walking to meet marines 39 from the nearest base | 14 units lost by 5:47, then the army stayed at 4 to 8 units |

We were level or ahead in workers in all three when the first big fight started. The army lost the game, not the economy.

Stepping through the replays from Bulwark's own point of view, for the 198 army units lost (leaving out each game's last minute):

| Share of deaths | |
| ---: | --- |
| 96% | no charged shield battery within 7 |
| 82% | outnumbered on the spot (zerglings count as one each, so this one flatters the enemy) |
| 61% | three or fewer friends within 8 |
| 58% | died within 45 s of being made |
| 30% | were sentries |

## Causes in the code

1. **Fights were judged by total army cost.** It ignored who was actually there, unit types, and whether batteries had energy.
   Within 8 of any building, even a pylon, the bot fought no matter the odds.
2. **No shared decision.** Each unit chose for itself, so half the army kited backwards while the other half fought.
3. **Reinforcements ran in alone.** Units warped in at the front base and attacked at once.
4. **Sentries replaced the dead army.** The scouting schedule wanted 3 sentries at all times, so the first 3 units after every wipe were sentries.
5. **Batteries were spread thin.** The front base got one battery, while the ones further back never fired.

## The process now (`bot/combat.py`, `Army._defend`)

It runs only while our own bases are attacked. Attacks of ours and the idle formation work as before.
There are no batteries or cannons in the plan (Noah, 2026-12-22), so a strongpoint is a place to stand together, in front of a nexus.

1. **Judge.** About 11 times a second, compare both sides near the fight: damage per second against what is really there, times hit points
   (Lanchester's square law). 1.0 is an even fight. Enemies that stepped out of sight still count for 20 seconds.
2. **One stance for everyone.** *Fight* from 0.9 and up, and once fighting leave only below 0.5. Otherwise *fall back* to the strongpoint
   without stopping, and *hold* there. A choice stays for at least 3 seconds, so the army doesn't turn back and forth.
3. **Take a look first.** For the first 4 seconds the army gathers instead of walking out: the first units we see are rarely all of them.
4. **Gather.** New units warp in at the strongpoint. Nobody leaves until the army there is strong enough together.
5. **Save the probes** at a base the army is not holding: they mine elsewhere until it is safe.
6. **Rebuild with fighters.** At most one sentry per 6 other units, and none extra under threat. No new nexus for 20 seconds after
   we were outmatched.

RESULTS
