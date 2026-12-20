# Studying herO: upgrades and timing pushes

herO (Kim Joon-ho) is one of the best Protoss players in the world. This note pulls his build
orders, upgrade timings and attack windows out of 12 tournament and showmatch replays (2024-2025),
then turns them into build orders that fit our bot's style: defensive, out-macro, gateway army
(stalker, zealot, sentry) with cannons and shield batteries.

The bot-ready version is in [hero-builds.yml](hero-builds.yml) (Ares build runner format).
The per-game data is in [hero-replays.md](hero-replays.md).

## Read this first: patch and honesty notes

- **All replays are from patch 5.0.14 era (Aug 2024 to Jul 2025).** The live patch as of
  2026-12-20 is **5.0.17** (7 Oct 2026). 5.0.17 put the economy back to 12 starting workers, Nexus
  15 supply, large mineral patches 1800, small 900 (geysers 2250). Those match the economy herO
  played on, so supply counts and times carry over closely. Changes that touch our plan:
  - Warpgate cooldowns: zealot 20 s, stalker/sentry 23 s. Warp-in 3.6 s in fast fields, 11 s in slow.
  - Transform to Warpgate is free.
  - Shield Battery starts with 100 energy if near a Nexus, else 50. **Batteries at the Nexus are worth more now.**
  - Storm 110 damage, Colossus 10 (+5 light), Adept attack upgrades weaker.
  - **Unknown:** patch 5.0.16 moved Warpgate research from the Cybernetics Core to the Gateway, and
    the 5.0.17 notes I found do not say whether that was undone. The bot should not assume a
    building: check which structure offers `RESEARCH_WARPGATE` at runtime. Verify in-game before relying on it.
- **Times are game clock (faster speed), from Spawning Tool's replay parser.** Supply counts are
  as listed there; they can jump around during fights.
- **Attack times are inferred**, not tagged. I read them from supply drops, warp prism timing and
  where the army production spikes. Treat them as "about when", not exact.
- **herO is an aggressive player**, much more than our bot's planned style. What we can copy cleanly
  is his economy and upgrade skeleton. His harassment (phoenix, oracle, DT, prism) is optional.
- **herO lost the 2025 PvZ series to Solar 0-3** (EWC 2025), playing Stargate openers. His PvZ data
  is still useful for timings, but it is not proof the openers are good.

## The pattern in one paragraph

herO opens the same way in almost every non-mirror game: pylon at 14, gateway at 16 (0:37), gas,
Nexus at 20 (1:21-1:35), Cybernetics Core, second gas. He gets one or two gas-heavy tech pieces
early (Twilight for Blink by ~3:00 in PvT, Stargate in PvZ), takes his **third Nexus between 3:40
and 5:10**, then at **4:00-5:00 adds Forge + Charge/Glaives and starts +1 weapons**, and jumps from
3-4 gates to **8-10 gates between 4:20 and 6:30**. His big pushes land when +1 and Charge finish
(about **6:30-7:30**), almost always with a Warp Prism reinforcing, and he **takes a fourth base
right behind the push** (7:08-7:32). The push is a way to trade and buy time to expand, not an all-in.

## Upgrade timings (median across games)

Research times assumed (LotV, game seconds, no chrono): Warpgate 100, Blink 121, Charge 100,
Glaives 100, Ground Weapons/Armor/Shields L1 129, L2 154, L3 179. One chrono saves about 10 s.
Verify these against the live patch.

