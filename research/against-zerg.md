# What to build against Zerg

2026-12-24. Against Zerg the bot puts its money into Blink stalkers first. Then come up to three colossi, or Void Rays if the
enemy is mostly roaches, and Carriers from spare gas once 28 stalkers stand. `BULWARK_PVZ=0` turns all of it off,
`BULWARK_PVZ_COLOSSI=0` only the colossi.
Code: `bot/pvz.py` (what and when), `bot/lance.py` (how colossi fight), `bot/airsupport.py` (Void Rays and Carriers), `PVZ_*` in
`bot/config.py`.

## Why

17 of our ladder games against Zerg, and 121 recent ones of 16 of the best Protoss bots:

- Every mid-game loss (Enyo twice, LiquidZ, WITHOUTNUMBER) was to a flood of zerglings with roaches or hydralisks at 8:00 to 10:00.
- In those losses stalkers killed 1.5 times what they cost, zealots 0.4 times, sentries next to nothing.
- By 7:00 we had spent the price of eight stalkers on zealots, two phoenix guards, a second forge, a robotics facility and a prism.
- 77% of the Zerg bots have next to nothing that can shoot up at 7:00, still 39% at 9:00. From then on hydralisks are common.

## Staged fights, equal cost

About 4,000 minerals plus gas on each side, Blink and +1 weapons, four rounds each. Share of our value left minus share of theirs
(1 = perfect win, 0 = even):

| Against | Mix until now | Stalkers | 16 stalkers, 3 Void Rays | 13 stalkers, 3 Carriers |
| --- | ---: | ---: | ---: | ---: |
| 25 roaches, 28 zerglings, 4 ravagers | 0.01 | 0.39 | 0.54 | 0.65 |
| 17 roaches, 28 zerglings, 2 ravagers, 8 hydralisks | | 0.22 | -0.20 | 0.71 |
| 15 roaches, 40 zerglings, 10 hydralisks | -0.03 | 0.26 | -0.23 | 0.64 |
| 9 roaches, 30 zerglings, 16 hydralisks | | 0.31 | -0.09 | 0.48 |

Immortals, archons, templar, adepts, tempests and more zealots or sentries were all worse than plain stalkers in the same test.
So were colossi, as long as they shot at the weakest unit in range. See the next section.

**Carriers have to step back.** Interceptors are launched from 8 away, but keep hitting just as hard, and pick new targets, while the
Carrier is up to 13 away (measured). Stepping back whenever a hydralisk comes close raised the last row from 0.28 to 0.48.
Standing 11 away from everything all the time was worse against the other armies: the interceptors waste time flying.

**Zerglings alone are different.** 23 stalkers only came out even with 128 speedlings, which cost a fifth less, and lost 4 of 4 to 100
zerglings with 15 roaches of the same cost. More than half of the Zergs with such an army had hydralisks two minutes later, and
then Void Rays and zealots, which beat zerglings, lose.

**Weapons before armor.** With +1 weapons 23 stalkers kept 33% against the roaches and 50% against 13 hydralisks with zerglings, with
+1 armor 23% and 45%, with neither 28% and 43%.

## Colossi against zerglings and hydralisks

Since pull request 56 (2026-12-24) colossi aim at the line that burns the most. That turned them from worse than stalkers into the
answer to the floods stalkers lose to. Here everything costs the same minerals at 9:30, tech included: 300 for robotics facility
and bay, 450 for Stargate and Fleet Beacon. Share of our value left minus share of theirs, and fights won out of four:

| Flood at 9:30 | 37 stalkers | 30 stalkers, 2 colossi | 27 stalkers, 3 colossi | 28 stalkers, 2 Carriers |
| --- | ---: | ---: | ---: | ---: |
| 170 zerglings, 15 roaches, 5 hydralisks | -0.28 (0) | 0.38 (4) | 0.36 (4) | 0.09 (2) |
| 97 zerglings, 21 roaches, 19 hydralisks | -0.08 (1) | 0.17 (2) | 0.22 (3) | -0.16 (1) |
| 40 zerglings, 42 roaches, 6 ravagers, 4 hydralisks | 0.38 (4) | 0.34 (4) | 0.29 (4) | 0.58 (4) |

