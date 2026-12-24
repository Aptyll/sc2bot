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
| `cannons` | photon cannons in front of our natural and in our main |

**A practice rush can be fake.** `proxygate` had 1,700 minerals unspent at 6:30, `proxyrax` never had more than 6
marines, and on Torches both found no place to build for minutes. We "held" all of them. `proxygate4`, which spends its
money, then beat the same version on 2 of 3 maps. Later `proxygate4` broke too: a change for `scvrax` sent its first pylon
home, so it never placed a gateway, and six games counted as held, the first check of the live version among them. The
tool now says NO ATTACK when the opponent never came, and how much money it left unspent. The RUSHER lines in the log show
the rest: did they attack, and with how much?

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

## Left open

- These are practice bots written by us. No game against a real rushing opponent has been played with this version yet.
- One game per map and rush. Same seed does not fix the starting corner in these two-client games.
- The rows with (*) were not repeated after the last changes.
- Persephone, hidden gateways: held, but the first group of 7 is worn down at the gateways and all four stand at 6:30.
  (Firo's rush there, once held on one base with 28 probes, now ends with two bases and 39 probes.)
- A zealot before the core (`BULWARK_FIRST_ZEALOT=1`) costs 5 probes at 5:00 and none of the rushes needed it.
