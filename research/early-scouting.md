# Spotting early rushes sooner (2026-12-24)

What an early rush looks like before it arrives, when we could see it, and how often the signs are wrong. The answer to
a rush is [early-rushes.md](early-rushes.md).

## What we saw before

All 63 ladder games up to 2026-12-24 were replayed twice: once with our side's vision, once with everything.

- The probe scout walked circles through the enemy mineral line. In most games it was dead between 1:30 and 2:40.
- After that nothing of ours saw the enemy until the attack arrived or the first hallucinated phoenix flew (~3:45).
- 14 of the 63 games had a real early attack (200 worth of army at our bases by 4:15, or 800 worth of army at 4:00).
  We lost 7 of them. The old reads flagged 5 of the 14 before 3:20.

## The new scout (`bot/early_scout.py`)

| When | What it does |
|---|---|
| 0:17 | Leaves with the first pylon |
| 0:58-1:20 | Tours their main: 6 to 8 stops that show 90% of the building ground, off the mining lanes |
| 1:30 | Another tour if there is one production building at most, no gas and no second base |
| 1:46 | Zerg: a second tour, for a roach warren. The first tour is over before one can stand |
| 1:40, 2:05, 2:52, 3:10, 3:27, 3:45 | Looks at their natural, and in between waits 24 steps in front of it, on the way an attack takes |
| 2:18 | Still one base: another tour |
| 2:23 | Zerg on two bases: a walk past the two places for a third |
| 2:58 | Zerg on two bases: a tour that counts zerglings, even if that costs the probe. If it dies first, a second one goes |
| until 4:40 | Home when a flood is known, when hallucinations take over, or at 4:40 |

It backs off before a unit can hit it (2 cells outside the range of slow units, 6.5 of fast ones), and runs past a
single marine or queen that blocks the way.

**The search.** If their main looks too empty, a second probe walks a round over the building ground 14 to 50 steps from
our natural. Hidden production stood 29 to 43 steps away on the ladder. The round shows 89% of the ground 24 to 46 steps
away within 60 s (mean of the 7 ladder maps).

## How each rush is recognised

| Rush | Sign | In normal games |
|---|---|---|
| Hidden gateways or barracks | No production anywhere in at least 85% of their main at 1:10 or later, or a production building more than 30 cells from all of their bases | Every other opponent had a gateway or barracks by 1:03, seen by 1:12 in 41 of 43 games. In the first 5 minutes normal production stood within 18 cells of a base, hidden production at least 74 away |
| Zergling flood | 7 zerglings by 3:07, 9 by 3:10, 10 by 3:30, 14 by 4:00, or 8 more than 30 cells from their bases. 14 with a roach warren | At 3:00 the floods in 19 ladder games had 8 or more, every other Zerg at most 6. At 2:50 the floods have 6 too, so counting earlier tells nothing |
| Many gateways or barracks | Second one started by 1:15, third by 2:05 | |
| Early roaches | Warren started by 2:35, or a roach seen by 3:33 (it comes 58 s after the warren was started) | With the tour at 1:46 the warrens of 3 of the 17 Zerg games are seen at 1:56 to 2:23 instead of 3:02 to 4:02, and the scout dies no sooner |
| One base | None at the natural at 2:10. A base with gas and one or two production buildings gets until 2:45, if the scout has been back inside | Players who expand late |

Our natural follows from it. The first nexus waits until 1:22 at most while no production of theirs has been seen (it is
due at 1:10, and the read of hidden gateways came 3 s too late). If hidden production turns up while the nexus is less
than 80% done, it is cancelled and comes back later.

## Phoenix scouts

A probe that lives until 2:40 made the first hallucinated phoenix skip their main, because the main had been seen
recently. Their main is now four places instead of one, spread so that together they show all of it. Every second
phoenix used to watch the counterattack routes; now that starts with the 4th sentry.
In a flight simulation over real ladder bases (32 flights):

| | Before | Now |
|---|---|---|
| First phoenix visits their main, scout last there at 2:10 / 2:40 | 6 / 0 | 24 / 22 |
| New tech building seen within 60 s, 5:00-12:00 | 32% | 71% |
| Median time until it is seen | 153 s | 26 s |
| Longest time without a look at their army / natural / third | 73 / 114 / 124 s | 60 / 82 / 105 s |

## Results

On the 63 ladder games, replayed with the new scout (the enemy does not react to it there, and the rules were tuned on
the same games, so expect a little less):

| | Before | Now |
|---|---|---|
| Dangerous early attacks flagged before 3:20 | 5 of 14 | 12 of 14 |
| Median time from the flag to the attack | 63 s | 68 s |
| Calm games with any rush alarm before 5:00 | 20 of 49 | 23 of 49 |
| Seconds on alarm in a calm game, on average | 44 | 59 |

In practice games together with the rush defense (`tools/rush_lab.py`, one game per ladder map unless noted):