- At 8:15 one colossus has just paid for its tech: 25 stalkers with it did as well as 30 stalkers (0.18 both) against 80 zerglings,
  25 roaches and 4 hydralisks.
- The Extended Thermal Lance made no difference for two or three colossi, so it is only bought from spare gas.
- How often it matters: of 74 Zerg armies worth 1,500 or more at 9:00 in recent replays, 32 were at least half zerglings and
  hydralisks, 23 at least half roaches, 16 flew for more than a third. Of 15 ladder opponents of ours, about ten were light.
- Mostly roaches still get Void Rays, an army that flies gets no more colossi.

Nine quick full games with it against the six styles of `tools/zerg_lab.py`, every wave with 40% free units: eight won, one far ahead
at 15:00. For the first three, the bot of an hour before on the same maps:

| Practice Zerg | With colossi | Before |
| --- | --- | --- |
| Zergling opening, then everything | won 13:23, 19,600 killed, 5,850 lost, 2 probes lost by 12:30 | behind at 15:00, 20,800 and 11,575, 39 probes lost in one flood |
| Zerglings, then hydralisks | won 11:39, 18,875 and 5,275 | ahead at 15:00, 31,075 and 9,390 |
| Roach flood | won 11:04, 10,175 and 800 (Void Rays, no colossus) | won 11:36, 12,625 and 2,925 |
| Zerglings, then hydralisks, other map | won 10:31, 14,375 and 3,150 | |
| Roaches, then hydralisks | won 11:14, 10,850 and 3,650 | |
| Zerglings and mutalisks | won 12:55, 22,275 and 5,075, 25 probes lost | |
| Zerglings and mutalisks again, spire seen late | ahead at 15:00, 31,475 and 10,900, 6 drones left | |
| Zergling opening, other map | won 12:41, 15,125 and 6,500 | |
| Roach timing attack | won 9:21, 7,800 and 450 (Void Rays, no colossus) | |

One or two games each, and games with the same seed drift apart, so this shows that it works, not how much it gains. The first colossus is
out between 8:50 and 9:20: the robotics facility comes at about 5:45, but a bay has to wait while a flood is at the door.
In the first mutalisk game the bot paid for phoenix guards and colossi at once, right before the first flood. Now the guards come
first. In the second one the spire was seen only at 7:14, after the bay was bought, and the bay stood idle while more than a third of
their army flew. **Mutalisks are the case where the colossus tech costs more than it gives.**

**Three of them from 7:15 on.** In a test match on 2026-12-24 Atlas, the ladder's best bot, sent zerglings to several of our bases from 7:10 on and
came at 8:28 with 70 zerglings and 20 hydralisks. Our first colossus was out at 8:40, the second at 9:58, and we lost at 10:50. That moment played
on for 150 seconds with today's bot, every army worth the same minerals (the tech stood already):

| Our army at 8:28 | Went well | Killed | Lost | Our army left | Probes left |
| --- | ---: | ---: | ---: | ---: | ---: |
| 30 stalkers, as it was | 1 of 5 | 10,790 | 13,270 | 724 | 24 |
| 25 stalkers, 2 colossi | 3 of 5 | 12,770 | 10,040 | 2,238 | 40 |
| 23 stalkers, 3 colossi | 5 of 5 | 14,440 | 5,630 | 4,354 | 63 |
| 18 stalkers, 5 colossi | 4 of 4 | 14,050 | 5,788 | 4,310 | 61 |

One moment of one match, so it shows how much colossi are worth against such an army, not how often we meet it. The time for them was there: 230
to 400 gas lay unused from 4:50 to 6:30, and recorded Masters Zergs have half our army until 8:00 ([human-zergs.md](human-zergs.md)). So the robotics
facility comes at 4:50 now instead of 5:50, the bay as soon as it stands, and money, chrono boost and supply wait for the first colossi. In practice
games the first one was out at 7:35 instead of 8:40, the second at 8:20, with as many units as before at 6:30 and 7:00. A bay also puts off the
Void Rays against roaches until two colossi are out: one tech after the other. `BULWARK_PVZ_EARLY=0` brings the old times back.

