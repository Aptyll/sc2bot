# Holding every early rush (2026-12-24)

Four ladder losses ended before 7:00: supavibe-random 4:41, Firo 5:44, Speedling-Flood 5:59, ReLLM 6:56. The
Speedling-Flood game was played with that day's code. No cannons or batteries (Noah's rule), so this is about
noticing, buying units, fighting together, and finishing the rush off.

## Practice opponents

`tools/rush_lab.py` plays the rushes bot against bot on the ladder maps. The built-in AI's "rush" is one attack of one
shape; these keep coming until the end.

| Rush | What it copies |
|---|---|
| `flood` | Speedling-Flood 5:59: 22 drones, then only zerglings with speed, 26 of them at 3:35 |
| `pool`, `pool8` | supavibe-random 4:41: pool at 0:17. `pool8` adds the 8 drones, the hatchery on our natural and the spine crawler |
| `roach` | ReLLM 6:56: 8 roaches and zerglings |
| `scvrax` | Firo 5:44: 3 hidden barracks, and 11 SCVs in front of the marines |
| `marines` | 4 barracks, all at home |
| `proxygate4` | 4 gateways by 1:50 about 40 steps from our natural, spends all its money |
| `proxygate`, `proxyrax` | the same with 3 gateways or barracks, too weak to prove anything (see below) |
| `hellions`, `fourgate` | standard early attacks |
| `workers` | all 12 workers attack at 0:02 |
| `workers_crafty` | the same, moved like a person's: they meet at our natural first (see "All their workers") |
| `cannons` | photon cannons in front of our natural and in our main, and nothing else |
| `cannons_expand` | five photon cannons at our natural from 1:10 on, a second base behind them, then immortals |
| `cannons_inside` | three cannons in the far corner of our main behind pylons, two probes that keep ours busy, then a normal game |
| `pylon_block` | a normal game with a pylon on the spot of our second nexus at 1:00 |
| `banelings`, `banelings12` | 8 banelings with 26 zerglings at 3:45, or 5 with 14 at 2:45 after a pool at 0:18 |
| `voidrays`, `oracles`, `immortals` | hidden stargates (with zealots) or a hidden robotics facility next to our natural |
| `reapers`, `adepts`, `battlecruisers` | 3 barracks of reapers, adepts with glaives, a battlecruiser that jumps into our main at 5:00 |
| `staged_banelings` | a drill: 4 banelings appear next to a mineral line every 20 s |

**A practice rush can be fake.** `proxygate` had 1,700 minerals unspent at 6:30, `proxyrax` never had more than 6
marines, and on Torches both found no place to build for minutes. We "held" all of them. `proxygate4`, which spends its
money, then beat the same version on 2 of 3 maps. Later `proxygate4` broke too: a change for `scvrax` sent its first pylon
home, so it never placed a gateway, and six games counted as held, the first check of the live version among them. A
baneling rush whose program had crashed was "held" three times. The tool now says NO ATTACK when the opponent never came,
CRASHED when its program stopped, and how much money it left unspent. The RUSHER lines in the log show the rest: did they
attack, and with how much?

`--bonus 0.4` gives the attacker 0.4 free units for every one it makes. A person plays these attacks better than our copies.

"Held" means that at 6:30 we have a nexus, 20 or more probes, and at least 0.7 times their army.

## What was wrong

1. **We didn't notice that we were weaker.** The alarm compared what the armies cost. 21 zerglings (525) cost less than
   2 stalkers and 2 sentries (650) and beat them easily. So the bot saved 400 for a third nexus and bought Blink in the
   middle of the attack.
2. **We fought in pieces.** Each stalker stepped back from the nearest zergling on its own. Probes were called to fight
   and sent back within a second or two.
3. **The first gateway stood idle** from 1:25 to 2:11, and after a proxy was read at 1:40 the money went into two pylons,
   two gateways and warpgate until 2:28.
4. **Two warpgates made the same missing sentry**, because units ordered in the same step were not counted.
5. **We never cleaned up.** After holding, 2,400 worth of army stood at home for three minutes next to a hatchery on our
   natural, with 26 probes on one base.
6. **Probes went for buildings.** Against cannons, 4 probes per enemy building left the minerals, up to all but 4 of
   them. The first unit came at 6:15.
7. **A lone enemy worker was ignored.** After a worker rush that we had beaten 11 to 6, the last enemy probe stayed in
   our mineral line and killed one of ours every ten seconds for five minutes.

## What changed

- **Strength, not cost** (`bot/rush.py`, `RushDefense.look`). Before 6:30 our army is compared with the enemy fighters
  seen in the last 40 s, by damage and hit points. Below 1.5 against those on our half of the map we are "weaker": no
  nexus, Blink, lookouts or mineral line guard, and gateways turn into warpgates one at a time. An army that stays at
  home only counts when the scouting has read an early attack. The first version counted it always, and one stalker at
  its own natural at 2:48 cost us 16 probes in a normal game.
