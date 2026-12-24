# Against real Masters Zergs

Our practice Zergs copy ladder bots, builds from the web, or our own idea of a good human. This note checks them, and our bot, against people.

## Where the numbers come from

Blizzard publishes ladder games between people for AI research. The first pack of patch 3.16.1 (summer 2017) has 64,395 of them, with the rating of both players:
817 Zerg against Protoss games where both had 4,700 or more, which is the top 10% of the pack and about Masters. The pack has no unit counts, so
the old game client has to play each recording. For 110 of these games, in random order, we wrote down every five seconds what the Zerg had and where his army was, plus each
building and the birth of each fighter.

It is an old patch: mothership core with photon overcharge, no shield batteries, other unit costs here and there. Games start with 12 workers like today. So the sizes and times below
are a yardstick, not a copy of what a Masters Zerg does in 2026.

The replays stay out of this repository, because Blizzard's license is for research with them, not for handing them on. How to get and read them, and lists for all three
matchups, are in the project files (`human-games/README.md`).

## What a Masters Zerg has

| Time | Games | Drones, middle and top 10% | Queens | Army: middle | top quarter | top 10% | biggest | Ours |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3:00 | 109 | 24, 26 | 2 | 100 | 100 | 300 | 500 | 175 |
| 3:30 | 108 | 28, 33 | 2 | 125 | 200 | 400 | 950 | 480 |
| 4:00 | 106 | 33, 38 | 2 | 150 | 250 | 450 | 1,200 | 950 |
| 4:30 | 103 | 37, 44 | 3 | 150 | 350 | 725 | 1,150 | 1,650 |
| 5:00 | 100 | 41, 52 | 3 | 250 | 600 | 900 | 1,200 | 1,950 |
| 5:30 | 96 | 44, 56 | 3 | 500 | 725 | 900 | 1,950 | 2,700 |
| 6:00 | 94 | 49, 62 | 3 | 500 | 825 | 1,100 | 2,400 | 3,200 |
| 7:00 | 85 | 56, 67 | 3 | 825 | 1,400 | 2,025 | 3,700 | 5,200 |
| 8:00 | 79 | 62, 75 | 3 | 1,925 | 2,950 | 3,675 | 4,875 | 7,700 |
| 9:00 | 69 | 63, 78 | 4 | 2,850 | 4,300 | 5,500 | 6,875 | 8,900 |
| 10:00 | 58 | 65, 80 | 4 | 3,825 | 5,425 | 6,850 | 7,350 | |

"Ours" is our army in practice games with the version of 15:31 UTC on 2026-12-24. Their queens are extra. From 4:30 on we have more than the biggest army of that minute in
nearly every game, and at 8:00 four times the middle one: a human Zerg makes drones for as long as he can.

The Protoss in 48 of these 817 games, next to our bot:

| Time | Probes: middle, best quarter | Ours | Army: middle, best quarter | Ours |
| --- | ---: | ---: | ---: | ---: |
| 4:00 | 35, 37 | 38 | 350, 550 | 950 |
| 5:00 | 40, 44 | 49 | 900, 1,100 | 2,080 |
| 6:00 | 46, 51 | 59 | 1,150, 1,625 | 3,380 |
| 7:00 | 51, 62 | 64 | 1,775, 2,225 | 5,530 |
| 8:00 | 58, 66 | 64 | 2,800, 3,550 | 7,580 |
| 9:00 | 59, 67 | 64 | 3,250, 5,200 | 7,580 |
| 10:00 | 62, 68 | 63 | 4,000, 5,375 | 8,910 |

So making more is not our problem against people. What they do with less is.

## A flood of zerglings from three bases

The bot reads a flood from the number of zerglings it knows, but only while the Zerg has at most two bases, because no bot on the ladder ever flooded us from three.
People do. Of 103 recorded games that lasted 4:30 or longer, 21 had an attack by 16 or more zerglings (or as much worth) from three bases before 5:30.

A copy of one of them (24 zerglings at 4:00, 70 made by 5:16) met our bot as it was on Incorporeal, Torches and Pylon. On Torches our phoenix saw all 24 at 4:00, the bot read "greedy" and
started its third nexus at 4:02. On Incorporeal it lost nine units, that nexus and seven probes, and stood at 39 probes and two stalkers at 5:30.