**Weapons 2 before armor 1.** Weapons 1 is done at about 7:00. The forge took armor 1 next, so weapons 2 was only there at 11:10. A colossus does 34
damage to a zergling with weapons 1 and 38 with weapons 2, and a zergling has 35 health, so with weapons 2 one shot is enough (also against their first
armor upgrade: 36). 27 stalkers and 3 colossi, worth 6,225, against two floods with speed, melee 1 and armor 1, nine fights each, all won:

| Flood | Lost with armor 1, left | Lost with weapons 2, left |
| --- | ---: | ---: |
| 170 zerglings, 15 roaches, 5 hydralisks (6,500) | 2,175, 2,149 | 1,869, 2,730 |
| 97 zerglings, 21 roaches, 19 hydralisks (7,375) | 1,808, 2,765 | 1,233, 3,058 |

So weapons 2 comes first now, at about 9:05 to 9:30, and armor 1 after it. The gain of the fights alone is 1.7 times its error, no proof; the arithmetic
of the one shot speaks for it. Both together were no better than weapons 2 alone (8 fights), so the second forge stays at 9:00.
`BULWARK_PVZ_WEAPONS_FIRST=0` is the old order.

## What a human Zerg might try

**Roaches and ravagers at our door at 4:20** (`ravager_allin` in `tools/zerg_lab.py`, 40% free units). All three quick games were won,
but the bot answered with ten zealots while up to 400 gas lay unused. 20 zerglings had been seen first, so it built for a pure
zergling flood. The same minerals, before Blink, fights won:

| Attack | 7 stalkers, 10 zealots | 11 stalkers, 5 zealots | 15 stalkers |
| --- | ---: | ---: | ---: |
| 26 zerglings, 12 roaches, 3 ravagers | 1 of 4 | 3 of 4 | 3 of 4 |
| 44 zerglings, 6 roaches | 4 of 5 | 4 of 4 | 4 of 4 |
| 60 zerglings | 4 of 6 | 5 of 6 | 4 of 6 |

Now it builds 70% stalkers as soon as roaches and ravagers are a quarter of what we know of their army
(`BULWARK_FLOOD_ROACHES`). The same three maps again, one game each:

| | Before | Now |
| --- | ---: | ---: |
| Our army at 6:00 | 2,080, 2,280, 1,850 | 2,810, 2,690, 2,480 |
| Killed and lost by 9:00 | 20,375 and 10,000 | 22,475 and 7,825 |

**A nydus worm in our main** (`nydus`, from 4:55 on, and `nydus_late`, 8:20). The worst find of the night: the whole army stood 40 steps
away and left the worm alone for 80 seconds, because the rule against enemy buildings on our side wants twice their army first. 31
probes and the cybernetics core were gone. Measured in the client: a worm has all 300 hit points at once, opens after 14.3 seconds, and
has 3 armor until then. A stalker needs 27 seconds of shooting for it, a probe 160. Then one unit walks out every 0.4 seconds.

Now the closest units go the moment it shows, as many as kill it before it opens. Up to 12 probes help only when no units are near
enough. Whoever stands next to an open worm shoots it first, and no attack of ours leaves while one stands there (`bot/worm.py`,
`BULWARK_WORMS`).

| Practice game | Before | Now |
| --- | --- | --- |
| 5:00, Torches | 31 probes lost, 33 left at 6:30, 2,580 army | four worms, all dead before they opened, no probe lost to them, 64 probes and 4,040 army at 6:30 |
| 5:00, Pylon | | four worms, one unit came out of the first, no probe lost |
| 5:00, Magannatha | | 39 units out of the third worm. With the fix below: four worms, one unit out |
| 8:20, Pylon | the worm stood for 74 seconds: a nexus, 10 probes and 1,650 army lost | two dead in time, the third just after it opened, 1 probe lost, 10,260 army at 9:30 |
| 8:20, Incorporeal | | four worms, all dead before they opened, 9,850 army at 9:30 |