- **Units first.** While a rush is read before 4:00, a unit for an idle gateway comes before any building, warpgate or
  probe. Once our army is twice what we saw, the normal economy goes on.
- **Zealots against many zerglings**, no sentries: 70% zealots, 30% stalkers. With roaches among them (a quarter of what we
  know of their army) the other way round, see [against-zerg.md](against-zerg.md).
- **One group.** Against zerglings and zealots that are a match for us, units and the fewest probes that win the fight
  gather in the mineral line and strike together. If even most probes don't win it, the probes keep mining and everyone
  fights in the mineral line once the attackers are in it.
- **Marines behind SCVs are not a melee rush.** Workers count neither way when we decide whether to fight in the mineral
  line. In a first version our units stood there and were shot.
- **No new buildings next to enemy fighters**, and no pylons or gateways at a natural under attack. The builder died there
  again and again, and six pylons in a row were lost. An unfinished building that is about to die is cancelled: 300 back
  for a nexus.
- **A few probes for small jobs**, at most 10 and never so many that fewer than 12 mine: 2 on an enemy builder, 4 on each
  unfinished cannon or bunker and on a pylon that no finished cannon covers. An enemy worker that hits our probes gets 3.
- **Less gas.** While a rush is read before 5:00, one probe per geyser is enough above 150 gas.
- **An early pool can be over early.** Some send a few zerglings and build a second base behind them. We sat on one base with
  nine zealots until 4:07 and never caught up. From 2:30 on, once our first units are twice as strong as every zergling seen
  and not killed, the read ends. In the practice copy (`zerg_lab.py`, `pool_macro`) the second base starts at 2:53 to 3:27 and
  we have 45 probes instead of 40 at 6:40, with the same army. `pool`, `pool8` and `flood` on two maps each: 6 of 6 held with 2
  or 3 probes lost. `BULWARK_POOL_OVER=0` switches it off.
- **Sooner when their zerglings stay at home.** In 3 of 21 ladder games against Zerg the opponent opened like that and never came
  early. Our second base still stood at 3:12 to 3:40 instead of 1:15, and we had 43 or 44 probes at 6:00 instead of 60. In one of them our
  scout had seen the queen, all six zerglings in their main and the start of the second hatchery by 2:17. That is enough now, from
  2:05 on with two of our units out: at most eight zerglings, no more than two of them on our half (`stays_home`,
  `BULWARK_POOL_AT_HOME`). The copy of that game (`zerg_lab.py`, `pool_home`) on three maps, before and now. On Magannatha the
  scout saw only three zerglings, and an older rule ended the read:

  | | Magannatha | Persephone | Torches |
  | --- | --- | --- | --- |
  | Second base | 3:28, now 2:26 | 3:26, now 2:51 | 3:23, now 2:40 |
  | Probes at 6:00 | 40, now 49 | 41, now 51 | 40, now 48 |
  | Army at 4:30 | 1,775, now 1,172 | 1,850, now 1,150 | 1,750, now 1,125 |
  | Army at 6:00 | 2,791, now 2,800 | 2,725, now 2,550 | 2,580, now 2,525 |
  | Army at 7:00 | 3,825, now 4,000 | 4,049, now 4,250 | 4,105, now 4,202 |

  The price is a smaller army from 3:30 to 5:00: six or seven units instead of nine or ten at 4:00.
- **Clean up.** When we are 2.2 times as strong as what stands there, the whole army kills their buildings on our side of
  the map: what shoots first, then pylons, production, a hatchery on our natural. The group stays there while units at home
  and up to 8 probes can handle a raid, and it fights those it meets on its way. Each gateway counts as one more zealot that
  comes out alone. Counted as if all came at once, 9 to 12 units turned around in front of 3 zealots 3 to 6 times a game.
  Stalkers shoot at the pylon while zealots are still coming, because without it no gateway makes another one.
- **Their gateways first, then their base.** The early attack (`Strike._ahead_early`, from 5:00 on) once left with 8 of 9
  units while four gateways stood next to our natural, and 7 probes died. It now waits until nothing of theirs stands on
  our side of the map.
- **Nobody walks off alone.** No lookouts and no guards while a rush goes on (four of eight units stood somewhere on the
  map), and everyone gathers out of reach of finished cannons.

Later the same night, from the rushes we had never faced:

- **Probes run from banelings** (`bot/dodge.py`, `BULWARK_DODGE_BANELINGS=0` switches it off). They kept mining until three
  banelings were there and 13 of 43 died within a second. A probe is faster than a baneling without its upgrade. Each looks
  three cells ahead in 16 directions and takes the one furthest from them. With 3 or more banelings around, the probes don't
  gather to fight either.