Now from 3:15 to 5:00 a Zerg with three or more bases floods us too, if we know of 12 zerglings (until 3:30), 14 (4:00), 16 (4:25) or 20 (5:00) (`flood_from_three` in
`bot/build_read.py`, `BULWARK_FLOOD_THIRD=0` is the old rule). The probe scout stays out until 4:10 for that. The read ends 40 seconds after we last knew of so many. The answer is the one for
floods from two bases: zealots, pylons that shut our natural's entrance (`bot/gate.py`), and no third nexus until we have the army.

Would that be right for people? On the 103 recorded games, with the real number of zerglings, it rings 23 times:

| | Games |
| --- | ---: |
| an attack worth 400 or more (16 zerglings) at the enemy's bases within 90 seconds | 18 |
| a smaller one | 3 |
| nothing came | 2 |
| such an attack from three bases without an alarm (mostly roaches) | 3 |

Seven recorded floods against the bot without and with the new rule, one game each, until 5:30. Army killed and lost, probes lost, and what we had at 5:30:

| Recording, map | Before | Now |
| --- | --- | --- |
| b459997d, Incorporeal | 1,500 for 1,500, 7 probes; 39 probes, army 350 | 1,375 for 0, 1 probe; 47 probes, army 2,400 |
| b459997d, Torches | 1,400 for 700, 0; 47, 1,114 | 1,275 for 100, 0; 50, 2,269 |
| b459997d, Pylon | 1,325 for 1,175, 2; 50, 1,227 | 1,650 for 0, 0; 54, 2,146 |
| bb6b434b, Incorporeal | 0 for 0, 0; 46, 3,150 | 0 for 0, 1; 48, 3,075 |
| 963e5d7b, Ultralove | 700 for 500, 1; 47, 2,051 | 750 for 0, 1; 52, 2,402 |
| 3b167c4d, Ley Lines | 475 for 650, 0; 55, 1,925 | 500 for 0, 1; 53, 2,522 |
| d093f888, Magannatha | 775 for 450, 3; 41 at 5:00, 1,350 | 950 for 0, 1; 50, 2,501 |

The alarm rang between 3:45 and 3:53 and the entrance was shut between 3:52 and 4:02, a few seconds before the zerglings came. The copies attack the wall once they find no way in.

What a false alarm costs is not measured well: in two recorded games with many zerglings that stayed home the rule rang once, at 4:59, after our third nexus had been started, and changed
nothing. Rung at 3:45 for nothing it holds the third nexus back until our army is twice as big as the zerglings we know, about a minute.

**What was wrong with it.** For its first hour and a half the rule also rang when 8 zerglings were on their way, the bar for floods from two bases. That part had never been checked. On the
recorded games it rang 25 times and an attack worth 400 followed 6 times: people send eight zerglings out to look around. In a practice game nine of them, which never attacked, shut
our entrance at 4:53 while our third nexus was already being built outside. From 5:20 to 7:45 up to 21 probes stood behind the pylons, 65 probes brought in 2,050 minerals a minute
instead of 2,900, and at 9:00 the Zerg was ahead. That part is gone, and the entrance opens sooner (`research/early-rushes.md`, "Shutting the entrance"). The same game now:

| At 7:30 | Our army | Theirs | Drones | Killed for lost |
| --- | ---: | ---: | ---: | --- |
| before | 3,073 | 3,450 | 63 | 2,550 for 1,575 |
| now | 4,245 | 0 | 29 | 5,375 for 1,550 |

## The biggest attacks for their time, played against our bot

`tools/zerg_lab.py --human FILE --one KEY MAP SEED` replays a recorded game against our bot: the same buildings, drones, upgrades and fighters at the same times, and the same
attacks. When we kill drones, it gets fewer units from then on, as the person would. The copy only attack-moves, tears down a wall that keeps it out, and goes home when an
attack has failed. One game each, with the version of 15:31 UTC:

| Recording | What the person did | Map | Result against the copy | Killed for lost | Probes lost |
| --- | --- | --- | --- | --- | ---: |
| 2000fe49 | pool at 0:46, attack worth 1,000 at 3:55 | Pylon | won 6:57 | 1,825 for 550 | 1 |
| 3b167c4d | attack worth 1,000 at 4:20 | Ley Lines | won 8:27 | 3,650 for 1,650 | 0 |
| a453f1b8 | pool at 0:51, attack worth 1,200 at 3:45 | Persephone | won 8:49 | 2,100 for 300 | 2 |
| 6adeace8 | two bases, attacks worth 1,025 at 3:15, 1,350 at 6:00, 1,625 at 7:45 | Torches | won 8:51 | 3,225 for 2,400 | 1 |
| 963e5d7b | attacks worth 1,075 at 3:50, 1,475 at 7:10 | Ultralove | won 8:52 | 5,100 for 1,700 | 1 |
| b459997d | attack worth 900 at 4:30 | Incorporeal | won 9:12 | 2,025 for 1,500 | 7 |
| d093f888 | attacks without a pause from 3:45 to 10:20 | Magannatha | won 10:00 | 6,300 for 975 | 3 |
| f72ff8b2 | pool at 0:22 | Torches | held, 58 workers against 12 at 8:00 | 550 for 0 | 2 |
| c18cb46f | pool at 0:18 | Ultralove | held, 57 against 13 at 8:00 | 1,675 for 275 | 2 |
| 71155127 | pool at 0:25 | Persephone | won 7:05 | 1,500 for 400 | 2 |
| 30c84947 | pool at 0:19, attack worth 1,075 at 4:45 | Pylon | 64 workers against 10 at 8:30 | 2,425 for 950 | 2 |
| 431f81c5 | drones, attack worth 4,325 at 7:50 | Magannatha | 64 against 28 at 6:30 | 300 for 475 | 0 |
| 38c9c831 | drones, attack worth 5,925 at 8:30 | Ley Lines | 64 against 18 at 7:00 | 650 for 0 | 0 |
| 4e31f85b | drones, attack worth 2,800 at 5:50 | Ultralove | 55 against 42 at 6:30 | 1,325 for 0 | 15 |

The last four games were cut short by a mistake in the practice Zerg (fixed since); in the last three our first attack was in their bases before their big one could leave.

The last line is the weak spot that is left: at 5:22 fourteen of our fifteen units went out for the first attack, at 5:35 sixteen zerglings ran in, and probes had to fight them.

A pool before the first overlord is common among people: 13 of 109 games, and the Zerg won 9 of them. Against our bot the copies got two probes each.

Two cheeses that people share online right now, played by our own practice bots: Swarm Hosts from one base out of nydus worms (`worm_hosts`, three games, no danger: our units shoot every worm before it
opens), and a hatchery beside our natural with five spine crawlers (`spines` in `tools/rush_lab.py`, held three times out of three with 2, 0 and 1 probes lost).

## What beats a Zerg who makes only drones

People again, this time what the Protoss did. 269 games of the same pack (both players 4,700 or more) that lasted at least 4:45, by what the Protoss had at that time.
Protoss won 52% of them.

| At 4:45 | Games | Protoss won |
| --- | ---: | ---: |
| 1 to 3 gateways | 182 | 52% |
| 4 or 5 | 68 | 46% |
| 6 | 4 | 75% |
| 7 or more | 15 | 80% |
| 0 to 3 Adepts made | 201 | 49% |
| 4 or more | 68 | 60% |

172 times the Zerg was greedy: three bases, at most 12 zerglings, no Roach. Against him:

| The Protoss had | Games | Won | Of the wins, before 10:00 |
| --- | ---: | ---: | ---: |
| 4 or more gateways, or 4 or more Adepts | 88 | 58% (+-5) | 12 of 51 |
| anything else | 84 | 43% (+-5) | 1 of 36 |

So an early attack is the better answer to such a Zerg, on average, but no sure win: with 80% the many gateways stand out, and that is 15 games. Most of these were Zealots with
Charge from 5:30 on, not Adepts. Two things these numbers do not say: our normal plan has four gateways at 4:36 as well, so it belongs to the better half; and whether our bot does as
well with it as a person, who walks two groups at once.

**When does he have something to stop it?** Of 110 recorded Zergs 68 had begun a third hatchery by 3:25 and had at most six zerglings then, and neither a Roach Warren nor a Baneling Nest.
By 5:00 60 had one of these two buildings. At 5:30 the middle one had 45 drones, 16 zerglings and 3 queens, and no Roach.

**Where are his drones?** Our bot attacks when its scout has seen at least two bases, at most six zerglings and no Roach Warren by 3:25. 74 of the 110 recorded Zergs were like that. At 5:20, when our
first group gets there, 71 of these games were still going:

| Drones, on average | 5:00 | 5:20 | 5:40 |
| --- | ---: | ---: | ---: |
| his main | 17 | 17 | 18 |
| his natural | 16 | 16 | 17 |
| his third base | 7 | 8 | 10 |

The third base had fewer than 5 drones in 27 of the 71 games at 5:20, and the most of the three in 6. The middle one of these Zergs had 10 zerglings and 3 queens then, and 9 of the 71 had a Roach.

What the bot makes of it is in [atlas.md](atlas.md#against-other-zergs): the attack that beat Atlas, once our scout has seen that he has nothing to hold it.