The third worm on Magannatha showed what goes wrong in tight places. The first stalker that had it in range stopped to shoot, in a gap
between a gateway and a geyser, and 13 others stood behind it for 15 seconds. Now the front ones walk on between two shots as long as
others are behind them. The same spot with 14 stalkers, staged: the worm died after 11.2 seconds instead of 22.9.

**Overlords above our bases.** All six ladder games we looked at had one or two of them there by 2:40. A unit without orders shoots what
comes into its range but never walks there: on Pylon an overlord hung four cells from our nexus from 2:10 to 6:57, with up to 23
stalkers standing eleven cells away, and on Persephone one got away with 78 of its 200 hit points. We killed half an overlord per game by
8:00, the best Protoss bots on the ladder up to 4.

Now, while nobody attacks, up to three stalkers from close by walk over, shoot overlords, overseers, changelings and observers we can
see, and go back to their post (`bot/spies.py`, `BULWARK_SPIES`). The practice Zergs send two overlords to our bases now, like the real
ones. In six practice games on four maps all 11 above our bases were dead by 3:24, most of them shot by our first stalker. Three of those games were
zergling floods, and all three were held with 1 or 2 probes lost.

**Mutalisks in an open fight** are no reason for other units. For the same money 30 stalkers beat 90 zerglings with 12 mutalisks 4 times
out of 4, killing 3.4 per 1 lost. With 2 or 5 phoenixes or 3 archons instead of some of them it was 1.9 to 2.3. 37 stalkers beat 60
zerglings with 20 mutalisks 4 times out of 4. What mutalisks cost us in full games is probes.

A person doesn't fight with them. `muta_harass` in `tools/zerg_lab.py` flies like one: from 8 mutalisks on (7:12) from mineral line to
mineral line, around the stalkers it saw in the last 12 seconds, away as soon as they come, home to heal below 45% health. Four games:
three won by 11:11 with 2 or 3 probes lost. The one on Persephone cost 59, a few of them to zerglings, and was far ahead but not over
when the practice game's time ran out at 13:00.

Three things went wrong there. While half of our army was attacking, 11 mutalisks came to the natural and a few hydralisks to the third
base, and all 19 to 26 units at home went to the hydralisks for half a minute, because a squad for the mutalisks (`bot/answer.py`) had to be
worth 1.6 times as much as them. Smaller squads alone changed nothing: they walk after the flock from base to base, 5 to 8 seconds
behind. And the fight forecast counts everybody within 30 cells, so with their ground army at the next base it told 13 stalkers to keep
away from 11 mutalisks.

Now (`bot/airwatch.py`, `BULWARK_AIRWATCH`), once 5 or more mutalisks have been over one of our bases without their ground army:

- Stalkers worth as much as the flock wait where the longest way to an inner mineral line is as short as possible. Never more than 45% of who
  is at home, and nobody while the others are too weak against the ground army at our bases.
- They step up to the mineral line the flock will reach first and shoot from there. On the way they blink over the cliff between two bases.
  A base where the army stands needs none of them.
- Everybody else ignores the mutalisks: the home defence, the squads, and an attack that is out doesn't come back for them.
- 90 seconds after the last visit they join the army again.

Three moments of that game played on for 60 seconds, the mutalisks thinking for themselves (one row, one moment, 11 mutalisks each):

| From | Probes lost before | Probes lost now | Mutalisks dead before | Mutalisks dead now |
|---|---|---|---|---|
| 10:28, our army on its way out | 18, 16 | 19, 9, 10, 16 | 4, 3 | 4, 3, 3, 3 |
| 10:44, half of it out, theirs at our third base | 10, 14 | 7, 15, 11, 0 | 3, 1 | 7, 10, 4, 4 |
| 11:04, half of it out, a few hydralisks at our third base | 26 | 9, 20, 11 | 2 | 7, 9, 5 |