- **Gas for stalkers when flyers come** (`BULWARK_RUSH_AIR_GAS=0`). A hidden stargate was read at 2:40, the probes left the gas
  as in any rush, and at 4:15 we had five stalkers and six zealots. Zealots don't shoot up.
- **The second base first once the rush is beaten** (`BULWARK_SECOND_BASE_FIRST=0`). After a lost fight no nexus is bought for
  up to 90 s. After an early pool with banelings we were twice as strong from 3:30 on, and 21 probes waited on one base until
  4:42 to 5:07. While we never had two bases and our army beats what is left of theirs with ease, that rule no longer counts.
- **Full gas on one base from 20 probes on** (`BULWARK_RUSH_FULL_GAS=0`). A rush read left one probe on one geyser for three minutes.
  Zealots cost no gas, but after the first five everything else does: up to four gateways waited for a stalker's 50 gas with 200 to
  350 minerals in the bank. 16 probes on one base's minerals earn as much as 21 (1,090 and 1,120 a minute in the same rush), and the other
  six bring 270 more gas. It starts once the Cybernetics Core is 60% done, with two geysers.
- **A beaten rush is over** (`RushDefense.beaten`, `BULWARK_RUSH_BEATEN=0`). An early pool or a proxy stays in the scouting's read for
  minutes, and as long as it does every chrono boost goes to the gateways and one nexus makes a probe every 12 seconds. It now ends when an
  attack was here, nobody has been at our bases for 10 seconds, nothing of theirs stands on our side of the map, and our army is
  2.5 times as strong as everybody we ever saw and didn't kill. Not after a zergling flood, which comes again and again.
- **Enemies we only remember are measured by their place.** Before a probe joins a fight it checks whether the next shots would
  kill it, also against zerglings that just stepped out of sight. For those python-sc2 gave the distance of some other unit
  (30 instead of 13), or an error that ended the army's step and switched its fight choices off for the rest of the game
  (`play_safe`). A check in eight later games, two of them normal ones to 12:00, found no other place in the bot that does this.

## Results

One game per map, until 6:30. "Lost" is probes.

| Rush | Before (9a96566, b06e0ed) | Now, with the scouting of early-scouting.md |
|---|---|---|
| Zergling flood | held 0 of 7 | held 7 of 7; the last version held 3 of 3, lost 2 to 3 |
| 4 hidden gateways | not played | held 7 of 7 twice, lost 0 to 4 and 0; the version that went live 3 of 3, lost 0, 1, 0; with the new clean-up 9 of 9, lost 0 in five games and 2, 2, 6, 7 in the others |
| 3 hidden gateways | held 0 of 4; on Torches it never attacked | held 6 of 6, lost 0 to 15 (*) |
| Firo's hidden barracks and SCVs, his own map | lost 8, 36, 35, 29 | lost 1, 1, 1, two bases and 12 stalkers at 6:30 |
| The same on other maps (`scvrax`) | not played | held 7 of 7, lost 1 in six games and 6 in the other; 10 of 11 in early-scouting.md |
| Cannons | held 0 of 3 | held 3 of 3, lost 0, 5, 11 (*) |
| 12 workers at 0:02 | held 1 of 3 | held 3 of 3, lost 6, 6, 7 (*) |
| Pool, roaches, marines at home | held 7 of 7 each, lost 1 to 26 | held 7 of 7 each, lost 0 or 1 (*) |
| `pool8` | held 1 of 3 (loss study) | held 7 of 7, lost 2.1 on average (early-scouting.md) |
| Hellions, 4 gateways at home | held 7 of 7 each | not repeated |

(*) an earlier version of the rush defense, without the new scouting.

**The price in a normal game** (built-in AI, same seed, 5:00): against Protoss nothing (50 probes against 49, same army,
same income). Against Terran 10 probes fewer and 8 army supply more, because a one-base read makes us careful.

**Finishing hidden gateways off** (`proxygate4`; Magannatha, Persephone, Torches; before and after the new clean-up): sent
back 3, 6, 5 times and then 2, 2, 1 times. Gateways left at 6:30: 4, 4, 4 and then 0, 4, 1. Probes, army and income at 6:30
are the same, so this ends the rush sooner on two maps of three and gains nothing before 6:30.

**The economy after a rush** (12-24, 12:20 UTC). One game each at 6:30, probes and our army against theirs, before and with the two rules
"full gas on one base" and "a beaten rush is over":

