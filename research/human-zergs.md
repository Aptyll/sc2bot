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

The Protoss in 48 of the same games, next to our bot:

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

Now from 3:15 to 5:00 a Zerg with three or more bases floods us too, if we know of 12 zerglings (until 3:30), 14 (4:00), 16 (4:25) or 20 (5:00), or if 8 are on their way (`flood_from_three` in
`bot/build_read.py`, `BULWARK_FLOOD_THIRD=0` is the old rule). The probe scout stays out until 4:10 for that. The read ends 40 seconds after we last knew of so many. The answer is the one for
floods from two bases: zealots, pylons that shut our natural's entrance (`bot/gate.py`), and no third nexus until we have the army.

Would that be right for people? On the 103 recorded games, with the real number of zerglings, it rings 23 times:

| | Games |
| --- | ---: |
| an attack worth 400 or more (16 zerglings) at the enemy's bases within 90 seconds | 18 |
| a smaller one | 3 |
| nothing came | 2 |
| such an attack from three bases without an alarm (mostly roaches) | 3 |

@@FLOODS@@

@@FALSE@@

## The biggest attacks for their time, played against our bot

`tools/zerg_lab.py --human FILE --one KEY MAP SEED` replays a recorded game against our bot: the same buildings, drones, upgrades and fighters at the same times, and the same
attacks. When we kill drones, it gets fewer units from then on, as the person would. The copy only attack-moves, tears down a wall that keeps it out, and goes home when an
attack has failed. One game each, with the version of 15:31 UTC:

@@GAMES@@

A pool before the first overlord is common among people: 13 of 109 games, and the Zerg won 9 of them. Against our bot the copies got two probes each.

Two cheeses that people share online right now, played by our own practice bots: Swarm Hosts from one base out of nydus worms (`worm_hosts`, three games, no danger: our units shoot every worm before it
opens), and a hatchery beside our natural with five spine crawlers (`spines` in `tools/rush_lab.py`, held three times out of three with 2, 0 and 1 probes lost).