| Rush | Held | Notes |
|---|---|---|
| Zergling flood | 7 of 7 | read at 3:00 to 3:07, 1.9 probes lost on average |
| 8 pool with drones and a forward hatchery | 7 of 7 | 2.1 probes lost |
| Four hidden gateways that spend everything | 7 of 7 | 1 of 4 when we keep the natural |
| Firo's hidden barracks with SCVs | 10 of 11 | found at 1:24 to 1:59 in the games we held, at 2:05 in the lost one (Persephone). The search goes to the likely places first since then, and Persephone is held too |
| Normal openings of all three races (5 openings on 3 maps) | | no rush alarm in 14 of 15 games. The other one read a Terran who expands at 2:35 as one base for 106 s |

**Giving up the natural pays.** Against hidden production that spends its money, the natural dies anyway and takes probes
with it. The 300 minerals back at about 1:30 are three zealots when the first attack comes.

**Checks go by the clock.** At normal game speed the bot skips game loops, and "every 8th loop" may not come for minutes.
Two scouting checks stood still that way (`bot.state.game_loop % 8`).

## On the ladder

The first six games with this scout (2026-12-24, 03:47 to 07:39 UTC: five wins, one loss at 23:06), replayed with both
sides' vision:

| Opponent | Warning | First 200 worth of army near our main or natural |
|---|---|---|
| Neonka (Terran) | 0:56, second barracks started by 0:48 | 4:26 |
| TYPHON (Zerg) | 3:21, 13 zerglings (it had 23) | 5:07, left again after a skirmish |
| BigCheese (Terran) | 4:28, third barracks | 5:21 |
| NexusPrime (Protoss) | none | 5:43, held |
| Slenderina (Protoss) | 1:02, second gateway started by 0:53 | not before 7:30. It had no unit at all until 5:00 |
| LFUX (Terran) | 4:08, third barracks | not before 7:30 |

- The scout died at 2:54, 2:59 and 3:28, and in the other three games it walked home at 3:44 to 4:15. The old one was
  mostly dead by 1:30 to 2:40.
- No false read of hidden buildings, one base or an early pool. Our natural was started at 1:12 to 1:15 in all six.
- NexusPrime was the one attack without a warning. At 4:06 the first phoenix saw three of its four gateways, a robotics
  facility and a twilight council. Counting three gateways and a robotics facility as an attack would have fitted this game
  and an older one (LiquidP, 5:44 as well), and would have been wrong once (ElenaP). It is not in: without it, tonight's bot
  beat a copy of NexusPrime and was far ahead of a copy of LiquidP, one game each ([pvp-army.md](pvp-army.md)).

## Invisible units

One cloaked Banshee killed 29 probes in 48 s on the ladder (yenniku): the tech lab stood at 3:09, the attack came at 5:12,
our first observer at 5:59. The robotics facility used to wait behind forge and stargate, and the observer behind stalkers.
Now both come before everything but a rush defense once we see a tech lab on a starport, a dark shrine, a lurker den or an
invisible unit, or 55 s after a starport that was started by 4:30 and shows no reactor, at once if it was finished when
we first saw it (5 of 27 Terran games on the ladder). Robotics facility and observer take 67 s together, and without any
of these signs the first observer is there at 6:40. In a practice game with yenniku's times three banshees killed 11
probes by 6:30. With probes that run away (`bot/probe_safety.py`) it was 0 and 1 in two games. Off switch:
`BULWARK_EARLY_DETECTION=0`.

## Fake Phoenixes

We scout with hallucinated phoenixes, and so do other Protoss players. The game client shows an enemy's fake one exactly
like a real one: health, shields and energy are the same, and it does not say that it is a hallucination. Ours took it for
real. One fake phoenix over our base at 3:43 was read as an air force (stargate at 4:00 instead of 7:30), and then as an
attack by their whole army: no robotics facility, no Blink and no saving for a nexus until 5:30. When it runs out in the
fog nobody tells us, so it also stayed 250 resources of their army for four minutes.

Now a phoenix is nothing until it is proven real: we know of a stargate, the same one has been seen for longer than a
hallucination lives (43 s), or three are in sight at once. A single phoenix over our base is no attack in any case, and
whether an attack holds up our tech is measured against the enemies on our side of the map only, not against the army that
our own scout saw at their base.

Two games against the version before, Persephone, once from each corner:

| | First robotics facility | Third nexus | Army at 7:00 | Army at 8:00 | Immortals at 8:00 |
| --- | --- | --- | --- | --- | --- |
| before | 5:13 / 5:46 | 4:45 / 5:30 | 4,068 / 4,335 | 6,245 / 5,839 | 1 / 1 |
| now | 4:26 / 4:08 | 4:22 / 4:03 | 4,978 / 4,585 | 6,684 / 6,446 | 4 / 4 |

The price: a real phoenix that comes alone, before we have seen its stargate, counts 44 s later than before. Oracles, Void
Rays and everything else that flies count at once.

## Switches

`BULWARK_EARLY_SCOUT=0` brings back the old scout and its reads, `BULWARK_HOLD_NATURAL=0` keeps the natural whatever the
scout says, `BULWARK_MAIN_LOOKS=0` is the old phoenix route, `BULWARK_FAKE_PHOENIXES=0` believes every phoenix at once.
