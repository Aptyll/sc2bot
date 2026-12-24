# Beating Atlas

Atlas is the best bot on the AI Arena ladder (a Zerg, about 2,380 Elo, we have about 1,700). Our first eight games against it were lost, at
9:39 to 15:05. The next three were won, at 9:46, 9:42 and 9:39, with the Adept attack below. This page is what its recorded games say, and
what we do about it. Started 2026-12-24.

## What it does

From 1,476 games that Protoss bots played against it since October. They won 113 of them.

| Time | Atlas |
| --- | --- |
| 0:41, 1:03, 1:09, 1:36 | second hatchery, extractor, spawning pool, third hatchery |
| 2:31 to 3:57 | five queens |
| 3:00 | 28 drones and 9 to 25 zerglings by 4:00 |
| 3:38 | zerglings have their speed |
| 6:00 | 68 drones, 7 queens, zerglings worth 775 to 1,325 in our games |
| 7:10 | raids on several bases at once begin |
| 7:30 | 85 to 88 drones, we never have more than 66 probes |
| 10:00 | 70 zerglings and 20 hydralisks |

- **What its drones do when we come:** they don't leave the base. They stay within 16 steps of the hatchery, in a crowd of 6 to 13, and keep 5
  to 9 steps away from the closest Adept (seven recorded Adept attacks). An Adept walks 3.5 steps a second, a drone 3.94, a shade 5.6.
- **What its zerglings do then:** they hunt our small groups on their way first. In our game 40 of them caught packs of 3 to 5 Adepts one
  after the other while our 11 at its third base met nobody.
- **When it fights:** it goes in once it has about three zerglings for each of our Stalkers near them (a queen counts as four). Under two
  it never does. It circles 10 to 14 steps away and lets its bases die.
- **Its third base** is always on the same spot (all but 12 of 420 games, table in `bot/four_gate.py`), and its first two overlords always
  fly the same ways: over our natural by 2:00, near our third base around 3:00 to 3:30.

## Why we lost

From 6:00 to 10:00 we had more army in all five test games of 2026-12-24, and it never left home. But the lead is smaller than it looks: Atlas
has 7 queens from 6:00 on. With them its army was worth 2,000 to 2,550 against our 2,500 to 3,275 at 6:00 (1.0 to 1.5 times), and 2,650 to
4,325 against 3,000 to 4,950 at 7:00. Our guess of it was 10 to 40% too high. An early attack leaves only with 1.35 times the army they
will have 45 seconds later, so none left. By 10:00 its 88 drones had paid for more than our 66 probes.

What a lead is worth, from the recorded games: with 1 to 1.5 times its army at 6:00 (queens counted) a Protoss won 35 of 100 games when it
killed 600 or more of its economy in the next two minutes, and 3 of 100 when it didn't. With 1.5 to 2 times: 71 and 7.

## Who beats it, and how

- 186 of these games had an early army in its half by about 4:00. 10 were won: 8 of 15 by Xena (13 Stalkers from gateways on one base by 4:00, the third
  hatchery dead by 4:05, the second one by 5:05), 2 by a bot with nothing but Zealots.
- **Adepts.** Deimos won 22 of 77 games in October and November (0 of 22 in December, when it mostly played something else). With 14 or more
  Adepts at 5:30 it won 11 of 16, with 13 of them 5 of 11, with 9 to 12 only 4 of 19, with fewer 2 of 29. Resonating Glaives are ready at 5:07 to 5:50, the
  Adepts kill the drones first (from 47 at 5:30 to 24 at 7:00 in the won games), and the attack never stops. Atlas has nothing but
  zerglings and queens until 8:30, and an Adept with Glaives does about 20 damage a second to zerglings and drones, a Stalker 10.
- Aeolus won 12 of 69, 4 of them in December, with 60 to 105 Stalkers and 26 to 46 Adepts, 68 probes at 7:00 and 89 at 9:00.
- **Gas steal** (building on its geysers, something people do to each other too): one geyser taken is worthless, 1 win in 19 games, because
  since November its drone takes the other one a second later. Both taken before 0:53: 10 games in early November, 8 won, and in 7 of them it
  never built its spawning pool. In the only later one its zerglings had their speed at 4:39 instead of 3:38. Its author keeps working on
  it, so the first part is probably repaired by now.

## The Adept attack (`bot/glaives.py`)