The runs of "now" are four versions of it while it was being built, a few rules apart. The same game from the start: 17 mutalisks came at
8:02, 19 stalkers waited for them, and at 8:30 three were left. Won at 11:47 with 4 probes lost. One game, and a person flies better than
our practice Zerg.

**Lurkers** that walk at us lose: 37 stalkers beat 6 of them with 18 hydralisks, 8 roaches and 40 zerglings 4 times out of 4, and so do 27
stalkers with 3 colossi. Dug in they are about even at the same cost (0.9 to 1.1 killed per 1 lost), with an observer there. The fight
forecast sees that and stays out. 14 of 139 Zergs in our replays built a lurker den.

**A Zerg that never leaves home** (`turtle` in `tools/zerg_lab.py`): 75 drones, crawlers at every outer base, six lurkers dug in behind
them by 8:00, and brood lords wanted by about 12:30. We won all three games before those came, but the first attack always walked into
lurkers nobody could see. The lurker den stood at 7:10 to 7:20, the attack left at 7:29 to 8:25, and the first observer was out at 8:03 to
8:47, or hung over our own base. In the ladder game against WITHOUTNUMBER that took us 20:33, the observers were 25 to 48 cells away from the
first attack.

Now:

- Once we have seen a hydralisk den, the robotics facility comes from 6:00 on, and the first observer was out at 7:08 to 7:21.
- Once we know of lurkers, no attack leaves without an observer, for two minutes at most (`BULWARK_LURKER_EYES`).
- If we have only one observer, it goes along whenever more than half of the army attacks (`BULWARK_EYES_WITH_MOST`), against every
  race, except when they have Dark Templar or Banshees: then it stays at our bases, unless hidden units beat an attack before. In a first
  version it stayed at home: an attack that had killed 5,175 for 700 met three lurkers, went home blind and lost 3,150 on the way.

One game each, same maps and seeds:

| Map | Killed and lost by 9:30, before | now | Won at, before | now |
| --- | --- | --- | --- | --- |
| Torches | 3,975 for 4,825 | 6,175 for 1,800 | 12:25 | 10:58 |
| Persephone | 4,200 for 3,900 | 7,050 for 1,650 | 12:39 | 11:04 |
| Ultralove | 4,750 for 2,150 | 7,625 for 2,975 | 10:52 | 10:52 |

All three first attacks left at 8:25 now, up to a minute later than before. While the only observer is away, something invisible at one of our
bases calls it back. At its speed that takes 20 to 35 seconds from the bases these attacks went to. From 8:00 on we want two of them.

## The first ladder game with all of it

TYPHON (Ultralove, 2026-12-24, match 5229771, our version of 05:16 UTC), won at 16:55. At 9:15 we had an army of 7,275 against 4,200 and still
lost 1,900 for 975 in the next 20 seconds: the stalkers kept their distance while 19 zealots and a colossus fought alone. The bot of two hours
later plays that fight on with everybody closing in, and kills 5,200 for 2,350 lost (three runs of three, 45 seconds, `tools/restage.py`).

**Half of an attack called home by one zergling.** Played on from 9:05 instead, another thing went wrong every time. Our 43 units meet their army 30
cells from our third base and are winning, when a single zergling comes near that base. It counts for their whole army, because all of it was seen
within 30 cells of it (a rule for armies that arrive behind their first few units). So 15 units leave the fight as a guard, then the attack is
called off and a nexus recalls 23 more.

Now enemies within 15 cells of our attack count as fought, and if they are worth more than those behind the raid, the raid is only what we see at
our base (`BULWARK_FOUGHT`).

| 60 seconds from 9:05, six runs each | Before | Now |
| --- | --- | --- |
| Attack called off, half of it recalled | 6 of 6 | 0 of 6 |
| Lost / killed per run | 3,025 / 5,280 | 2,810 / 6,150 |
| Killed per 1 lost | 1.75 | 2.19 |

## Full practice games

