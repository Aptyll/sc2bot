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
| `marines` | Firo 5:44: 4 barracks, all at home |
| `proxygate`, `proxyrax` | gateways or barracks about 40 steps from our natural |
| `hellions`, `fourgate` | standard early attacks |
| `workers` | all 12 workers attack at 0:02 |
| `cannons` | photon cannons in front of our natural and in our main |

`marines` turned out to be too easy. A closer copy of Firo's rush (3 hidden barracks, and SCVs in front of the marines)
was rebuilt from the replay by one of the loss studies; it only runs on Incorporeal.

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

- **Strength, not cost** (`bot/rush.py`, `RushDefense.look`). Before 6:30 our army is compared with all enemy fighters
  seen in the last 40 s, by damage and hit points. Below 1.2 we are "weaker": no nexus, Blink, lookouts or mineral line
  guard, and gateways turn into warpgates one at a time.
- **Units first.** While a rush is read before 4:00, a unit for an idle gateway comes before any building, warpgate or
  probe. Once our army is twice what we saw, the normal economy goes on.
- **Zealots against many zerglings**, no sentries: 70% zealots, 30% stalkers.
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
- **Clean up.** When we are 1.6 times as strong as everything seen lately, the whole army kills their buildings on our
  side of the map: what shoots first, then pylons, production, a hatchery on our natural.