Against Atlas from the start of the game, against others see below. Two bases, 38 probes, and nothing but Adepts with Resonating Glaives until 6:00. It is Deimos's plan without
its Stargate and Void Ray, so the upgrade is done at about 4:15 instead of 5:15, and 16 Adepts are out at 4:40, which Deimos had at about 5:20.

- **16 leave together** at about 4:35, or 12 from 4:45 on. New ones follow in groups of eight. Before a group goes in, it waits for those who
  walk a few steps behind.
- **All on the same road.** Told only the goal, a group splits where two ways are about as long. On Magannatha that made two groups of eight,
  each of them turned round for the other, and they arrived 30 seconds late (one of twelve practice games there).
- **They go where most drones stand**, and shoot these first as long as there are few zerglings around, otherwise zerglings, drones, queens,
  buildings. When no crowd of drones is near for 1.5 seconds they go to the next base: third base, second base, main.
- **Then its buildings:** they don't leave its main before the spawning pool is dead, because without it there are no more zerglings. Once
  they have been at every base they tear down one hatchery after the other, the closest first. When all known bases are dead they look at the
  next closest places before the attack counts as over.
- **Shades.** Every Adept can send a shade that runs ahead for 7 seconds, and then the Adept stands where the shade is. The whole group
  does it every 11.5 seconds and leads the shades after the drones, so it lands in the middle of them. Just before the jump the bot counts
  drones and zerglings at both places and stays if it is worse over there.
- **Fewer than six on their own** go home and leave again with the next ones. Those who wait at home defend our bases meanwhile.
- **At 6:00** the normal game goes on: probes to 66, a third base, tech, our normal army. The Adepts that live fight on.

**First real match** (5231610, 2026-12-24, before the shades): lost at 12:17. 12 left at 4:20 and reached its third base at 4:56, where
nobody stopped them. At 5:20 we had 23 Adepts and that base had just died, against 39 zerglings and 47 drones. Then the bot took the attack for
finished, because it had not seen another base yet, and went home. Before that the group had shot at the hatchery for 20 seconds while 9
drones stood 11 steps away. Both are repaired, and that match is now one of the copies we practise against, with drones and zerglings that
behave as described above. The first jump lands among 4 to 16 drones there. Seven quick games against copies with all their queens: in five
of them the copy had at most 5 drones and less than 1,000 worth of army at 5:53 to 6:31, in two, both on Persephone, we were ahead at 7:00.

**First win** (5231611, 2026-12-24, 9:46 on Ley Lines). 16 Adepts left at 4:42, jumped into the third base at 5:15, into the second one at 5:38
and into the main at 5:58:

| Time | Its drones | Its zerglings and queens | Our Adepts |
| --- | --- | --- | --- |
| 5:15 | 53 | 44 and 6 | 26 |
| 5:20 | 35 | 47 and 6 | 27 |
| 5:40 | 30 | 42 and 6 | 32 |
| 6:00 | 24 | 37 and 5 | 33 |
| 6:20 | 6 | 42 and 6 | 32 |

We lost 9 of 39 Adepts until 7:40. Its bases fell from 6:53 to 9:15. That was slower than needed: from 6:17 on 22 Adepts hunted the last six
drones instead of tearing down buildings, the last seven waited at home for an eighth that was never made, and the attack counted as over at
7:32 although two far bases stood, because nobody had seen them. All three are repaired since.

**Second win** (5231612, 2026-12-24, 9:42 on Pylon), with these repairs. This time its zerglings didn't stay away: at 5:17 57 of them and four
queens went for our 16. Twelve seconds later eight Adepts and 16 zerglings were left, and the next eight Adepts were there. 46 drones at 5:05,
37 at 5:20, 2 at 6:20. Its three main bases were dead at 6:33, 6:49 and 7:04. In both matches none of the Adepts that jumped died in the
next six seconds (16 jumps).

**Third win** (5231613, 2026-12-24, 9:39 on Persephone, the map where practice went worst). The first 14 were at its third base at 5:07, at
the second at 5:24 and in the main at 5:40 without losing one. Its zerglings had gone for the nine Adepts that came behind them: eight of
these died, for 32 zerglings, while the first group shot 20 drones. Then everything it had came for the first group in the main: ten Adepts
died from 6:01 to 6:09, and 58 zerglings. 50 drones at 5:07, 11 at 5:56, 5 at 6:20, and 3 zerglings.

