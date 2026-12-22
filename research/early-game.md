# Early game: what we measured (2026-12-21)

Noah's direction: optimize the first 15 minutes (income, defense, information, hurting the enemy's
economy), not the late game. Everything below ran in the cloud against the CheatInsane AI on
Acropolis and Thunderbird. The enemy's real numbers come from the replays (`tools/replay_stats.py`).
The bot's numbers come from its own per-minute stats (`tools/scorecard.py`).

**Caveat:** every cell is 2 games. CheatInsane games swing a lot, so treat differences under about 25% as noise.

## Speed mining (fixed in PR 14)
Mining only, minerals per probe per minute (2:30-6:30), the same on both maps:

| probes | plain | old speed mining | fixed |
|---|---|---|---|
| 16 | 58.6 | 53.9 | 64.8 (+10.6%) |
| 12 | 59.8 | | 66.4 (+10.9%) |

## More probes: chrono boost and an extra nexus (2026-12-22)

Three versions, 9 games each against Elite (Torches, Ley Lines, Persephone x three races), same map and
race paired up. Averages; the differences between single games are large, so read the direction, not the digit.

| | Chrono on probes until 4:00 (before) | Chrono on probes until we have enough | ...plus an extra nexus beside the natural at ~5:10 |
|---|---|---|---|
| Probes at 6:00 | 51 | 56 | 54 |
| Mineral income at 6:00 | 2311 | 2587 | 2304 |
| Army supply at 6:00 | 30 | 31 | 26 |
| Minerals collected by 9:00 | 20592 | 21272 | 20988 |
| Army supply at 9:00 | 78 | 98 | 90 |
| Minerals collected by 10:00 | 24589 | 25444 | 25121 |

- Chrono for longer helped in 8 of 9 pairs (minerals collected by 10:00) and cost no army.
- The extra nexus collected *less* than chrono alone in 8 of 9 pairs, about 320 minerals by 10:00, so it never
  earned back its 400. We get close to the 70-probe cap between 7:00 and 8:00 either way, and the nexus only
  finishes at ~6:20, so it has about a minute to matter. In one game there was no legal spot. Removed again. It could be worth another look
  with a higher probe cap or a much faster fourth base.

## Natural gateway, third base choice, and a blocked fourth base (2026-12-22)

- One gateway plus its pylon narrows the natural from 7-11 cells to about 4-5 on the stored maps that need it
  (`tests/test_openings.py`); World of Sleepers keeps two ways in. Up at ~2:15-2:20.
- Against the old plan (up to 3 buildings, closest third), 9 paired Elite games: no measurable change in
  probes, minerals or army by 10:00. The built-in AI hardly tests the wall, so its effect on defence is open.
- Torches: 8 probes clear the 15-patch mineral wall in ~30 s, starting at 3:05. Third nexus at 4:10-4:31.
- Found on the way: the fourth nexus on Ley Lines failed again and again (up to 19 tries) because our own
  lookout stalker stood on the spot. Lookouts now stand 7 cells off; 3 of 3 games then placed it first try.

## Opening raid (bot/harass.py, removed 2026-12-21)

Noah dropped the probe harass, natural block and gas steal on 2026-12-21 (not worth the probes and attention). Kept here as a record.

Two probes leave at 0:00. One drops a pylon on the enemy natural's townhall spot (~0:42-0:52, it
stands 40-75 s). The other hits workers and steps out to regenerate shields, going for the depot
SCV first vs Terran. One also steals a geyser on arrival (vs Terran and Protoss).

| enemy income at 6:00 | no raid | with block and/or gas steal |
|---|---|---|
| vs Protoss | 2,856 (4 games) | 2,211 (8 games), -23% |
| vs Terran | 2,550 (4 games) | 1,842 (8 games), -28% |

- Our cost is about 1 probe-minute each for 2 probes, plus 100-175 minerals. That's roughly -5 to -10% of
  our own income at 6:00 in the same-code comparison.
- The enemy natural goes down later: vs Protoss 222-273 s without the raid, 346-421 s with it.
- Same-code rerun (batch e2, new mining, 2 games per race): enemy income -12% (P) and -7% (T) at 6:00.
  The real effect is probably between these numbers and the pooled ones above.
- **Probe harass alone kills about 0-1 workers.** The AI answers with workers and the probe has to leave.
  It's still worth doing for the scouting and the gas steal, and as a distraction.
- **vs Zerg: no gain.** CheatInsane Zerg starts its pool at about 0:34 (done ~1:20) and kills the pylon fast.
  Drones chase the probes. The raid is off vs Zerg. Against a Random opponent it runs until the race is seen.
- **Cannon at their natural: never landed.** The pylon dies at about 1:40, before a forge is ready. Off.

## PvZ "kill the pool before queens" (Noah's idea), the numbers
- Spawning Pool: 200 minerals, 46 s, 1,000 HP. Under construction it starts at 10% HP and gains about 19.6 HP/s.
- A probe does 5 damage (4 against the pool's 1 armor) every 1.07 s, so two probes do about 7.5 DPS.
  That's less than the pool regains while it builds.
- A proxy gateway zealot pops at about 1:50 at the earliest (pylon 18 s, gateway 46 s, zealot 27 s).
  A 17-pool finishes at about 1:45 and a 12-pool (what the AI does) at about 1:20.
- So the pool can't be killed before it finishes, and queens only need a finished pool and a hatchery.
  The reachable versions are hitting drones before the first lings/queens, or blocking the natural.
  Against the AI, neither paid off.