`tools/zerg_lab.py` plays a Zerg that follows the build orders, drone counts and attack times of opponents we met. It is simple (no
surrounds, no burrow), so every attack wave gets 40% free units. With that, the bot of that morning lost to the copy of Enyo's
roach flood the way it did on the ladder. A game counts as won or lost when one side has less than 40% of the other's army and
workers at 14:00, or is dead before.

Same map and seed for both, won / open / lost:

| Practice Zerg | Games each | Bot of that morning | This plan |
| --- | --- | --- | --- |
| Roach flood (Enyo) | 2 | 0 / 1 / 1 | 2 / 0 / 0 |
| Roach timing attack | 2 | 2 / 0 / 0 | 2 / 0 / 0 |
| Roaches, then hydralisks | 2 | 2 / 0 / 0 | 2 / 0 / 0 |
| Zergling opening, then everything | 2 | 0 / 0 / 2 | 0 / 1 / 1 |
| Zerglings, then hydralisks | 1 | 0 / 1 / 0 | 0 / 1 / 0 |
| Zerglings and mutalisks | 1 | 0 / 0 / 1 | 0 / 0 / 1 |
| All | 10 | 4 / 2 / 4 | 6 / 2 / 2 |

We killed 2.47 per 1 lost instead of 1.97 and lost 45 probes a game instead of 57. Nearly all of the gain is against roaches. **Ten games
are a lean, not proof.** In six of them the plan still differed in small things (phoenix guards, robotics). The ladder decides.

## A hard exam

`python tools/zerg_lab.py --bonus 1.0` gives every attack wave twice its units. One game each, version of 07:12 UTC:

| Practice Zerg | Map | Result |
| --- | --- | --- |
| Roach timing attack | Torches | won at 10:01 |
| Roach flood | Magannatha | won at 10:35 |
| Zergling opening, then everything | Ley Lines | won at 12:13 |
| Roaches, then hydralisks | Incorporeal | about even at 14:00 |
| Zerglings and mutalisks | Persephone | lost at 9:27, broken by 110 to 180 zerglings from 6:45 on |
| Zerglings, then hydralisks | Pylon | lost at 11:43, broken by 123 zerglings and 41 hydralisks at 8:00 |

The usual 40% for zerglings and mutalisks: won at 10:37 and 11:37, lost once at 14:19 (31 probes gone at 7:30, while the army walked from base to
base). So the weak spot is a swarm of zerglings before the first colossus is out. What we tried against it is in the next section.

The two lost games once more with the version of 13:36 UTC: zerglings and hydralisks won at 10:37 (17,750 killed for 4,050, no probe lost), zerglings
and mutalisks lost again at 10:34, and on Torches at 10:24. Both times 180 to 200 zerglings stood at our bases at 7:00. A Zerg that pays for all
of its units had 100 at most by then, in all of our practice games.

**A Zerg that plays like a good human** (`macro_max`): three bases by 2:20, 70 drones at 6:00, only defends, and wants to attack once it is full, at
8:20 and again at 11:30. No free units. Its first attack, 4,800 to 4,950 worth of army, ran into 7,600 to 8,800 of ours. By 9:00 it had lost 5,350 to 7,975 for 700 to
1,550, we were at its bases, and won all three games at 10:21, 10:41 and 11:38.

**A Zerg that attacks everywhere at once** (`pincer`): the same one with 24 to 48 more zerglings that run into our mineral lines in groups of 12. They
come every 40 seconds from 6:30 on if a base stands empty, together with the attack of their army, and as soon as ours has left home. They always know
where our units are, which is more than a human knows, walk round them, kill probes, and run on to the next base when more than three units arrive.
Won on all three maps: Torches 10:22, Ultralove 11:34, Persephone 11:42. The 33 groups killed 0, 6 and 2 probes, and every one of them was dead within 42
seconds.

On Ultralove a nexus fell at 8:42 while 48 of our units stood about 20 away, worth almost twice as much as what shot it. Our army keeps its distance from short-ranged
units because they come to us anyway (`JUDGE_CLOSE_IN_SHORT`), and these stayed at the nexus. We played that moment on three times with a rule that goes in once
a nexus loses 50 hit points a second, and three times without: killed minus lost 4,225 and 4,175 on average, and the nexus fell all six times. Dropped. Shooting
from a distance had killed 5,200 for 1,075 in the real game, which is worth a nexus.