**Leaving later with more** (20 at about 4:46): six practice games each on three maps against copies that have 60 zerglings at 5:00. At 5:40 both ways
had killed about 12,900 worth, the 20 had lost 4,375 and the 16 7,000, but as many drones lived (35 a game), and both were done at about the
same time. The 16 have won two real matches, so it stays at that. Persephone is the hardest map for both.

The practice before the first match, against copies of recorded games of Atlas (its economy, its zerglings, its rule for when to fight), on all seven maps: 21 of 21
went our way. In 15 of them the copy had at most 5 drones and less than 1,000 worth of army at 5:22 to 6:51, which ended the game. Six
were played until its last building fell, at 9:04 to 11:16. In the hard ones it had 35 to 40 fast zerglings at 4:50, or turned every larva
into zerglings when we came (78 to 85 of them). Then the first 12 Adepts died for about as much as they killed, and the second group won.
**These copies were too easy:** `tools/zerg_lab.py` gave them drones and zerglings but no overlords, so none of their queens ever hatched, and
the real Atlas has six of them at 5:00. Repaired on 2026-12-24, after match 7. The attack below had looked good against them too.

## Against other Zergs

Since 2026-12-24 the same attack is played against any Zerg who has nothing to hold it with (`is_greedy` in `bot/glaives.py`, `BULWARK_GLAIVES_GREEDY=0` is the old way). Our probe scout
decides between 2:00 and 3:25: he has three bases, or it has searched at least half of his main for zerglings and found at most six, and nobody has seen a Roach Warren, a Baneling
Nest or a Roach. Until
then our normal opening buys nothing that the attack can't use, so it leaves at 4:30 to 4:56, at most 20 seconds later than a game played for it from the start. The match tag
`glaives_0227` says when it was decided (`glaives_0000` is Atlas). Against anybody else nothing changes.

**Where it goes first is different.** Atlas has 10 to 16 drones at its third base at 5:16, so the group begins there. Recorded Masters Zergs had 17 in the main and 16 at the natural at that
time, and 8 at the third base ([human-zergs.md](human-zergs.md)). So everybody else's natural comes first, then the main, then the third base. On all 14 maps the way to the natural is at most 24
steps longer, 7 seconds.

Why we think that it is worth it:

- **People:** in recorded Masters games an early attack wins more often against such a Zerg than anything else, 58% to 43% ([human-zergs.md](human-zergs.md)).
- **Copies of nine recorded Masters Zergs**, one game each. With the attack from the start all nine had at most 5 drones and less than 1,000 worth of army at 5:31 to 6:09. When our scout decides it chose the attack
  in five of the nine, and these five were at that point at 5:35 to 6:14. Our normal plan got one of the other four there by 8:00. In the other four the scout saw 8 zerglings
  (twice), early Roaches, or died.
- **A Zerg who knows the answer.** The textbook one is a Roach Warren as soon as he sees the gateways, then about ten Roaches in front of his zerglings. Four copies that see it coming at 3:30
  and put every larva into Roaches first got to that point at 6:21 to 7:49 when we attacked from the start, and three
  more games at 6:33, 6:44 and 7:39 when our scout decided. An Adept needs 17 shots for a Roach and two for a drone, so the group keeps
  shooting drones while they are in range (`_comes_first`), and jumps on.
- **If eight Roaches are known before we have left** he is the one who attacks. Then nobody leaves and the normal game goes on.

What it doesn't say: copies repeat what somebody else did against another opponent, and practice has looked good before each of our lost matches against Atlas.

## The Stalker attack that failed (`bot/four_gate.py`)

Two probes take both geysers in its main at 0:48 to 0:57. Three gateways on one base with 22 probes make 9 Stalkers by 3:40. A probe builds
a pylon out of its sight where new ones arrive. They go for the third base together and step back while their guns reload.

- **In practice** it killed 7,700 worth of units and buildings by 4:40 for 2,775 of ours, in six games on three maps.
- **In its only real match** (5231606, 2026-12-24) it lost at 9:39. One of the two probes came too late, so Atlas had gas, and its zerglings
  had their speed at 3:40. At 4:20 it had 34 of them, and by 4:40 our 12 Stalkers were 6. Our second base never came: three gateways took
  all the money that was being saved for it.
- **What stays from it:** staged fights in the open against slow zerglings show that stepping back works for Stalkers. With the bot's
  normal control 8 of them beat 28 zerglings once in four tries and 10 beat 36 once in four. When those with a loaded gun stand and shoot
  and the others walk away together once a zergling is within 7, they win every time, and 6.2 of 8 and 7.2 of 10 live.
