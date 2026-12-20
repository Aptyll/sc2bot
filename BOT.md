# Bulwark: how the bot plays

Defensive macro Protoss. Out-mine the opponent, hold every attack at home with gateway units
plus cannons and shield batteries, scout constantly, and only move out when (nearly) maxed
or far ahead. Built on [python-sc2 (burnysc2)](https://github.com/BurnySc2/python-sc2) 7.3.

| Module | What it does |
| --- | --- |
| `bot/economy.py` | Assigns every probe its own patch (2 per patch, 3 per gas), perfect opening split, rebalances oversaturation, and **speed mining**. |
| `bot/prism.py` | **Warp prism worker transfers** to each new base. |
| `bot/scouting.py` | Remembers every enemy unit/structure seen, probe scout at ~15 supply, **hallucinated phoenix scouts** from ~4:15 every ~75s. |
| `bot/build_read.py` | Turns sightings into a read of the opponent's plan (proxy, 12 pool, one base, timing attack, air, cloak, banelings, greed, worker rush) and a response. |
| `bot/macro.py` | Probes to ~80, supply ahead of production, gas, expansions, gateways, forge/twilight/robo, upgrades, chrono boost. |
| `bot/defense.py` | Pylon + shield batteries + cannons at each base facing the enemy, extra cannons by the mineral lines vs air/cloak, Battery Overcharge in fights. |
| `bot/army.py` | Gateway production by target mix, warp-ins at the front, defend/attack modes, stalker kiting/focus/blink, zealots, sentries (Guardian Shield), observers, probe pulls vs early rushes and proxies. |

## Game plan

- **Opening (race-neutral, safe before the scout returns):** 14 pylon, 15-16 gateway, gas,
  19-20 nexus, core, second gas, warpgate, stalker/sentry, shield battery at the natural ~2:15.
  Against a known Protoss the nexus waits for a second gateway (PvP).
- **Mid game (herO's skeleton, see `research/pro-study/hero.md`):** third nexus ~3:45-4:00,
  twilight (blink first; charge first vs Zerg), forge and +1 weapons ~4:30, gateways scale with
  probes to ~10, robo ~5:30 for an observer and the logistics prism, fourth ~7:00, second forge.
- **Static defense:** natural 2 batteries + 1 cannon, other new bases 1 + 1. A read of danger adds
  batteries/cannons at the natural, holds the next expansion and adds gateways.
- **Army:** waits in front of the newest base. Fights threats near our buildings; away from home it
  only engages when clearly stronger and leaves when a fight turns. Moves out at 185 supply, or with
  a 2x army value lead on known enemy units after 6:30, and turns back if half the army is lost.

## The bot-only tricks

- **Speed mining ("worker APM").** Near the end of each trip the probe is told to move to a point
  just in front of the patch (or nexus) and the harvest order is queued behind it, so it skips the
  slow stop-and-path. Several hundred extra commands a minute. `economy.speed_mine_commands`
  counts them; the expected gain is a few percent income per probe, **not yet measured by us**.
- **Warp prism transfers.** When a nexus finishes and the ground path from the most saturated base
  is long (and the air path clearly shorter), up to 8 probes ride the prism: it range-loads them,
  flies straight over cliffs and drops them on the new patches. A "leapfrog" mode does the
  in-and-out version (drop, fly ahead, re-load from max range). **Honest note:** on paper leapfrog is
  not faster than simply carrying them, because the probes walk at about the prism's speed while
  dropped. The math is in `geometry.leapfrog_travel_time` and tested. Real gains come from range
  pickup, straight air paths and dropping right at the patches. Both modes log time and distance
  per transfer so we can measure it; switch with `PRISM_TRANSFER_MODE` in `bot/config.py`.
- **Hallucinated phoenix scouts.** A sentry spends 75 energy for a fake phoenix that flies the
  enemy natural, a lap of the main and their next likely bases. It keeps 75 energy for Guardian
  Shield when a fight is on. What it sees goes straight into the build read.

## What is tested, and what isn't

- **Tested here (no game):** `python -m pytest` covers the speed-mining geometry and decision
  windows, the prism leapfrog math, defense placement geometry, every build-read rule, that every
  module imports and that the bot object constructs. Every python-sc2 name used was checked against
  burnysc2 7.3.0.
- **Not tested yet:** the bot has **not played a game**. The game client can't run in the cloud
  sandbox this was written in. Expect first-game bugs (placement, timing, orders that the game
  rejects). Next step: run it on a PC with StarCraft II vs the built-in AI, fix what breaks, then
  measure speed mining and prism transfers.
- **Patch numbers** were checked on Liquipedia (2026-12-20): prism pickup range 5, hallucination
  75 energy with no research, blink cooldown 7s, warpgate transform free again in 5.0.17. Where
  Warpgate is researched (Core or Gateway) isn't stated anywhere for 5.0.17, so the bot asks the
  game which building offers it. The speed-mining offsets are community values to be measured.

## Known gaps / next ideas

- No forcefields, no wall at the natural, no multi-prong defense split (one army blob).
- The prism is only used for logistics; warp-ins happen at the pylon nearest the front.
- The build read only shifts the gateway mix and static defense; it does not switch to new tech.
- No resign logic; the bot plays every game out.