| Rush | Torches before | Torches now | Ultralove before | Ultralove now |
|---|---|---|---|---|
| `banelings12` | 35, 2,244 : 600 | 39, 3,074 : 0 | 40, 2,570 : 525 | 42, 2,940 : 0 |
| `pool` | 40, 2,192 : 175 | 42, 2,754 : 0 | 39, 2,410 : 225 | 39, 2,565 : 0 |
| `pool8` | 36, 2,033 : 50 | 30 at 6:18 (won), 2,527 : 0 | 33, 2,241 : 0 | 32, 2,361 : 0 |
| `proxygate4` | 38, 2,340 : 0 | 40, 2,500 : 0 | 38, 2,280 : 0 | 40, 2,500 : 0 |
| `scvrax` | 38, 2,213 : 50 | 40 at 6:21 (won), 3,197 : 0 | 37, 2,115 : 0 | 40 at 6:14 (won), 3,093 : 0 |
| `flood` | 50, 2,999 : 350 | 50, 2,936 : 150 | | |

All held with 0 to 6 probes lost, and nothing is worse but the probes after `pool8`, where the second base was ordered twice. The army is
the bigger part of the gain. A normal game has about 60 probes at 6:30: the rest is the second base, which starts at 3:40 to 4:50 while the
fight goes on.

### Rushes we had never faced

One game each, until 6:30. "Before" is 19f3a7c, "now" has the three changes above.

| Rush | Before | Now |
|---|---|---|
| Banelings behind a second base | held 2 of 2, lost 16 and 2 | held 1 of 1, lost 4 |
| Banelings after a pool at 0:18 | held, lost 2, second base started at 5:07 | held 2 of 2, lost 3 and 2, started at 3:44 |
| 4 banelings every 20 s, twelve times | lost 34 probes and the game | lost 7 |
| Hidden oracles | held, lost 8 | held, lost 2 |
| Hidden void rays | held, lost 1 | held, lost 0; with zealots from 3 gateways added held 2 of 2, lost 1 and 1 |
| Hidden immortals | not played | held, lost 1 |
| Adepts with glaives | not played | held, lost 12 while the army was out attacking |
| Reapers from 3 barracks | not played | held, lost 8 |
| Battlecruiser that jumps into the main | not played | held 2 of 2, lost 1 and 1 |

These copies are softer than a person: oracles, reapers, immortals and battlecruisers leave 1,000 to 3,000 minerals unspent.

**With 40% free units for the attacker** (596a255): held 9 of 9 other rushes, lost 0 to 6 probes. Played were roaches and 4
gateways at home on two maps each, `pool8`, marines, hidden gateways, `scvrax` and hellions.

### A zergling flood 40% bigger than the ladder's

37 to 44 zerglings at 3:50. The ladder's floods had 22 to 32. The live version held 5 of 8 games: Pylon 1 of 2, Torches 1 of 3,
Magannatha, Persephone and Incorporeal 1 of 1. Nine attempts to do better, one game each on Pylon, Torches and Magannatha:

| Tried | Held |
|---|---|
| Zealots hold a line across the natural's opening, a probe watches their way, only as many probes come as it takes | 1 of 3, 0 of 3, 1 of 3 |
| The same with at most 16 probes | 2 of 3 |
| And money kept for zealots: no pylon, geyser or fourth gateway before the next round is paid | 2 of 3 |
| That without the line, and that with fewer probes | 2 of 3 and 0 of 3 |
| Line, money and sentries from the gas that lies unused (300 to 400) | 3 of 5 |
| Only the sentries | 1 of 3 |

**None is better than what we have, so all of it was dropped.** The first 26 zerglings arrive at 3:46 to 3:49. The flood is read
between 3:00 and 3:33, and until 3:41 only two gateways work, so whatever we change then, they meet two or three zealots, two
stalkers and a sentry. In two held games that wave was dead by 4:10. In a lost one it took until 4:40, up to 16 probes fought all that
time, and there was no money for the units against the next waves. So we think only units that are there earlier would change it.

Two things measured on the way, in staged fights in the opening (Torches, Pylon, Persephone):

- Zealots that hold their place side by side don't stop zerglings that only want to get past them, not even four.
- 40 zerglings against about 800 minerals, no probes: 5 zealots with 6 sentries behind them killed all on every map and kept 5 or 6
  sentries. Zerglings left with 8 zealots: 11 to 14, with 4 zealots and 4 adepts: 9 to 16, with 4 zealots and 3 stalkers: 18 to 23.

### Shutting the entrance (12-24, `bot/gate.py`)

What did help is what good players do. As soon as the flood is read, two or three pylons go into the entrance of our natural beside the
gateway and pylon that stand there anyway. One cell stays open, or none. In a gap that small **one Force Field is enough**, and each
new sentry has the energy for one, costs only 50 minerals, and takes the gas that lies unused in a flood (300 to 400).

