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

## The process we tried (`bot/combat.py`, `Army._defend`): off by default

It runs only while our own bases are attacked. Attacks of ours and the idle formation work as before.
There are no batteries or cannons in the plan (Noah, 2026-12-22), so a strongpoint is a place to stand together, in front of a nexus.

1. **Judge.** About 11 times a second, compare both sides near the fight: damage per second against what is really there, times hit points
   (Lanchester's square law). 1.0 is an even fight. Enemies that stepped out of sight still count for 20 seconds.
2. **One stance for everyone.** *Fight* from 0.9 and up, and once fighting leave only below 0.5. Otherwise *fall back* to the strongpoint
   without stopping, and *hold* there. A choice stays for at least 3 seconds, so the army doesn't turn back and forth.
3. **Take a look first.** For the first 4 seconds the army gathers instead of walking out: the first units we see are rarely all of them.
4. **Gather.** New units warp in at the strongpoint. Nobody leaves until the army there is strong enough together.
5. **Save the probes** at a base the army is not holding: they mine elsewhere until it is safe.
6. **Rebuild with fighters.** At most one sentry per 6 other units, and none extra under threat. No new nexus while the army is
   holding or falling back.

Before 4:30 an army under 14 supply skips all this and just defends: walking the first units back to the main handed over the natural.
`BULWARK_GATHER=1` switches the whole process on.

## Does it help?

**Not measurably, so it is off.** Tested on 2026-12-22 against the main version of the same afternoon.

Full games against the hardest built-in AI (CheatInsane, Timing build, 3 maps, 18 games per version, stopped at 12:00; seeds not fixed):

| | With the process | Main (PR 28) |
| --- | ---: | ---: |
| Collapsed before 12:00 | 3 | 1 |
| Average killed | 12,168 | 12,190 |
| Average lost | 8,300 | 7,155 |
| Average lost, Terran games | 12,100 | 12,995 |
| Average lost, Zerg games | 6,495 | 3,241 |

3 against 1 collapse is well within luck. The Zerg gap comes from six games each and is a hint: roaches and zerglings catch a retreating army,
so walking away gives them free hits. In the lost Zerg game 16 units turned around at 8:30 and about half were gone seven seconds later.

Restaged ladder attacks (the enemy army from a real loss, spawned at the real time; it attacks without micro):

- Neonka's marines at 4:35, an earlier version of the process against main before PRs 27 and 28: beaten in 7 of 8, main in 5 of 8, with 26% less army lost.
- The same attack against main with PRs 27 and 28: 3 of 4, main 4 of 4. Blink stalkers and the early positions fixed most of what this was for.
- The 7:00 Protoss and Zerg attacks: both versions beat them, with about the same losses.
- An early version sent the first units back to the main and collapsed in 3 of 3 rush games. The restaged fights had not shown that:
  always play full games too.

Next to try: fall back only from slower armies, and count position (ramps, a wide arc), which the fight judge ignores.

# After a lost fight (2026-12-24)

Do new units still walk in one at a time? Yes, but nearly only after a lost fight. In 9 recent ladder losses 19% of the army
value we lost was units that joined with at most 4 friends against at least 1.5 times their value. Three quarters of that
fell in the 3 minutes after a lost fight. So this looks at those minutes: 30 moments in 18 ladder games
(`tools/restage_moments.py --list`) where 35% of the army or more died within 40 seconds for little in return, with two bases and 30
probes left.

## What those three minutes cost

- On average we lost another 6,100 resources of army and killed 2,900. In 26 of 30 nearly nothing was left of the army.
- **Waiting would rarely have helped.** Had every new unit stayed away, we would have caught up with their army within 3 minutes
  in 6 of the 30 (counted from what we really built and what they really had).
- **New units trade better than theory says.** By the square law small groups should kill next to nothing. They killed 0.47 per 1 lost,
  as much as one group of three quarters of their size would in a single fight. Staying away also hands over bases and probes.
- **A fifth of the losses were Sentries.** The scouting schedule replaces them first, so they were rebuilt again and again.

Killed per 1 lost, by unit (last hit, all 63 ladder games up to 2026-12-24):

| | In wins | In losses | In the 3 minutes after a lost fight |
| --- | ---: | ---: | ---: |
| Stalker | 2.42 | 0.98 | 0.61 |
| Zealot | 0.50 | 0.28 | 0.30 |
| Sentry | 0.02 | 0.01 | 0.01 |
| Immortal | 1.67 | 0.93 | 0.84 |
| Colossus | 4.56 | 1.63 | 0.58 |

The gas of one Sentry pays for two Stalkers.

## Slow warp-ins

A pylon next to a finished nexus or gateway warps units in within 3.8 seconds, any other pylon takes 11.4. Measured in the
game: 6.96 from a nexus is fast and 7.11 is slow, 6.36 from a gateway is fast and 6.52 is slow. We placed base pylons 7 from
the nexus, so rounding decided. In 24 ladder games 36% of warp-ins before 7:00 were slow and 17% of all, mostly on Ultralove,
where 86% of those before 7:00 were.

## An army in parts

The bigger leak: our army is strong enough, but not where the fight is. In 22 ladder games (9 lost, 13 won) their main group
attacked one of our bases 20 times. In 8 of them our units near it were worth less than three quarters of that group while
all of ours together were worth more:

| | Attacks | Army in parts | Lost in the next 40 s | Killed |
| --- | ---: | ---: | ---: | ---: |
| Lost games | 14 | 4 | 19,350 | 10,750 |
| Won games | 6 | 4 | 1,575 | 5,650 |

In the won games all of ours together were 1.6 to 2.4 times theirs, so parts were enough. In the lost ones it was 1.1 to
1.8 times. The clearest case: yenniku at 9:57. 11 units at home (1,850) fought 3,225 alone while the 18 of our strike (3,150) were
42 cells away. Then the 18 came home and lost as well.

`bot/regroup.py` now compares joining in parts with meeting first. The recall below brings the strike home in time.

**Corrected on 2026-12-24.** The comparison gave every enemy group 20 resources of new units a second, a single Reaper too. "Later there are
more of them to kill" then looked like a gain of 1,064, and 12 to 23 units left a base with one Reaper in it to meet somewhere else, for 5 to 9
seconds. That was 6 of the 28 gatherings in 26 practice games. A group worth less than 1,500 now gets less help in the comparison.

## Bringing a group home: the recall of the Nexus

Measured in the 4.10 client: 50 energy, anywhere on the map, 3.57 seconds, and it takes every unit that touches a circle of 2.5.
From a clump of 30 stalkers that is 17 to 20. Which units it takes is settled at the cast, so until then they can walk and
shoot. All our nexuses share one cooldown of 130 seconds. Liquipedia lists the same cost, radius and cooldown for the live game.
In the 26 ladder fights far from home that we should have left, one cast would have taken 15.4 of 31.8 units as they stood, and 18 after one
second of moving together.

## What the changes did in tests

`tools/called_home.py` plays real ladder attacks again. 60% of our army is out as a strike that was just called home, and all of it
together is worth 1.0, 1.3 or 1.6 times the attack. 12 fights on two maps:

| | Killed per 1 lost | Attacks beaten off | Bases lost |
| --- | ---: | ---: | ---: |
| Before | 1.04 | 8 | 8 |
| With the recall | 1.46 | 8 | 5 |

Per fight that is 927 resources (standard error 236), better in 11 and worse in none. It also adds to `bot/judge.py`: 1.68 against 1.09 in 7 of
these fights.

The other four changes are on because each fixes something measured above, but the tests so far show no clear gain:

- *Meet first* acted in 1 of 6 attacks on an army at two bases: +162 per fight (standard error 575). A mistake in it was fixed
  on the evening it went live, see below.
- *No Sentries while attacked or rebuilding*: +544 of army left (standard error 705) in 14 pairs of ladder moments played on.
- *Fast warp-ins*: two pairs of short games, one the same, one worse (an attack at 4:15 cost 13 more probes).
- *New units follow an attack in groups*: only part of full games.
- 4 full games against the cheating AI with everything on: no errors, no clear difference to the version before.

Each has a switch in `bot/config.py` (REGROUP, FIGHTERS_FIRST, FAST_WARP, PACKS, RECALL). The ladder decides the rest.

One moment played on once says little: the same moment differs by up to 3,600 between two runs in which no change acted.

### Waiting for nobody

In a game against the built-in Protoss (Torches, cheating AI, early rush), 4,200 of theirs hit our third base at 6:28, and 23
of our units met at another base. They were complete at 6:42 and still stood there at 7:17, when the enemy came to them. Every
half second the fight model said that 4 more seconds were worth about 300.

It counted its own crowd as a reason to wait: units in front reach the fight up to 4 seconds before those behind them. The model took them for
small groups that die alone, and "wait and arrive together" always looked better. Units that arrive within 4 seconds of each
other now count as one group, and nobody waits longer than first said unless a tenth of the army has joined since.

The same game played three ways, at 8:00 (one game each):

| | Killed | Lost | Bases | Probes | Army supply |
| --- | ---: | ---: | ---: | ---: | ---: |
| With the mistake | 4,125 | 4,750 | 2 | 34 | 30 |
| Fixed | 5,625 | 2,425 | 3 | 45 | 60 |
| Without the rule | 5,625 | 2,425 | 3 | 45 | 60 |

The fixed rule did not act in this game, so it says that the mistake is gone, not that meeting first helps.

## An army around a cliff

Our 4th base on Ley Lines lies on a plateau with two ways up. An army below its cliff is 20 to 26 cells away in a straight
line and 36 to 47 on foot, whichever way round. When ours is sent to meet it, every unit takes its own shortest way, so some
go left and some go right.

- Test game against the built-in Terran (cheating AI, timing attack), 8:48 to 9:32: 32 of our units on one side of the cliff and 11
  to 12 on the other. All of them together were worth 6,825 against 4,100, and we lost 7,050 for 2,475.
- Ladder loss to Vesper, 14:22: 20 units on one side and 15 on the other for 40 seconds, 6,075 lost for 3,625.
- It is rare. In 22 ladder games the army came apart 71 times, 24 times with enemies near, twice around a cliff.

`bot/cliffs.py` now acts while they are close in a straight line and much further on foot. The army waits at the base they
are closest to on foot, 25 seconds at most. If they are in a base or shell it, everybody takes the same way round.

The same attack was staged on the real map, below that base, with the armies of 20 ladder attacks, ours worth 1.3 times
theirs, one run each:

| | Killed | Lost | Killed per 1 lost | Attacks beaten off | Bases lost |
| --- | ---: | ---: | ---: | ---: | ---: |
| Before | 64,175 | 37,800 | 1.70 | 16 | 3 |
| With it | 66,325 | 30,000 | 2.21 | 19 | 3 |

That is 498 per fight with a standard error of 523, better in 9 and worse in 7, so it may be luck. The 7 were played once more
with it, to look for a fault in the rule: all beaten off, no base lost. In 5 full games it acted in one and caused no errors.
`BULWARK_CLIFFS=0` turns it off, and the match tag `cliff_...` says when it acted for the first time.

### A false alarm

The first version measured from the middle of both armies. In a test game on Ultralove (8:02) 40 of our units passed a rock on
both sides. The middle lay in a dead end between them, and 7,225 of ours turned round for 4 seconds in front of 4,125. Now
80% of our main group must have the long way themselves, measured from where the units stand.

Both versions looked at 24 recorded ladder games. The first would have acted for 75 seconds in 8 of them, the new one for 33
in 4. The split against Vesper and the one in the Terran test game are still caught at the same second or 2 later.

## On the ladder: the first 13 games

On 24 December, 04:36 to 12:45 UTC, the bot played 13 ladder games with these changes: 12 won, 1 lost, no part failed. Many other
changes went live that night too, so the wins and the numbers below belong to all of them together. The same count over 22 games
from before (13 won, 9 lost):

| | 22 games before | 13 games with them | Chance of that by luck |
| --- | ---: | ---: | ---: |
| Share of our losses that walked into a fight alone | 16% | 7% | 3% |
| The same in won games only | 12% | 6% | 11% |
| New units that took the slow way in (11.4 seconds) | 17% of 1,758 | 0.1% of 920 | under 0.1% |
| Attacks on our bases met with only a part of the army | 7 of 18 | 0 of 7 | 7% |
| Killed per 1 lost, won games only | 1.81 | 1.70 | no difference |

Every moment where one of the parts acted, watched second by second:

- **Recall, 5 times in 4 games:** 5 to 16 units came home over 42 to 105 cells. Four times nobody was near the nexus yet. The fifth
  time (Voltron, 13:37) 14 units landed next to a push with siege tanks, and we killed 5,275 for 2,600.
- **Cliff, once** (LFUX, 9:19): a Terran army stood 21 cells away and 37 on foot. Ours waited 16 seconds at the base, they came round
  to us, lost 1,725 for 1,575 of ours and left. No base was lost.
- **Meeting first, once** (Minomega, 7:40, the lost game): 6 units waited 9 seconds for a seventh and went back at what looked like
  0.92 times their strength. In those seconds 6 more of theirs had joined, and we lost 1,975 for 375. That game was as good as
  lost at 7:25 already.

Nothing had to be switched off. Of the 39 units that still died alone, about 10 were Stalkers on lookout far from home, 5 of them
in one game against Zerglings (TYPHON). That is the price of seeing an attack early.

## Tried and dropped: the recall for half of the army

An army at two bases could also be brought together by the Nexus. In 37 staged attacks that saved bases (14 lost instead of 22), but we
killed 1.11 per 1 lost instead of 1.22, worse in 17 and better in 10. The change is not in the code.

## Tried and dropped: Zealots that wait for the shooters

In the 13 ladder games 7,000 of the 18,200 we lost in Zealots died in front of an army of ours that was at least 1.2 times theirs, while
most of our shooters were still out of reach. That looks like units fed in one at a time. It isn't:

- In 148 such deaths (35 games) the enemy stood still in 68% and walked away in only 18%. The closest of our shooters was usually at
  the edge of its range, the others came behind it.
- Then a Zealot only attacked what a quarter of the shooters near it could reach within 2.5 cells, and otherwise walked in front of
  them. 70 ladder fights set up again, against an enemy that leaves where it is weaker: 3.28 killed per 1 lost instead of 3.45,
  better in 20, worse in 28, 109 less per fight with a standard error of 61. Fewer Zealots died alone (4,400 instead of 7,000), but
  we lost as much as before and killed 5% less.

Zealots in front are worth the shots that would hit Stalkers. Two earlier tries came out the same way
([against Terran](against-terran.md), and 58 fights against Zerg), so don't try it a fourth time.