| Upgrade | PvT start (range) | PvT done | PvZ start (range) | PvP start |
| --- | --- | --- | --- | --- |
| Warpgate | 2:05 (2:01-2:10) | ~3:45 | 2:26 (2:18-4:06) | 2:00 |
| Blink | 3:00 (2:51-3:24) | ~5:00 | 4:26 (2024 vs Serral 4:23) | 2:25 / 3:59 |
| Charge | 5:00 (4:27-5:25) | ~6:40 | 6:32-9:18 (late) | 6:25 / 12:04 |
| Glaives | - | - | 5:19-5:38 (adept builds) | - |
| Forge built | 4:44 (4:12-6:43) | - | 4:06-5:16 | 6:11 |
| +1 Ground Weapons | 5:15 (4:56-6:51) | ~7:25 | 4:34 (4:28-5:50) | 6:35 / 12:10 |
| +1 Ground Armor | 6:50-8:11 (2nd forge) | ~9:00 | 6:27-6:54 | late |
| +2 Ground Weapons | 8:29 | | 7:11-7:49 | 8:14 |
| Psionic Storm | 5:41-5:49 (when he goes HT) | | 6:02-7:00 | - |

Patterns worth copying:

1. **Weapons first, every matchup.** Armor follows 1.5-2.5 minutes later, usually from a second Forge.
2. **One gas-heavy tech before the Forge.** Blink (PvT/PvP) or Stargate (PvZ). The Forge comes
   only once the third Nexus is down or started.
3. **Twilight Council does double duty:** Blink first, then Charge, and it unlocks L2 forge upgrades.
4. **Two Forges by ~8:00 in PvT** once he is on three bases.
5. **PvP upgrades come very late** (weapons +1 at 6:35 at the earliest, 12:10 in a long game).
   PvP is decided by units and tech, not upgrades.

## Timing pushes we saw

| Matchup | Push | Lands (inferred) | What it has | Then |
| --- | --- | --- | --- | --- |
| PvT | Blink stalker + phoenix poke | 3:30-5:00 | 4-8 stalkers, 1-3 phoenix, blink | Third Nexus during it |
| PvT | +1 chargelot / blink stalker / storm, with prism | 6:30-7:30 | +1 weapons, charge, blink, 8-10 gates, 2-4 HT | Fourth Nexus 7:08-7:32 |
| PvT | DT + chargelot (variant, 5/2025 vs ByuN) | ~7:00-7:20 | Dark Shrine 5:54, 10 gates at 6:03 | Nexus at 7:25 |
| PvZ | Adept/oracle harass | 2:50-4:00 | 2-4 adepts, 1-3 oracles | Third Nexus 3:40 |
| PvZ | Immortal/sentry/prism all-in (2018, TL "build of the week") | 6:00 (prism harass 5:15) | 3 immortal, 9 sentry, 8 gates | All-in |
| PvP | 2-gate blink, then defend and expand | 3:00-5:00 holds | 6-10 blink stalkers, battery | Nexus 2:38 (phoenix build) or ~8:00 |