One game per map, 40% more zerglings than on the ladder (26 at our natural at 3:46, 76 made by 4:09):

| | Held | Probes lost |
|---|---|---|
| Entrance open, as before | 5 of 8 | up to all |
| Read at 7 zerglings instead of 9, entrance open | 6 of 11 | up to all |
| Two or three cells open, two zealots in the gap | 6 of 16 | up to all |
| **One cell or none open, and Force Fields** | **7 of 7** | **1 or 2** |

The second and third row are a little too low: a logging line of the test, not of the bot, raised an error once a second in those games
and switched the bot's fight choices off.

In the last row we had 47 to 54 probes at 6:30 and an army worth 2,450 to 3,050 against 525 to 800. Ultralove is among them, where all
seven games with the versions in the second and third row were lost, and there the flood was only read at 3:29.

How it plays:

- `plan_gate()` tries the places for the pylons on the map grid before the game starts (0.3 to 1.2 s, only against Zerg and Random). First
  one or two pylons that leave one way of 2 to 3 cells, then one more that leaves 0 or 1. All 11 stored maps but World of Sleepers
  have such a place, from both corners. A pylon blocks from the moment it is placed, and a flood read at 3:28 is still early enough.
- Up to four sentries, no hallucinations until the flood is over. A field goes up when three zerglings are within 4 cells of the gap,
  the next one 0.4 s before it ends. On Ultralove seven in a row kept about 20 zerglings outside from 3:46 to 4:56, while everybody
  shot over the pylons. By then we had 16 units instead of 6.
- Without energy a zealot stands in the gap on hold position, or a stalker if no zealot gets there in time. It lasts about 9 s
  against 25 zerglings. Before it falls 14 probes come and stand behind it.
- The flood is over 12 s after the last zergling was there: stalkers shoot down the pylon in the gap (4 of them take 7 s). The other
  pylons go after 6:30, once we have 24 supply and 500 minerals to spare. Through the two cells they leave every unit of ours
  gets out, about two in a second (measured with immortals, archons and colossi on five maps).
- It opens sooner when somebody of ours has to get out (`BULWARK_GATE_LET_OUT`). With a base of ours outside, it goes as soon as we beat
  what we know of twice over, also while the scouting still reads a flood, and it is not shut in the first place. When our first attack
  is due, the way out comes first. Before, nobody opened it while an attack was out, because the attack takes every unit that has no
  other job: now twelve probes do it if no unit is near. While it is shut no new probes are sent to a base outside. All this came
  from one practice game in which 20 probes stood behind it for two and a half minutes (`research/human-zergs.md`).

What did not help, or was wrong:

- Two zealots in a gap of two cells kill 15 zerglings in 10 s, then the others run in.
- Zerglings slip through where two buildings, or a building and a cliff, touch only at a corner. Stalkers don't. The first plans had
  such holes on Pylon and Ley Lines.
- Units with an attack order that find no way in don't touch the wall. They run to the closest place behind some cliff and stand there: on
  five maps the practice Zerg did nothing until 5:15 or later. `tools/rush_lab.py` now goes for the pylons, like a human would, and
  the games above are played that way.
- When the flood is read does not decide: four floods read at 3:00 were lost, two read at 3:30 were held. So the lower bar (7
  zerglings by 3:07) gives us time for the pylons, but on its own it changed nothing (6 of 11 held).
- The probes in a bunch beside our units (`bot/probe_fight.py`), which works against raids: 5 of 9 and 3 of 7 held.

## Force Fields in the open natural: looked at, not built

The idea: close the way into our natural behind the first few attackers. Measured in the 4.10 client:

- A field costs 50 energy, shows up 2 to 4 frames after the order and stays 11 s. It blocks 1.45 around its middle.
- The way into our natural is 3.8 to 4.8 wide on all seven maps. **One field never closes it:** 16 zerglings were inside after
  2.5 to 3.5 s. Two closed it on Incorporeal, but on Persephone zerglings and marines still slipped past the edge of the cliff.
- In 65 ladder games two fields were possible in 16 of 160 attacks on our bases. Only 4 of those came with at least half
  short-ranged units, which is where a wall of fields helps.
- Two fields use up the energy for one Guardian Shield or a hallucinated scout and more.

