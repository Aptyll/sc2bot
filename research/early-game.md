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