The 2018 PvZ build ([TL Protoss Build of the Week](https://www.teamliquid.net/forum/sc2-strategy/536855-pbotw-heros-immortal-drop-into-soul-train))
is from an older patch. It is included because its structure is very bot friendly: probes stop at
44 (4:37), constant gateway/robo production, one big push at 6:00.

## How this maps to our bot

Our style is "hold, out-macro, trade efficiently". herO's skeleton fits it well if we read his
mid-game push as **an upgrade spike to trade on**, not a kill attempt:

- Take bases on herO's schedule (natural ~1:25, third ~4:00, fourth ~7:15).
- Hold the early game with stalkers + a shield battery at the natural (100 energy near a Nexus on 5.0.17).
- Hit the +1/Charge(/Blink) spike at ~6:45-7:15 with a warp prism, trade with a retreat rule,
  and drop the fourth Nexus as the army moves out.
- Then go back to the defensive war of attrition: two forges, +2 at ~8:30, cannons and batteries at
  each base, constant probe production to ~70-75.

### Proposed builds (summary, details and YAML in hero-builds.yml)

**Shared Random opener (0:00-1:35).** herO's non-PvP openings are identical up to the core:
`14 pylon, 15 probe scout, 16 gate, 16 gas, 19-20 nexus, 20 core, 21 gas, 22 pylon`.
Send the scout probe at ~0:30-0:40 so we know the race before 1:20. If the opponent is
**Protoss**, skip the early Nexus and take the PvP branch (second gate + second gas at ~1:00).
If the race is still unknown at 1:20, keep the Nexus (it is the herO default against T and Z) but
add a shield battery at the natural by ~2:15. Ares supports this with
`build_order_runner.switch_opening(name, remove_completed=True)` once the race is detected.

**PvT: "herO blink into +1 charge"**
- 1:55 stalker, 2:05 warpgate, 2:16 battery @ nat, 2:25 sentry (hallucinated phoenix scout).
- 2:35-2:50 Twilight, Blink right after (2:55-3:05, chrono it).
- 3:10-3:40 gates 2 and 3, 3:45-4:00 third Nexus.
- 4:30-4:50 Forge, 4:50-5:05 Charge, 5:00-5:15 +1 weapons (chrono), 5:00-5:30 gates to 8.
- 5:30 robo for observer + warp prism (6:15). 6:00-6:30 gates to 10, second forge 7:00.
- **Push 6:45-7:15** with blink stalkers + chargelots + a few sentries, prism behind. Fourth Nexus ~7:15.
- Skip herO's high templar/storm at first: it is a lot of micro and judgment. Add later.

**PvZ: "+1 chargelot / stalker / sentry"**
- Stargate openers are herO's choice but they lost him the 2025 series and do not fit our style.
  Instead: 2:00 adept (scout/clear lings) + stalker, 2:20 warpgate, battery @ nat, 2:45 sentry
  (hallucination scout), wall the natural with gateway + core + a pylon/battery gap.
- 3:40 third Nexus, 4:00 Twilight + Forge, 4:30 +1 weapons (chrono; +1 means zealots 2-hit-kill
  unupgraded zerglings: 2 x (8+1) x 2 = 36 vs 35 hp), 4:45 Charge, gates to 8 by 5:30.
- **Push ~6:40-7:00** with +1 chargelots, stalkers, 3-4 sentries (guardian shield), prism.
- Cannon + battery at each mineral line by ~5:00 against ling run-bys (cheap insurance in our style).

**PvP: "2-gate blink, then expand"**
- 0:36 gate, 0:46 gas, 0:54 gas, 1:06 gate, 1:23 core, 1:56 stalker, 2:00 warpgate.
- 2:10 Twilight, 2:25 Blink, battery in the main, 3 gates by ~3:00, stalkers nonstop.
- Robo ~3:30-4:00 for an observer (DTs!), Nexus once blink is done and we hold (~4:00-4:30).
- Upgrades only after three bases. No push before the natural is safe; let the human attack into batteries.

## What a bot can do better than herO here

- Never miss probe production or chrono, so it can hit these timings exactly and every game.
- Warp in at the prism the frame a warpgate is off cooldown.
- Read the opponent's army before committing: the push is "go if our army value + upgrade lead > X,
  else hold and macro". That keeps it inside the defensive style.

## Sources

- Spawning Tool replays (EWC 2024, EWC 2025, herO vs ByuN showmatch games). Full list with links in
  [hero-replays.md](hero-replays.md).
- [herO's Immortal drop into soul train, TL Protoss Build of the Week (2018)](https://www.teamliquid.net/forum/sc2-strategy/536855-pbotw-heros-immortal-drop-into-soul-train)
- [Patch 5.0.17 notes (Blizzard)](https://news.blizzard.com/en-us/article/24309308/starcraft-ii-5-0-17-patch-notes),
  [Liquipedia summary](https://liquipedia.net/starcraft2/Patch_5.0.17),
  [5.0.15 notes](https://news.blizzard.com/en-us/article/24225313/starcraft-ii-5-0-15-patch-notes),
  [5.0.16 PTR summary](https://www.strafe.com/news/read/star-craft-ii-patch-5-0-16-ptr-economy-protoss-warpgate-and-balance-changes/)
- Ares build runner format: `docs/tutorials/build_runner.md` in [AresSC2/ares-sc2](https://github.com/AresSC2/ares-sc2)