So the bot would almost never use them there. In an entrance closed down to one or two cells they decide the fight (see "Shutting the
entrance"). One thing found on the way: on Pylon our own pylon and gateway touch only at a corner, and zealots, marines and
zerglings walk through between them.

## All their workers

Sending all 12 workers at the start is an old way to beat a computer opponent. The practice rush `workers` does it badly: they arrive one by
one and hit whatever is closest. A person lets them meet at our natural, walks them through each other onto one of our mineral patches, hits the
weakest probe in reach with all of them, and walks hurt ones home through the crowd. That is `workers_crafty` now.

The bot held that too, in every game, but it was closer than it looked: 15 probes against 12 workers, and in one game 6 probes were left at 1:15.
Each probe went for the enemy next to it, and those that had just hit stood where they were hit next. Against zerglings our probes already
bunch up on one mineral patch, hit the weakest one in reach and step back while the weapon cools down (research/probe-safety.md). They do that
against a worker rush now (`BULWARK_BUNCH_WORKERS=0` switches it off). The same six openings (12-24), all 12 attackers dead each time (once 9 of
12, the rest walked home):

| Map, race | Probes lost before | Bunched up |
|---|---|---|
| Torches, Terran | 10 | 6 |
| Pylon, Zerg | 7 | 4 |
| Torches, Protoss | 6 | 3 |
| Persephone, Terran | 5 | 2 |
| Ley Lines, Terran | 4 | 3 |
| Magannatha, Terran | 3 | 2 |
| `workers_crafty` on Torches and Persephone | 7, 5 | 4, 2 |

Only while 5 or more of them attack, and nobody else does: the last ones are chased, and SCVs in front of marines are met as before.

## Something on the spot of our second nexus

A good player who scouts with a worker puts a pylon there for 100 minerals, or an engineering bay, or starts a hatchery and takes most of the
money back later, or just leaves the worker standing there. No nexus can be placed then. The bot had no answer: units tear such a
building down only once they are 14 supply, a pylon there was read as a proxy, which forbids the second base, and against the worker it
sent one probe after the other to build. No ladder opponent has done it so far.

`bot/unblock.py` sends probes at once. Practice games on Pylon (12-24), one each, at 6:00:

| On the spot from 0:50 | Our nexus, before and now | Probes | Army | Minerals and gas mined |
|---|---|---|---|---|
| nothing | 1:14 | 61 | 2,925 | 11,024 |
| pylon | 3:41, now 1:37 | 42, now 57 | 1,675, now 2,300 | 7,957, now 9,716 |
| hatchery | 3:52, now 2:03 | 36, now 53 | 2,502, now 2,665 | 7,731, now 9,285 |
| SCV that stands there | after 3:00, now 1:24 | 43, now 60 | 1,950, now 2,707 | 8,583, now 10,830 |
| engineering bay (Persephone) | not measured before, now 1:44 | now 51 | now 2,125 | now 9,522 |

- How many probes: each of them doesn't mine for 16 seconds on the way there and back plus the fight, and every second without the nexus costs
  about as much as ten probes mine. That gives 8 for a finished pylon (12 seconds) and 10 to 12 for an engineering bay (20 to 25 seconds).
- The nexus comes before the Cybernetics Core then. With the core first the 400 minerals took another 30 seconds.
- The creep of a dead hatchery keeps the spot closed for 12 to 25 seconds more.
- The game finds no way to a spot with a building on it that we haven't seen, so the probe with the nexus set out for the base after that. The
  second nexus goes to our natural by name now.
- Two more tricks were no problem: both geysers in our main taken (58 probes at 6:00) and a probe that attacks ours from 0:45 on (60).

## A cannon rush at our natural

The old practice rush `cannons` never spent its money, so it counted as held. A cannon rush by somebody who expands behind it
(`cannons_expand`) showed what was missing. Our scout saw the forge and no gateway at 0:58, and nobody looked at our own natural. The
first pylon stood there since 0:57, five cannons by 2:00. "Their main is too empty" held our second nexus until 3:30, after that the
cannons did. One game each, at 6:30:

| | Our second nexus | Our probes | Our army against theirs |
|---|---|---|---|
| before (`c991610`): Persephone, Torches, Ley Lines | 5:08 to 5:50 | 29, 29, 32 | 1,700 : 2,325, 2,285 : 2,150, 2,094 : 1,625 |
| now (`bot/cannon_watch.py`) | 2:34, 2:28, 2:55 | 49, 50, 48 | 3,000 : 1,975, 2,955 : 1,800, 2,650 : 1,075 |
| the same with the nexus before the Cybernetics Core | 1:38, 1:48, 1:49 | 24, 24, 56 | 1,910 : 2,550, 1,950 : 1,600, 3,175 : 1,800 |

They had 32 to 37 probes at 6:30 in all of them. Now no cannon is finished and no probe dies.

- **Go before the first cannon is placed.** A cannon starts with 30 of its 300 hit points and gains 9 a second. Eight probes kill a
  fresh one in 2 seconds, a half finished one in 8, a finished pylon in 14. So eight walk down as soon as we see the first pylon.
- **Once.** A pylon shoots at nobody. The first version sent ten probes to every new one and had mined 1,765 less by 5:00. After the
  first time they go only for cannons, for a pylon on the spot of our nexus, or for one that they finish within 15 seconds.
- **Six at least, and who is there stays.** Four probes do hardly more damage than a cannon grows. A team that shrank from eight to
  four when the first cannon was placed left three of them finished.
- **Units do the pylons.** The first zealot comes while the core warps in.
- **Core and zealot before the nexus.** With the nexus first (last row) nobody was there for the second round of cannons. On two of
  three maps five were finished around it, and in one game 18 probes that were sent to mine there died. Now nobody mines within reach
  of a finished cannon.
- **One owner for every building.** For one version both this module and `bot/unblock.py` sent probes to the cannons on the spot of our
  nexus, 20 in all, and nobody mined for a minute. In a cannon rush `unblock` only chases a worker that is in the way of a nexus that
  we can pay for.
- The game shows whether an enemy's cannon has power (`is_powered`), so a cannon whose pylon is dead is left standing.
- False alarms: none of 22 Protoss opponents on the ladder had a forge before 2:23, or a building beside us before 5:00.
- Not tried on us so far: a rush that goes on with shield batteries and void rays.

### Cannons in our main, and two probes that keep ours busy

sharkbot (test match 5231594, lost at 17:59) did both. One probe placed a pylon in the far corner of our main at 1:19 and the first
cannon at 1:41, with a pylon on either side. Two more bit our probes at the natural and ran away over the minerals whenever ours came.

- **Three enemy workers near our buildings counted as an attack**, wherever they stood: the two at the natural and the builder in the
  main. "Everyone fights at the natural", so all probes went there, at 1:33 and again at 1:54, when the first cannon had 45 of its 300
  hit points left. It was finished, and the third one killed our only Cybernetics Core at 2:50. Later we lost 3,300 of army to the
  cannons, a gateway and a robotics facility in our own main, a few units at a time.
- Now workers are an attack when three of them stand together, five in a cannon rush. The cannons come first, and one of ours goes for
  each that bites.
- Practice rush `cannons_inside` in `tools/rush_lab.py`. One game each, at 6:00:

  | | Our probes | Lost | Our army against theirs |
  |---|---|---|---|
  | before (`e1bd427`): Persephone, Ultralove, Torches | dead at 4:20, 21, 49 | all, 26, 1 | 0 : 750, 146 : 1,975, 2,602 : 725 |
  | now | 45, 49, 41 | 2, 2, 7 | 1,938 : 475, 1,975 : 725, 1,625 : 475 |

  Ultralove was lost by 8:00 before. Now no cannon was finished in six games on four maps, and 2 to 7 probes died.
- **The one who places them.** He sat between his own pylons where no probe reached him, and placed 9 to 14 cannons in two minutes. All
  of them died, but six to ten of our probes did nothing else in that time. Units that shoot now take him first: his
  last cannon was placed at 2:54 and 3:20 on two maps instead of 3:23 and 3:45.
- **No pylon in reach of a finished cannon**: three in a row went up at the same place and were shot by the same cannon.

### When the cannons in our main do get finished (`bot/cannon_nest.py`)

The same practice rush, but our probes were told to leave the cannons alone, so three stood in a corner of our main by 3:20, with a
Gateway and a Robotics Facility behind them. One game per map, up to 10:00:

| | Torches | Persephone | Ultralove |
|---|---|---|---|
| Before | lost at 4:14, 36 probes dead | lost at 8:22, 51 dead | lost at 8:01, 56 dead |
| Now | 56 probes, 6 dead, army 3,236 against 150 | 60 probes, 10 dead, 3,670 against 0 | 64 probes, 10 dead, 5,709 against 0 |

What went wrong before: probes went on mining and taking gas where a cannon reaches them, one died every five seconds. Others attacked
the one Zealot that stood beside the cannons. Units went in one by one, and no second nexus was begun because a cannon was near.

- **Nobody works in their reach.** The mineral fields and geysers there are left alone, the others of the same base are not. When they
  reach every field, the probes mine at the place of our next base.
- **What stands in their reach is no attack.** The army waits between the cannons and our nexus, one step out of reach, shoots who is in
  range from there and fights who comes out.
- **Then everybody at once**, when we beat their units and all cannons together (1.4 times their strength), and not while somebody
  attacks us elsewhere. In there they shoot his units first, then one building after the other.
- **Zealots count for what they do.** They have to walk up to each cannon, and only about four find room beside one. Counted like
  Stalkers, eight Zealots looked strong enough for three cannons, killed one, and all of them died.
- **A cannon that falls in a moment is finished.** Three Stalkers without a scratch walked away from one with 7 hit points.
- **A lost Cybernetics Core is built again at once**, wherever there is power and nobody shoots, also at our second base. In one lost
  game the cannons killed it at 3:48 and the next one came at 5:34, because every tidy place was too close to an enemy: 600 gas lay
  there, and we had only Zealots.

Not solved: a cannon that reaches the nexus itself takes 90 s to kill it, and five units are not there before (Torches: main nexus lost at
4:33, the game went on from the second base).

## One Bunker beside our natural

BenBotBC, one of the ten best bots of the ladder, beat us in a test match (5231591, 12-24). An SCV of his waited beside our natural
from 1:10 and began a Bunker there at 1:21, six seconds after our nexus. Nobody saw it. At 1:36 the bot read "their main is too empty"
(one Barracks, no gas, no second base) as hidden barracks and cancelled the nexus. The next one stood at 5:42 instead of 2:26.

A practice Terran that does the same (`tools/rush_lab.py --rushes bunker`) kept the live version on one base until after 4:15 in three
of three games, with one Marine. Same maps, one game each, at 5:30:

| | Probes | Army | Collected |
|---|---|---|---|
| Before | 28, 28, 27 | 1,772, 1,873, 2,291 | 6,633, 6,550, 6,565 |
| Now (`bot/bunker_watch.py`) | 44, 46, 42 | 2,500, 2,375, 2,748 | 8,755, 9,010, 8,501 |

- **It is no hidden army.** A Bunker beside us and a barracks at their home: that is where the money went. The nexus stays.
- **Somebody looks.** The probe that placed the nexus stays while an SCV waits there, or while a Terran's main looks empty at that
  time, until 1:50 at the latest. It saw the Bunker in the second it was begun.
- **The builder, not the Bunker.** Four probes kill the SCV, then what stands of the Bunker. It was gone 16 to 20 s after it was begun
  each time, for no or one probe. A Bunker under construction gains more hit points than four probes take from it.
- **A finished one** is killed by the first four units instead of the first seven. That did not come up in these games.
- Two Barracks and three attempts by 2:41 (`--rushes bunkers`, three maps): one Bunker was finished, at 3:09 on Ultralove, and dead at 3:33.
  38 to 40 probes and two bases at 5:00, one probe lost in each.

Not tried: an SCV that fights back, or several at once. None of 22 recorded games of human Terrans had an early Bunker beside the
Protoss' second base, five of them had hidden production.

## Enemy buildings beside ours after 8:00

`rush.clear_out` tears down what they build on our side, but only until 8:00. Enemy buildings put on the map in a test game (Pylon,
main of 10:17 UTC, our attacks switched off), seconds until each one fell:

| Building, when | Before | With the squad of stalkers (`bot/spies.py`) |
|---|---|---|
| Pylon at the road to our bases, 6:40 | 14 | 6 |
| Three cannons and a pylon at the road, 8:00 | 2 to 10 | 2 to 10 |
| **Pylon in a corner of our main, 9:20** | **never** | **26** |
| **Enemy nexus on the spot of our next base, 6:40** | **never** | 110 (29 after 8:00) |
| Pylon and three gateways far down the road, 8:20 | 10 to 48 | 24 to 47 |
| Three spine crawlers, sensor tower, missile turret at the road | 2 to 11 | |
| Two creep tumors at our next base, 8:00 | never (invisible without an observer) | |

From 8:00 on five stalkers go for a building that stands within 12 of one of ours, ten for a base that is closer to ours than to any
of theirs, while nobody attacks. The other rows are the old rules, and differ by chance. Cannons, bunkers, spine crawlers and guarded buildings are left to the whole army.
Nobody looks into the dark corners of our main: a pylon there is only found when something of ours passes by.
Script: `proxy_lab.py` in the project files.

## Left open

- These are practice bots written by us. The first three ladder games with the rush defence (Slenderina, TYPHON, BigCheese, all
  won) had no real attack before 6:00.
- The entrance is only shut against a flood of zerglings. Roaches, an early pool and hidden gateways meet it open.
- Banelings among the zerglings: the gate is given up then (`RUSH_BANELINGS`), and nobody has tried it.
- The gap between pylon and gateway on Pylon stays open in every other game.
- One game per map and rush. Same seed does not fix the starting corner in these two-client games.
- The rows with (*) were not repeated after the last changes.
- Adepts and reapers still kill 8 to 12 probes. They walk past our army into the mineral lines.
- Persephone, hidden gateways: held, but the first group of 7 is worn down at the gateways and all four stand at 6:30.
  (Firo's rush there, once held on one base with 28 probes, now ends with two bases and 39 probes.)
- A zealot before the core (`BULWARK_FIRST_ZEALOT=1`) costs 5 probes at 5:00 and none of the rushes needed it.