**A Zerg that never takes a bad fight** (`patient`): `pincer` again, but its army walks to the base with the fewest of ours around it, and leaves as soon as
more than 1.15 times its own worth is near. Won on all three maps: Ultralove 9:35 (6,400 killed for 450), Persephone 9:47 (8,625 for 1,150), Torches 10:54
(8,750 for 650).

**Swarm Hosts** are a well-known way to beat Protoss. In our test client one costs 100 minerals and 75 gas and sends two locusts every 43 seconds. A locust has 50
hit points, does 23 damage a second from 3 away, and is gone after 19 seconds. `hosts` in `tools/zerg_lab.py` makes twelve of them, shells the base with the fewest of
ours from 18 to 22 away, and walks home before we come. All six games were won:

| Version | Map | Won at | Killed and lost | Probes lost |
| --- | --- | --- | --- | ---: |
| before | Torches | 10:40 | 12,875 for 2,400 | 0 |
| before, without our early attack | Ultralove | 10:40 | 13,400 for 1,575 | 10 |
| before, without our early attack | Persephone | 12:00 | 16,850 for 1,625 | 5 |
| now | Torches | 11:48 | 16,450 for 2,525 | 1 |
| now, without our early attack | Ultralove | 10:54 | 14,375 for 2,475 | 0 |
| now | Persephone | 11:08 | 15,325 for 1,400 | 1 |

Twelve hosts are 2,100 resources and 36 supply that its army lacks when our attack comes. But the defence had a hole. Locusts cost nothing, and everything in the bot
that counts in resources took them for nothing: one single stalker went to help a base with 24 locusts in it while 29 units stood elsewhere, and at 6:00 the rush defence sent 25
probes to fight them. Now a locust counts 100 for the defence of our bases (`BULWARK_LOCUST_WORTH`, 0 is the old rule), nobody comes home from an attack for
them, and probes leave three seconds earlier than for others.

To measure that, `salvos` lets 8, then 12, then 16 hosts appear out of nowhere every 43 seconds, whatever we do, with the army of `macro_max` beside them. Our early attack
was switched off. Two games of 11:40 for each version, one run each:

| | Before | Locusts count | and probes leave earlier | and the two bugs below |
| --- | ---: | ---: | ---: | ---: |
| cost of one salvo (probes, buildings, army) | 1,080 | 920 | 922 | 972 |
| the first four salvos of both games: probes lost | 61 | 55 | 24 | 36 |
| nexuses lost to salvos, both games | 4 | 6 | 4 | 7 |
| army lost, both games | 13,800 | 8,350 | 11,075 | 14,100 |

So it is a little better at first and no better later. By its numbers a salvo of 24 locusts kills a nexus in four seconds, and once the probes have left it has nothing else to
shoot at: in one salvo at our last base 35 probes died within 11 seconds, and the nexus didn't lose a hit point. The army was 45 away then and needed ten seconds to come.

Watching these games showed two bugs that have nothing to do with locusts. With one base left that is not our main, the army waited on the ramp of the dead main, 45 away from the
only nexus (`Army.rally_point`). And "meet first, then fight" sent 29 units away from enemies that can't hurt anybody (`Regroup._look`).

**The best bot of the ladder is a Zerg.** Atlas has 1,404 wins and 105 losses, and a rating of 2,381 (ours: 1,694, both on 2026-12-24). In three of its
wins over Protoss bots it had 86 to 92 drones at 6:00 behind 17 to 23 zerglings and 5 to 7 queens, and at 8:00 seven or eight hatcheries and 51 to 142
zerglings with about ten flyers or hydralisks. `atlas` in `tools/zerg_lab.py` follows that build order. It also makes nothing but army from the second our attack
leaves home, as somebody with an overlord on our road would. One game each:

| Practice Atlas | Ultralove | Persephone | Torches |
| --- | --- | --- | --- |
| our early attack leaves at 6:20 to 7:08 | won 10:04 | won 12:01 | won 11:45 |
| the same, and it stops drones as soon as we leave | won 11:14, 9,600 killed for 550 | won 11:44, 13,050 for 1,625 | won 11:24, 9,475 for 1,025 |
| our early attack switched off: 80 to 110 zerglings at 8:00 to 9:00 | won 12:26, 12,675 for 2,125 | won 11:57, 16,350 for 3,775 | won 12:42, 19,650 for 5,475 |

Copies of its army and economy from three replays (`tools/ghost.py --copy Atlas`) lost too, 15,350 to 22,475 killed for 650 to 1,850. All of these are
simpler than the real bot: they attack-move, without a surround and without leaving a lost fight early.

**The live game** (5.0.17) differs from the version we test on (4.10) in ways that should not change this plan: colossi do the same damage to
zerglings, hatcheries cost less and give more supply, larvae come a little faster, and carapace upgrades cost more. Not tested, only read in the
patch notes.

## Tried and dropped

- **Zealots, immortals and colossi stay with the stalkers in an even fight**, going only for enemies a stalker can reach too (our
  first idea after the game against TYPHON). In 58 of our ladder fights with at least five zealots, staged at a distance all the time, that
  was a little worse: 2.18 killed per 1 lost instead of 2.35, better in 9, worse in 18. Zealots in front take the hits.
- **Stalkers from spare gas in a zergling flood:** TYPHON's 23 zerglings stayed at home while we made 20 zealots until 6:30, with 300 gas in the
  bank. Stalkers from the sixth or from the ninth zealot on left less army at 6:30 in all six practice floods (2,390 to 3,240 against 3,140 to
  3,950), and the gas stayed in the bank anyway: minerals are what we are short of then.
- **Better ways to stand against a swarm of zerglings.** The hard exam above broke us with 110 to 180 speedlings at 6:45. 25 Blink stalkers in
  the open beat 110 of them 4 times out of 4 and 150 not once, and everything we tried instead was the same or worse. Four fights each unless noted:
  - *Stand and shoot* instead of stepping back while reloading: 110 beaten just as often, 150 never, with 17% of the zerglings left either way.
  - *A tight ball round the middle of the army:* 1 of 8 against 110.
  - *Standing in the mineral line*, where they can't come from every side: 0 of 4 against 150, 0.35 killed per 1 lost. The bot's own micro on the
    same spot in front of the nexus: 0.76.
  - *Adepts with Resonating Glaives, zealots with +1 weapons, or half stalkers and half of these*, for the same minerals: 110 beaten, 150 never.
  - *A swarm that runs in as many small groups counts as one army, and nobody leaves the big fight for a part of it.* In a lost practice game 31
    small squads left the army within 40 seconds, so this looked like the reason. Nine floods played on from the same moment: 1.40 killed per 1
    lost instead of 1.78, worse in seven. The squads are right.
  - *Archons do help:* 22 stalkers and 2 archons beat 150 three times out of four, 20 and 4 always, and in the floods of 9:30 four archons do almost
    what two colossi do. But by 6:50 the gas that lies unused (200 to 400 from 5:00 on) pays for the archives and one archon, and from 7:30 on
    nothing is left over. Colossi stay the plan.
- **Flyers first** (Stargates at 4:15 to 5:40): won against roaches, but the first zergling flood met 14 stalkers instead of 28 and
  the game was lost twice out of two.
- **Stalkers only, no flyers at all:** strong until about 10:00, then the gas stayed in the bank. Against the roach flood we were
  behind at 14:00, with a Stargate we had won by then.
- **Carriers sooner against mostly zerglings** (first Stargate at 5:50 instead of 7:30, from 16 zerglings seen): one quick game was lost,
  the other took more than 14:00 to win instead of 11:23. The first Carriers still came after the first floods, at 11:30.
- **Carriers always 11.5 away:** see above.
- **Void Rays that keep away from groups of hydralisks:** no difference.

