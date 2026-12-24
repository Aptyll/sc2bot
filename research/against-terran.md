# Colossi and immortals against Terran

Since 2026-12-24 two robotics facilities work without a break against Terran: four colossi first, then immortals and colossi
by turns (`bot/pvt.py`, `PVT_*` in `bot/config.py`, `BULWARK_PVT_ROBO=0` turns it off). The stalkers stay the core. Colossi
aim at the line that burns the most (`bot/lance.py`, `BULWARK_LANCE=0`).

Until 07:50 UTC that day immortals came first and the first colossus stood at about 9:00. The last section tells why that was
too late.

## Why

Of the nine ladder games against Terran that we did not win, four were long ones in which we were ahead at 12:00. In each,
33 to 46 stalkers at full supply stood against marines, marauders and tanks, with next to no splash, and one or two lost
fights later the lead was gone.

| Game | Our army at 12:00 | Their army at 12:00 |
| --- | --- | --- |
| v1 (lost 19:52) | 42 stalkers, 8 zealots, 1 colossus | 46 marines, 20 marauders, 6 tanks |
| LoveBuzz (lost 25:24) | 46 stalkers, 7 zealots | 39 marauders, 23 marines |
| Voltron (lost 35:29) | 33 stalkers, 14 zealots | 37 marines, 8 marauders, 4 tanks |
| PaperCuts (tie at 45:00) | 36 stalkers, 4 templar, 2 immortals | 22 marines, 21 marauders, 8 mines, 3 tanks |

The robotics facility was idle 78% of the time between 8:00 and 14:00. Storm, the splash the bot chose instead of colossi,
was ready at 10:20 to 12:10, after the fights that decided these games.

## Which units

Our biggest ladder fights against Terran, set up again with the same units on the same spots, once with part of the
stalkers swapped for other units of the same total cost. Both sides have one level of every upgrade. The enemy steps back
between shots and walks out of storms.

| Army (zealots always swapped for stalkers) | Fights | Killed per lost | Stalkers alone, same fights | Kills minus losses, against stalkers alone |
| --- | --- | --- | --- | --- |
| 18% colossi + 12% immortals, new aim | 13 | **1.87** | 1.35 | **+967 +-331**, better in 11, worse in 1 |
| 25% colossi, new aim | 13 | 1.70 | 1.35 | +694 +-401, better in 10 |
| 25% colossi, old aim (weakest unit in range) | 13 | 1.38 | 1.35 | +88 +-574, better in 7 |
| 15% high templar with storm | 12 | 1.57 | 1.32 | +462 +-553, better in 8 |
| 25% Tempests | 13 | 1.19 | 1.35 | -408 +-347, better in 5 |
| 25% Carriers | 5 | 0.94 | 1.02 | -313 +-817, better in 2 |
| 25% Void Rays | 5 | 0.75 | 1.02 | -1,340 +-1,491, better in 2 |

- Tempests looked best in the ladder games of other bots (2.5 times the kills of a stalker for the same cost). They don't
  hold up here: they stand behind, live long and collect kills, but they add too little damage to a fight at equal cost.
- In full games against copies of two ladder Terrans the first version had its first colossus out only between 9:35 and 10:50:
  the stalkers took the gas, and the bay stood behind them in the queue. Now the bay comes before more units once 44 army
  supply stands (7:03 and 7:16 in the same games, instead of 7:44 and 7:51), and the Templar Archives wait for three
  colossi. The first colossus now comes out at 9:00 to 9:05, and a facility waits 2 to 12 s for its next unit until the
  army is full at about 10:20. The warp prism that carries probes took a facility's place for 36 s right before the big
  fight at 10:00, so it waits for eight colossi and immortals.
- What this leaves out: the bay and the lance cost 600 resources once, colossi arrive one by one, and these fights are
  fights the ladder bots chose, not a masters player with ten Vikings. From 6 Vikings on the bot builds only immortals.

## A Terran who fights like a person

The built-in AI and the copies of ladder opponents only attack-move. `tools/bio_lab.py` is a practice Terran with 55 Marines,
15 Marauders, 6 Medivacs and 2 tanks at 8:30, Stimpack, Combat Shield and +1, who steps between two shots and shoots colossi
first. The push at 8:20 to 9:00 beat us in eight of nine games, and the ninth was even. The ones at 5:30 and 6:20 cost about as
much as they brought.

**Units.** The two armies of that moment, staged in the open at the same total cost, two rounds each. Share of the army that is
left:

| Our army | Ours | Theirs |
| --- | --- | --- |
| 30 stalkers, 6 zealots, 4 sentries, 3 immortals (what we had) | 0% | 32 to 34% |
| 2 colossi in place of 5 stalkers | 46 to 49% | 0% |
| 4 colossi | 49 to 52% | 0% |
| 6 high templar with storm | 62 to 71% | 0% |
| 2 colossi and 3 high templar | 68 to 71% | 0% |

Storm is as good, but the templar archives come behind twilight and the research takes 79 s, and a storm needs a good target.
So the bay starts at 5:08 to 5:34, right behind the first robotics facility, the second facility at 6:10, and the first four
units are colossi. Two or three of them stand at 8:00 and three or four at 8:40. The whole army is worth 3 to 8% less at 8:00 than
before. Paid with: the stargate for the phoenix guards waits for the second colossus (or 8:00, or a Banshee or Liberator), and so
does the lance. Against an army that is mostly tanks, Marauders and Cyclones immortals and colossi take turns from the start.
`BULWARK_PVT_SPLASH=0` brings the old numbers back.

**Everyone in one place.** Our two outermost bases are up to 70 cells apart on foot, 17 s. The push met 10 to 16 of our 40 units,
then the rest in small groups. Now everyone waits together while their army could be at one of the two bases before our other half
(`BULWARK_TOGETHER`, all races): where we have the same time left to both. An army that can still go either way finds us in the
middle, one that has chosen at the base it goes to. The first version went to the base they could reach first and only
looked at where most of their army had been seen last. Two early pushes then met an army on its way to the wrong base, or split a
moment before, because the bulk of the push was still remembered at home. Now the first few that walk towards us count
for everyone who had the time to walk there since we last saw them.

Army left at 9:20, ours / theirs, one game each:

| Version | Push at 5:30 | Push at 6:20 | The same again |
| --- | --- | --- | --- |
| First version | 1,300 / 1,725 | 4,350 / 1,000 | not played |
| Whoever could be there counts | 6,025 / 3,200 | 5,250 / 2,825 | 7,675 / 5,375 |
| and wait where both bases are in reach | 4,150 / 275 | 7,925 / 4,600 | 7,050 / 5,050 |

**Our own buildings in the way.** In one of those games all 44 units were there, but behind three gateways, a forge and three
pylons of ours, and squeezed out through a gap of two cells: 1 to 8 of them could shoot in the first six seconds, 2,400 lost for
300. Pylons at other bases stood on the side away from the minerals, which is the open side, and gateways that did not fit
in the main went next to them. On the eight ladder maps nearly all places beside such a pylon are in the army's way, and in 6 of 61
ladder games three or more big buildings stood there. Now they stand beside the way out (`bot/front.py`,
`BULWARK_CLEAR_FRONT`, all races).

The same three games after each step, at 10:40, killed and lost of all three together. Before the changes the two games that met
the push were as good as lost by 9:20 (the third I stopped before the fight):

| Version | Our army | Theirs | Killed | Lost |
| --- | --- | --- | --- | --- |
| Before, two games, at 9:20 | 2,600 to 2,775 | 4,000 to 4,250 | 6,575 | 14,125 |
| Colossi first | 4,800 to 7,450 | 375 to 2,575 | 22,900 | 24,425 |
| and everyone in one place | 6,575 to 9,225 | 0 to 4,175 | 20,200 | 16,675 |
| and no buildings in the way | 7,725 to 7,975 | 1,475 to 3,775 | 20,800 | 16,650 |

What this leaves out: one map, three games per version, and such games are not deterministic, so only the difference to
"before" is clear, not the one between the steps. The opponent gets its army on a fixed schedule, however well we do.
(The one with Vikings came later, see the last section.)

Seen on the way: at 8:30 an attack left with 26 units because they have four bases and we have three, although their army is as
big as that group. In five of nine games it was on its way when the push came, and turned round. (That rule belongs to
`bot/strike.py`, see `research/fight-choices.md`.) And the first contact stays our weak spot: in the first 12 seconds of these fights
15 to 40% of our units near the enemy can shoot, against 36 to 61% of theirs.

## The first contact

The same push again, now with everything above in place. In the first six seconds 45 to 50 of their 64 units have somebody in range, and
8 to 13 of our 30 that shoot. We lose about 2,000 more than they do in that time, and win it back later with colossi and new units.

**What was wrong around it.** Pictures of nine pushes, one every half second, showed four plain faults:

| Fault | Seen in | Now |
| --- | --- | --- |
| Nobody saw them come: three lookouts watched the road from the enemy main, their army came from the middle, and we saw it 3 cells before it hit us | 2 of 3 games | The first lookout stands on the road from where we last saw most of their army to where ours waits, 34 cells out, and the army faces along that road |
| A 4th nexus was begun at 8:17 to 8:27, and the whole army left its place for the middle between the bases, 5 s before contact | 3 of 3 | A nexus still being built moves nobody while their army could come |
| 19 of 38 units left for the first 12 of their 71, "a raid" | 1 of 3 | The first few of an army we wait for are no raid |
| On Torches two bases 37 cells apart counted as 76 apart for the whole game: the walking map was made while small mineral patches still closed the way | all games on Torches | It is made again once our probes have mined them away |

The longer colossus range now comes with the first colossus: it was done at 8:35 to 8:50, now at 7:56 to 8:21. Sentries cast Guardian Shield when
the first enemy is 3.5 cells from shooting instead of 1.5: the first shields were up 3 to 4 s after the first shots.

**How we stand and move made no difference.** Each of these was built, looked at in pictures and taken out again:

- A wide arc across their road, zealots in front, held until a third of our shooters had somebody in reach. It stood as planned in
  three whole pushes, and they still had 45 units in range and we 13: their ball meets one part of the arc, and the rest has to walk.
- Standing still or stepping forward while reloading, because stimmed marines are faster than a stalker that steps back: 9,275 killed for 11,650 lost and
  9,525 for 13,625 in three fights, against 9,475 for 10,275 as it was.
- Zealots that wait beside the stalkers until marines are 4 cells away: 8,400 for 11,750. They are worth more as the ones that get shot.

**190 fights in a row.** Whole games differ by 2,000 to 4,000 from one to the next, one replayed fight by 1,000 to 1,500, so none of the
above could have shown a small gain. A practice arena on Torches now plays such a fight every 12 seconds: our army waits in front of the third
base with everything researched, and 50 marines, 14 marauders, 5 medivacs and 2 tanks (5,800) walk in, stim and step back between shots.

| How we fight, 20 stalkers, 14 zealots, 4 sentries, 3 colossi (7,000) | Fights | Killed | Lost |
| --- | --- | --- | --- |
| as the bot does it | 27 | 4,950 | 4,660 |
| everybody just attacks | 9 | 3,070 | 7,000 |
| shooters stand still | 9 | 3,060 | 7,000 |
| step back only as far as needed | 27 | 3,720 to 4,150 | 6,450 to 6,890 |
| zealots only attack what our shooters reach | 27 | 4,640 to 4,740 | 4,800 to 5,060 |
| walk home while shooting, or the first few seconds of it | 36 | 2,740 to 4,060 | 5,260 to 6,980 |
| zealots wait behind the stalkers and go in last | 18, then 16 | 5,210, then 4,810 | 4,020, then 4,950 |

Nothing beats the full step back between shots that we have. The last line looked like a gain for 18 fights and was none in the next 16.

**What we bring does.** At 8:30 we are nearly full, so what counts is what a unit gives for its supply, not for its cost. The same push against
94 supply of ours:

| Army | Gas | Fights | Killed | Lost |
| --- | --- | --- | --- | --- |
| 34 stalkers, no zealots | 2,700 | 9 | 5,689 | 3,489 |
| 20 stalkers, 5 zealots, 6 colossi | 2,600 | 9 | 5,267 | 3,511 |
| 22 stalkers, 10 zealots, 5 colossi, no sentries | 2,100 | 9 | 5,289 | 4,231 |
| 14 stalkers, 14 zealots, 3 immortals | 2,000 | 9 | 4,978 | 4,531 |
| 24 stalkers, 14 zealots, no sentries | 1,800 | 9 | 5,111 | 4,778 |
| **20 stalkers, 14 zealots** (what we have at 8:20) | 2,000 | 9 | 4,797 | 4,656 |
| 14 stalkers, 14 zealots, 3 archons | 2,600 | 9 | 4,778 | 5,547 |
| 14 stalkers, 20 zealots | 1,700 | 9 | 4,136 | 6,053 |

(4 sentries and 3 colossi where nothing else is said.) Three replayed fights had said the opposite, but there 8 stalkers were swapped for 14
zealots, the same money and 12 more supply. The rule built on that ("zealots after 16 stalkers") made our army smaller in three whole
pushes and was taken out again.

And what is one more unit worth before we are full? Again killed and lost, 9 fights each:

| Army | Supply | Killed | Lost |
| --- | --- | --- | --- |
| 20 stalkers, no zealots | 66 | 4,203 | 4,642 |
| 20 stalkers, 7 zealots | 80 | 4,711 | 4,903 |
| 20 stalkers, 14 zealots | 94 | 4,908 | 4,581 |
| 27 stalkers, 7 zealots | 94 | 5,489 | 4,181 |

A zealot on top brings about 55 (killed minus lost), a stalker on top 210. Zealots are still the best use of minerals that no gas goes with, and
six geysers give 1,000 gas a minute from 6:15 on, all of it spent. But the last 40 supply is worth waiting for: from 160 on the gateways
make no more zealots unless units are dying (`BULWARK_PVT_ZEALOT_SUPPLY`).

The second forge comes at 5:20 instead of behind the gateways at 7:29 to 8:36, so that armor 1 is done by the time of the push
(`BULWARK_PVT_SECOND_FORGE`).

## The push at 6:20

The version above won whole games against the pushes at 8:20 and 10:40, and lost to the one at 6:20: 29 to 32 Marines, 6 or 7 Marauders, 3 Medivacs and a
tank (3,350). Our 13 stalkers, 7 zealots, 3 sentries and an immortal (3,775) all died, and at 7:20 we had 725 left.

**Two colossi turn it, nothing else does.** The fight of that moment, staged on the arena, 5 to 12 fights each. Blink is done, killed and lost per fight:

| Our army | Worth | Killed | Lost |
| --- | --- | --- | --- |
| what we had | 3,775 | 1,338 | 3,758 |
| and 5 stalkers more | 4,650 | 2,130 | 4,195 |
| and 8 zealots more | 4,575 | 1,812 | 4,488 |
| 17 stalkers, 4 zealots | 3,770 | 1,760 | 3,770 |
| 3 immortals | 3,575 | 1,488 | 3,569 |
| 1 colossus | 3,650 | 1,817 | 3,650 |
| **2 colossi**, 13 stalkers, 4 zealots | 3,825 | 2,725 | 3,121 |
| 2 colossi, 10 stalkers | 3,350 | 2,845 | 2,235 |
| 3 colossi, 8 stalkers | 3,400 | 3,230 | 1,520 |
| 2 colossi with their longer range instead of Blink | 3,825 | 3,350 | 1,570 |

So against Terran the order is turned round (`BULWARK_PVT_EARLY`):

| | Before | Now |
| --- | --- | --- |
| Third and fourth geyser | 3:20, 4:30 | 2:50, 3:45 |
| Robotics facility | 4:15 to 4:40 | 3:05 to 3:15 |
| Robotics Bay | 5:10 to 5:40 | 4:05 |
| Third nexus | 4:15 to 4:30 | the same |
| First colossus out | 6:50 to 7:20 | 5:28 to 5:32 |
| Second colossus out | 7:20 to 8:00 | 6:21 to 6:32 |
| Longer range done | 7:56 to 8:21 | 6:25 to 6:32 |
| Twilight Council, then Blink | before the robotics facility | after the first colossus, Blink after the second |
| Forge | 4:40 | with the second colossus, 6:15 at the latest |

- Money for the first colossus is only held back in the last 14 seconds of the bay. Before that it was 46 seconds, and the third nexus stood at 5:15.
- "Three barracks before 5:00" used to stop every colossus because an early attack might come. Now only one that is on our side of the map does: a colossus is
  out 40 seconds later, and against the 20 Marines of a push at 5:45 one of them in place of three stalkers kills 1,340 instead of 700 to 940.
- The nexuses keep their energy for the first colossus and its longer range while the bay is built.
- Second robotics facility, Charge, second forge and the stargate for the phoenix guards wait until 6:30 to 8:00: they were paid for in the last half minute
  before the push.

**Colossi alone were not enough.** In whole games the same army still lost 1,500 more than in the staged fights, for two reasons that have nothing to do with Terran units:

- **The lookout watched the wrong road.** Everyone waits at the outer base they can reach first (12 seconds from their home), and the push walked to the other one (17 seconds), in six games out of
  six. The only lookout stood on the road to where we were. We saw them 4 to 8 seconds before they arrived, the walk takes 9, and three units stood there at the first shot. Now a
  lookout stands on the road to each of the two bases, the one to the base we have to walk to further out (`BULWARK_BOTH_ROADS`, all races).
- **We ran into them.** The forecast said "clearly stronger", so everybody went in, and Marines that shoot and step made us pay for it: 1,000 to 1,400 per fight in 57 staged ones.
  See "Stimpack: counted, tested, left out" in [fight-choices.md](fight-choices.md).

What was left at 7:20 on Torches, one line per game:

| Version | Push leaves at | Our army | Theirs | Killed | Lost |
| --- | --- | --- | --- | --- | --- |
| Before | 6:20 | 725 | 2,375 | 1,900 | 4,225 |
| Two colossi | 6:20 | 1,450 | 1,875 | 2,400 | 3,725 |
| | 6:20 | 1,825 | 2,125 | 2,150 | 3,700 |
| | 6:15 | 3,950 | 3,275 | 1,000 | 1,500 |
| and two lookouts, no charge, the second colossus before Blink | 6:20 | 4,350 | 2,700 | 1,575 | 1,000 |
| | 6:20 | 4,975 | 3,275 | 1,000 | 800 |
| | 6:15 | 4,550 | 2,525 | 1,750 | 1,025 |

The price is Blink: it begins at 5:30 to 6:00 instead of 4:00 and is done at 7:30 to 8:00. In the staged fights the longer range of the colossi was worth at least as much.
Games against other races keep the old order.

## As many Marauders as Marines

The practice pushes above are mostly Marines. A person makes nearly as many Marauders against Protoss (`tools/bio_lab.py REPLAY --even`). In whole games with that mix
the version of "The push at 6:20" beat three of three pushes at 6:20 and held three of three at 8:20. The staged fights show what it should do better by 8:20.

**What the gas should buy.** 34 Marines, 25 Marauders and 4 Medivacs (5,625) walk in, stim and step back between shots. Each of our armies costs 7,000, 2,000 of it gas, both sides
have level 1 upgrades, 6 fights each (18 for the first line). The error of the last column is 200 to 600.

| Our army | Killed | Lost | Killed minus lost |
| --- | --- | --- | --- |
| 20 stalkers, 14 zealots, 4 sentries, 3 colossi: what we had | 4,475 | 6,308 | -1,833 |
| 18 stalkers, 14 zealots, 3 sentries, 4 colossi | 4,608 | 6,375 | -1,767 |
| 16 stalkers, 17 zealots, 4 sentries, 4 colossi | 4,850 | 5,608 | -758 |
| 20 stalkers, 12 zealots, 2 sentries, 4 colossi | 4,958 | 4,788 | +171 |
| 28 stalkers, 6 zealots, 3 colossi | 4,688 | 6,046 | -1,358 |
| 24 stalkers, 10 zealots, 2 sentries, 3 colossi | 4,646 | 5,775 | -1,129 |
| 20 stalkers, 9 zealots, 3 sentries, 2 colossi, 3 immortals | 4,808 | 5,500 | -692 |
| 16 stalkers, 14 zealots, 3 sentries, 4 colossi, 1 immortal | 4,796 | 5,133 | -338 |
| 20 stalkers, 10 zealots, 5 colossi | 4,858 | 5,183 | -325 |
| **16 stalkers, 11 zealots, 3 sentries, 3 colossi, 3 immortals** | 4,925 | 5,050 | -125 |
| 22 stalkers, 5 zealots, 3 colossi, 3 immortals (nobody left to scout) | 5,325 | 4,700 | +625 |

**Colossi or immortals** depends on how many Marines there are. Killed minus lost with 20 stalkers, 4 or 5 zealots, 4 sentries and, at the same cost:

| Their army | Marines' share | 6 colossi | 3 colossi, 4 immortals | 8 immortals |
| --- | --- | --- | --- | --- |
| 50 Marines, 14 Marauders, 2 tanks | 52% | +3,788 | +2,850 | not tested |
| 34 Marines, 25 Marauders | 35% | +996 | +1,408 | -567 |
| 30 Marines, 10 Marauders, 8 tanks | 30% | +771 | -212 | -2,429 |
| 38 Marauders | 0% | -825 | +2,221 | +2,612 |

With four colossi and no immortal the result hangs on what stands around them, from -1,767 to +171. Three of each did about the same as the best of those (-125, and +625 without
sentries), and it still works when they bring only Marauders. That makes it the safer choice, not a proven better one.

So the plan is three colossi, then immortals and colossi by turns. Turns from the start only when more than 80% of their ground army is armored. That bar was 65%, just what a person's
mix is, and the plan changed at 6:35 in every one of these games. Nothing that waits for the colossi waited any more: in one game a stargate came at 6:48, in another the second robotics
facility at 8:11.

**Money.** From 6:30 to 9:00 gas is what our army waits for, 30 to 130 of it in the bank next to 200 to 1,100 minerals. So:

- From 6:00 on the assimilators of a new base start 28 seconds before its nexus is done, not 10 to 25 seconds after it (`BULWARK_GAS_AHEAD=0`, all races). Not those of the third
  base: with them done early 240 to 390 gas lay unused from 5:40 to 6:20, and we had mined 200 minerals less by 6:40.
- The fourth geyser really comes at 3:45, as planned in the section before. In 7 of 12 games it came at 4:33 to 5:20, because the old rule "no new geyser with 250 gas in the bank" held
  it back at that moment. Those games had 11 to 14 stalkers and up to 6 zealots at 6:40, the others 15 to 17 stalkers and no zealot, at the same cost.
- The second observer waits for the second colossus while an early Starport is all we have seen. In two of six games it came first, and that colossus was out at 6:52 and 7:15 instead of 6:30.
- No second robotics facility while an army is on its way to us: its first unit is out 75 seconds later.
- A third nexus that is due comes before the first colossus. In one game the bay stood early, the colossus and then its longer range held the money back, and the nexus came at 5:16
  instead of 4:30.
- From 160 supply on zealots are no longer made, so minerals that wait for gas buy the fourth nexus. It used to wait for 1,000 in the bank as long as their army was about as big as ours.

**Not in on the first few.** In 3 of 33 pushes our army went in on the 13 to 17 units it knew of, clearly weaker than us, while as many again were a second behind them and out of
sight. Those three lost 1,150 to 1,650 more than they killed in the next 25 seconds. The 13 pushes where we kept our distance from the start killed 350 more than they lost (the versions
differ, so not all of that gap is this rule's). Now nobody goes in on Marines and Marauders during the first 4 seconds of a fight at our own bases (`BULWARK_FIRST_LOOK=0` for the
old rule).

**Split against what they have by now.** At 5:35 our army split into two halves because we had last seen a small army of theirs. The rule now counts what they probably made since
(`BULWARK_SPLIT_GUESS=0` for the old one).

**Tried and dropped:** Force Fields through the middle of their army (they land behind the units that matter), stalkers that go in with the zealots (a little better against this mix, a little
worse against Marines), colossi that keep less distance, shooting at Vikings first, 3 or 4 sentries instead of one at 6:20, more zealots, Archons.

## Drops

A person doesn't only push. `tools/bio_lab.py REPLAY --even --drops 345` also flies two Medivacs with 16 supply of Marines and Marauders at a time along the edge of the map
into the mineral line with the fewest of our units around, shoots probes, gets back on board when we come, and lands at the next base.

Nothing in the bot was ready for that. A Medivac has no weapon, so it was no enemy at all. At 7:07 in one game we had been looking at two of them for 22 seconds when they landed.
Two stalkers left when the first two Marines stood between the probes, the army came 9 seconds after the landing, and by then the drop was on its way to the next base. Nobody ever
shot at a Medivac.

Now (`bot/drops.py`, `BULWARK_DROPS=0` for the old way) one that comes near our bases without its army is an enemy worth its probable load, 400 on top of its own cost:

- a squad of the right size leaves for the mineral line it flies to as soon as we see it, and the gateways make stalkers next to that base. Who goes is decided by the walk and
  again at every moment, because a drop flies on to the next base,
- stalkers shoot it before those who are out already, as long as somebody is inside: who has not got out yet dies with it,
- the probes leave the mineral line 2.5 seconds before it is there, unless enough of ours wait for it.

It counts as "with its army" while ground units worth more than 1.25 times the load stand within 10 of it, and for 12 seconds after that. One that hangs around for 20 seconds
without letting anyone out is no drop either.

| Three games to 10:40, the same Terran | before | now |
|---|---|---|
| drops, and how often they landed | 11, 13 times | 11, 5 times |
| landings with stalkers of ours already there | 0 | 3 |
| probes dead | 39, 21, 40 | 0, 0, 0 |
| Marines and Marauders killed, of 161 and 157 loaded | 53 | 79 |
| Medivacs killed, of 22 | 4 | 10 |
| our army and his at 10:40, all three together | 27,550 and 19,845 | 26,775 and 10,175 |

**Before 6:30** no squads are sent yet and everybody stays together, so up to six stalkers go to meet a drop, and nobody as long as other enemies worth 30% of our army are at our bases.
The first version followed the Medivacs: seven stalkers walked along the edge of the main into a dead end while the drop landed in the natural. Now they wait at the mineral line it flies
to. In three games with drops at 6:05 to 6:45 it came down twice, for two seconds each, and one probe died. Mostly it finds stalkers at every base and flies home, 1,200 worth of army
that was away for 90 seconds.

A few stalkers that always stand between the inner mineral lines, as against mutalisks, were the first idea. They are not needed: we see the Medivacs early enough.

## Vikings, and 30% more army

Our plan against Terran begins with three colossi, and a person who sees the robotics bay answers with Vikings. `tools/bio_lab.py REPLAY --vikings` does
that: the same resources as `--even`, but from 6:20 on the Starport makes Vikings, 2 by 7:00, 6 by 8:00 and 9 by 10:00. They stay above their own army, shoot colossi from 9 cells away and
step back from stalkers while they reload. `--strength 1.3` gives the opponent 30% more army than a player of the friend's level has at that time.

All six pushes were beaten without losing a probe (one game each, at 10:40):

| Opponent | Push | Our army | Theirs | Killed | Lost |
|---|---|---|---|---|---|
| Vikings | 8:20 | 9,675 | 1,550 | 6,575 | 4,975 |
| Vikings | 8:20 | 9,200 | 875 | 7,075 | 3,475 |
| Vikings | 8:20 | 9,400 | 5,375 | 2,925 | 2,150 |
| 30% more army | 6:20 | 9,550 | 6,900 | 3,950 | 2,550 |
| 30% more army | 8:20 | 8,000 | 2,700 | 8,200 | 3,850 |
| 30% more army, with Vikings | 8:20 | 7,725 | 625 | 9,925 | 7,650 |

So nothing was changed. In the four games searched for it, Vikings killed four colossi and 20 phoenixes, real and hallucinated ones, and stalkers killed the Vikings once the fight on the ground was won.
The last game was the closest: 8 stalkers, 4 colossi and immortals and 4 sentries were left at 9:00 against 9 soldiers and 8 Vikings.

## The push at 5:00

Everything above starts at 6:20. The practice Terran can also leave earlier, and a push that left home at 5:00 beat the version of 14:30 UTC in four of four games. It is an ordinary
army for that time, 13 Marines, 9 Marauders and a Medivac with Stimpack, worth 1,975. The best Terrans on the ladder have 1,050 to 1,750 at 5:20, a good human has it 20 to 30 seconds later.
Nine stalkers and two sentries (1,875) died in front of the natural and killed 370 of it. The first colossus was built to be ready at 5:45.

**What holds it.** Staged, one to three fights each: 9 stalkers and 2 sentries never, 14 stalkers neither, and with a colossus instead of three of them neither. 9 stalkers, 2 sentries,
an immortal and a colossus killed 925 more than they lost.

**Our colossi stepped out of their own reach.** Between two shots a colossus walked back from everything it outranges, also from Marines (7 against 5) and Marauders (7 against 6). They
follow, it turns round, it has to walk to them again. Standing still while it reloads, the same colossus was worth much more. 11 stalkers, 2 sentries, an immortal and a colossus (3,075)
against 15 Marines, 11 Marauders and 2 Medivacs (2,525), no longer range yet, killed minus lost:

| | fights | |
|---|---|---|
| as it was | 7 | -1,630 |
| everybody stands and shoots | 10 | -760 |
| only the stalkers stand | 9 | -1,760 |
| only the colossus stands | 9 | +400 |

With the Extended Thermal Lance (9) stepping back is right: at 6:20 and 8:20 both are equal or standing is worse, and against 70 zerglings and 12 hydralisks stepping back was better by 2,000.
So a colossus steps back only from units it outranges by 2.5 or more (`BULWARK_LANCE_LONGER`): from zerglings and roaches always, from Marines and Marauders once it has the lance.

**python-sc2 doesn't know the lance.** `ground_range` and `target_in_range` never include an upgrade, so a colossus with the lance walked up to 7 before it chose its line. Now it uses all 9
(`BULWARK_LANCE_REACH`). The simulated fights (`bot/judge.py`) still count 7, because their bars were set with it.

**Money.** Between 4:20 and 5:30 a third nexus, the Twilight Council and the forge took 800 minerals and gas, and the bay stood for 30 seconds without a colossus, because gateways and probes
took every two supply that came free. Now (`BULWARK_PVT_FIRST_PUSH=0` for the old build):

- robotics facility at 2:40 instead of 3:05, an immortal while the bay goes up (done at 4:35), first colossus begun at 4:42 and out at 5:25,
- the first three colossi get their supply before anything else, and pylons count what a robotics facility really uses, 4 to 6 instead of 2,
- while we know of only two bases of his, the third nexus, the council and the forge wait for the first colossus and until our army is as big as what we think he has, 5:45 at the latest
  (`Macro.push_expected`).

| Whole games, the push leaves at | before | now |
|---|---|---|
| 5:00 | 0 of 4 held | 8 of 8 held (in seven of them the third nexus still waited longer, until 6:10 to 7:14) |
| 5:30 | | 1 of 1 |
| 5:30, with 10% and 25% more army | | 0 of 2, solved in the next section |
| 6:20 | held | 1 of 1 |

No probe died in the games we held. At 7:40 our army was worth 4,800 to 5,450 against 2,875 to 3,925.

**The price.** Against a Terran on two bases who doesn't attack, our third nexus is placed at 5:35 instead of 4:15 to 4:30. As soon as we see a third base of his nothing waits.

**Tried and dropped:** stalkers that stand and shoot too (worse, see the table), and ten or five zealots in the same army (another 800 to 1,200 lost).

## A bigger push, from two bases

10% and 25% more army leaving at 5:30 still beat the version above. Two things were wrong: what we bought, and how we met it.

**What we bought.** Until 5:45 we already had an immortal, a colossus and as much army as we thought he had, so everything else started, right while the push was walking to us: the lance
(300), the third nexus (400), the Twilight Council and a forge, and more probes than two bases have room for. Now, against a Terran of whom we know two bases (`Macro.push_expected`):

- all this waits until our army is worth 1.2 times what we think he has (`BULWARK_PVT_PUSH_LEAD`; the guess is a tenth to a third too high), until 6:30 at the latest,
  and never starts while somebody is on the way to us. The lance waits for 1.5 times, or for 5:45,
- 44 probes are enough for two bases, the third sentry waits, and gateways 3 and 4 come from 4:00 on (300 to 500 minerals lay idle at 5:20),
- our hallucinated phoenixes look for his third base from 4:00 on. It ends the waiting.

**How we met it.** 4,200 of ours left the opening of the natural for the first three Marines of 3,250. These stepped back while they shot, the stalkers lost sight of the "threat" and turned round,
and the immortal, the colossus and five zealots stood in front of 25 soldiers alone. Then the stalkers came back in ones and twos: 150 killed, 1,625 lost. Five stalkers were not even there,
because one Medivac flew ahead of its army and was taken for a drop. Something like this happened in 11 of 24 practice pushes before 6:30. After 6:30 `bot/judge.py` prevents it, and against Protoss
a rule from the same day does (research/pvp-army.md). Now the same rule holds against Terran (`BULWARK_PVT_WAITS`):

- the army waits in rows at the opening until half of it has somebody within 12, and then goes in together. Before that it only shoots at who is in range or within 11 of its place,
- it goes out only when it is 1.5 times stronger than everything that could stand behind the first few in sight. That is his whole army, unless we have just seen it on his side of the map,
- nobody waits for siege tanks or Cyclones within 30 of our buildings: they reach further than we do,
- a Medivac with two Marines beside it more than 20 from our buildings is with its army, and no drop.

The practice Terran now has `--bases 2` too. Most replays he copies begin a third base at 4:40, which ended our waiting before the push came.

| One game each | killed | lost | at 8:00, ours and his |
|---|---|---|---|
| 5:30, 25% more army, two bases | 1,175 | 825 | 5,825 / 5,225 |
| the same, left at 6:15 | 2,900 | 2,250 | 4,375 / 3,250 |
| before the waiting rule: 5:30, 25% more, two bases | 1,875 | 7,525 | lost |
| before the waiting rule, another one | 3,275 | 3,775 | 3,250 / 3,125 |
| 6:20, 30% more army, two bases | 3,325 | 7,400 | lost |

**Tried and dropped:** the same waiting against a Terran with three bases, until 5:45. The lance was only ready at 7:16, a push at 6:20 with 30% more army won, and in a quiet game our army was smaller at 8:00.

## What human Terrans have

Blizzard's public pack of ladder games between people (summer 2017, patch 3.16.1) has 871 games of a Terran against a Protoss where both have a rating of 4,700 or more, about Masters and up.
60 of them, picked by chance and watched for the first ten minutes (`tools/` has nothing of this, the game files may not be shared; how to get them stands in the project files, human-games/README.md).
Army in minerals and gas, without SCVs:

| | games | 25% / half / 75% / 90% / biggest | SCVs (half) | with 1 / 2 / 3 bases begun |
|---|---|---|---|---|
| 4:00 | 59 | 350 / 475 / 700 / 750 / 1,250 | 27 | 6 / 52 / 1 |
| 5:00 | 55 | 550 / 850 / 1,075 / 1,425 / 1,750 | 33 | 3 / 48 / 4 |
| 6:00 | 50 | 850 / 1,250 / 1,675 / 1,925 / 2,650 | 39 | 0 / 34 / 16 |
| 7:00 | 44 | 1,375 / 1,850 / 2,350 / 2,900 / 3,400 | 42 | 0 / 18 / 26 |
| 8:00 | 42 | 1,900 / 2,600 / 3,175 / 3,575 / 3,900 | 47 | 0 / 11 / 31 |
| 10:00 | 28 | 3,025 / 3,875 / 4,550 / 5,800 / 6,800 | 54 | 0 / 2 / 26 |

So the practice Terran (1,975 at 5:20, 2,600 at 6:00, 4,900 at 8:00) has as much as the strongest of 50 people or more: whoever holds him holds what people of that level bring, if only the amount counts.
What is different is what they bring and when:

- 44 of 60 came with half of their army or more before 10:00, half of these before 5:35, a quarter before 5:05. Typical before 6:00: 10 to 25 Marines with 1 to 3 siege tanks and a Liberator, with 2 to 4 Cyclones,
  or with 2 Medivacs and a Widow Mine or two; Marauders are rare before 7:00.
- 115 attacks of 300 and more near a Protoss base in 53 games, the small ones mostly one or two Medivacs with Marines or Widow Mines, a Liberator, or two to four Cyclones.

## Cyclones and Banshees before 6:00

Phobos, one of the ten best bots of the ladder, beat us by 6:00 in a test match (24 December, 16:00 UTC): two Reapers at 2:33 and 3:06, a Cyclone and three Marines at 3:40, a cloaked
Banshee at 4:30, three to five Cyclones from then on. People do this too: two to four Cyclones are a usual first attack in the human games above.

**Lock On.** A Cyclone takes hold of a unit from 7 cells away and deals 400 damage in 14 seconds, up to a distance of 15. It drives away from Zealots and Stalkers while it does that.
Our units fought on until they were dead. Now a Stalker, Zealot or Sentry in its grip walks towards our main, behind the others, until it is free, about two seconds (`bot/lockon.py`, `BULWARK_LOCKON_BACK`).
With Blink it blinks. The same Cyclone is in the live game again since patch 5.0.14.

Small fights in front of our third base, the Cyclones hold their distance as well as a computer can (lab script, 6 to 9 fights each):

| ours | theirs | before: killed / lost | now: killed / lost |
|---|---|---|---|
| 5 Stalkers, Zealot, Sentry (1,125) | 3 Cyclones, 2 Marines (850) | 100 / 1,125 | 850 / 275 |
| 7 Stalkers, 2 Zealots, Sentry (1,575) | 4 Cyclones (1,000) | 778 / 1,044 | 1,000 / 317 |
| 5 Stalkers, Zealot, Sentry (1,125) | 4 Cyclones (1,000) | not played | 667 / 842 |
| 4 Stalkers, Zealot, Sentry (950) | 4 Cyclones (1,000) | not played | 250 / 950 |
| 4 Stalkers, Immortal, Sentry (1,200) | 4 Cyclones (1,000) | not played | 958 / 596 |

What we tried around it, in the same fights:

- waiting at our place until they come: worse than going for them (694 killed for 1,214 lost instead of 1,000 for 317), so nobody waits for Cyclones, as before,
- Immortals that walk away too: worse, they are too slow (542 for 946 instead of 917 for 579),
- Zealots that walk away too: better with many of them (4 Stalkers, 5 Zealots, Sentry, 15 fights: 917 for 658 instead of 800 for 1,008), the same with two, so they do,
- Zealots that stay at the base instead of running after the Cyclones: much worse (208 for 1,350), they keep them busy,
- going in without stepping back between shots: about the same.

**Who goes after a raider.** One Reaper in our main drew all four of our units in circles for 28 seconds while the others took the natural. Later a Banshee over ground where nobody can walk held
three Stalkers for 30 seconds. Now, against a Terran before 6:30 (`BULWARK_GUARDS_BY_NEED`):

- as many Stalkers as the raid needs go after it, the army stays in front and faces the biggest group there, not the enemy closest to our main,
- a Reaper gets one. A Banshee gets four, three if that is all we can spare, and everybody if we can't spare three and nobody is at our buildings in front. It beats one Stalker and is a match for two,
- they stay out of a Banshee's range until three are there and an observer shows it,
- nobody waits under one that hovers behind the edge of our main,
- one Immortal or Colossus comes before the second observer.

The first version sent one or two Stalkers to a Banshee: 15 of them died for seven Banshees in three practice games. With the version above none died to one before 5:00 in six games.
A practice opponent that repeats Phobos' match, every unit where it was then, is held as well as before (7,625 killed for 5,125 lost in three games, before 8,450 for 4,450). It does not use its chances like the real one, so it could not
show the mistakes above either.

**The robotics facility while Reapers are here.** With the facility at 2:45 instead of 3:15 we had two or three Stalkers fewer at 4:30, and three practice games went worse, so it stayed as it was. The next
section corrects that.

## Raids with an invisible Banshee behind them

The rematch against Phobos (5231601, 24 December) was lost at 7:44 with all of the above live. Two Reapers read as a rush, so units came first, and the robotics facility was begun at 4:47, when we had seen the Banshee.
From 4:36 on it was over our mineral lines with its cloak on: 16 probes and a Stalker in 40 seconds, while Cyclones took the rest of our Stalkers in front.

**Practice.** The match played on from a moment of it, with the same units and hit points, the same bank and the same units on their way in, against a Terran that is not a recording: his Reapers go where no Stalker is, his
Cyclones lock on, turn round at once and come back every five seconds, as Phobos's do, and his Banshee is invisible when it was in the match.
The first version of this practice forgot the cloak. There our Stalkers shot both Banshees, and nothing we changed looked better than the live version.

| from 4:50, to 6:10, three games each | army lost | all lost | killed | army at the end |
|---|---|---|---|---|
| as it was | 975, 975, 975 | 1,700, 2,025, 1,675 | 750, 750, 500 | 0, 0, 0 |
| one Stalker less, but an Observer | 550, 550, 275 | 800, 950, 475 | 1,350, 1,350, 1,350 | 1,221, 1,025, 1,599 |

So the question is only what to give up for it, and when:

| from 2:55, to 5:45, three games each | facility | all lost | killed | army at the end | probes |
|---|---|---|---|---|---|
| live version | 4:29 to 4:46 | 1,725, 1,775, 2,000 | 1,100, 1,000, 1,050 | 744, 330, 566 | 28, 33, 36 |
| after three units, from 3:20 on | 3:52 to 3:56 | 1,025, 2,025, 2,400 | 1,050, 1,100, 1,000 | 1,324, 332, 123 | 37, 35, 18 |
| **after two Stalkers** | 3:35 to 3:37 | 575, 1,175, 800 | 1,500, 1,050, 1,050 | 1,106, 1,131, 1,183 | 37, 34, 40 |

**What the bot does now** (`Macro._eyes_before_units`, `BULWARK_PVT_EYES_ARMY=99` turns it off): against Terran, from 2:40 on and as long as we have no Observer, the robotics facility comes right after the second Stalker,
before any gateway unit, also while units come first otherwise. The Observer is its first unit and gets the chrono boost. Without a raid nothing changes, the facility is begun at 2:40 anyway. In a real rush (hidden barracks,
SCVs, three barracks early, one base without a Starport) units still come first.

**Tried and dropped, all in the same practice:** nobody follows a Cyclone; nobody leaves the group for a Reaper or a Banshee; the group rule we use against Protoss (`bot/skirmish.py`); the rule for big fights three minutes earlier;
Stalkers that wait at our place until they are stronger, then all go in and chase (two versions, they lost less army and twice as many probes); probes that mine on beside two Reapers; chrono boost for the first Stalker.

## Battlecruisers from 7:00

BenBotBC, one of the ten best bots of the ladder, beat us in a test match (5231591, 24 December) with nothing else. Its first Battlecruiser was built at 6:57 and waited at home. We saw it at 7:39.
At 8:38 two of them jumped into the far corner of our main, one more came every half minute, and whoever was hurt jumped home, was repaired there (about 21 hit points a second) and came back.
From 6:52 to 8:43 we made no gateway unit at all: the money went into a third nexus, a second robotics facility, a forge and the third Colossus. Then Stalkers came one at a time and died one at a time,
20 of them for no ship.

**How many Stalkers.** Fights in front of a base, Blink and the first weapons upgrade, 4 or 6 each. A ship leaves for repairs below 42% health, as BenBotBC's did:

| ours | theirs | ships killed per fight | lost |
|---|---|---|---|
| 8 Stalkers | 2 ships | 0 | 350 |
| 10 Stalkers | 2 ships | 0 | 175 to 219 |
| 12 Stalkers | 3 ships | 0 | 525 |
| 16 Stalkers | 3 ships | 0 | 88 to 350 |
| 20 Stalkers | 3 ships | 1.7 | 262 |
| 14 Stalkers, Zealots, Immortals, Colossi (5,850) | 3 ships | 0 | 350 |
| 8 Stalkers, 2 Archons | 3 ships | 0 | 525 |
| 7 Void Rays (2,800) | 3 ships | 0.8 | 0 |
| 8 Stalkers, 3 Void Rays | 3 ships | 1.2 | 350 |
| 5 Tempests | 3 ships | 0 | 0 |

So four or five Stalkers for each ship drive them away at a small price if they come together, and seven kill one. Our Stalkers did not fight badly, they were too few and came one by one.

**What the bot does now** (`bot/shipwatch.py`, `BULWARK_SHIPWATCH`):

- From the first Battlecruiser or Fusion Core we see, the gateways make Stalkers, five for every ship we know of and five more. Until these stand the robotics facilities make nothing, and there is no new nexus, forge or bay.
  Blink comes at once. (A stargate that stood made up to five Void Rays instead of phoenixes. Now it makes Tempests, see "A fleet that grows".)
- Five Stalkers for each ship we expect, half of all at most, wait between the inner mineral lines. After the first visit they stay there for at least one ship: the next one jumps in the moment it is built.
- When ships are over our bases every Stalker, Void Ray and Archon within 80 cells comes, but stops out of their reach. Together they go in once there are four Stalkers for each ship (three if nobody else is on the way),
  and all shoot at the ship that is down first, the walk to it included. Below one and a half for each they step back and wait for more.
- New Stalkers arrive where the others wait, not beside the ships. Nobody who can't shoot up goes there.
- If the ships come with their ground army, or our army would lose against it without these Stalkers, there is no watch and everybody fights together.

**Results.** A practice Terran that repeats BenBotBC's match and flies his ships the same way, played until 12:40, three games each:

| | killed | lost | dead probes | army at the end | theirs |
|---|---|---|---|---|---|
| Before | 3,475, 3,950, 5,750 | 9,700, 10,425, 11,400 | 78, 64, 35 | 0, 350, 3,200 | 9,175, 8,625, 6,675 |
| Now | 10,325, 10,725, 10,400 | 2,900, 4,225, 2,450 | 24, 25, 29 | 9,050, 9,050, 9,775 | 2,250, 1,850, 2,175 |

A ship that jumped in can't jump home for 71 seconds. It flies, and Stalkers are faster: nearly all of them died on their way home.

**A trap on the way.** The first version did nothing for a minute in every practice game. The rule that sends a few Stalkers after a raider in our main ("Who goes after a raider", above) took all of them first and
sent them to the ships one by one, as in the lost match. That rule leaves Battlecruisers alone now.

Ships with Yamato Cannons, armor and Vikings are another matter: "A fleet that grows", at the end.

## A Bunker we only remember

BenBotBC beat us a second time (match 5231602, 18:24). His first Bunker beside our natural was cancelled at 1:40, as it should be. The second stood 25 cells away on the road to him, with three or four Marines in it.
Four Stalkers died there one by one between 4:33 and 4:54, and what followed them met a sieged tank: 1,900 lost for 1,025 before 5:40.

The bot compares both sides before it sends anybody at such a building. The game lists a building out of our sight with 0 health, so on paper the Bunker was four Marines standing in the open, and three units were enough.
As soon as they saw it, it had 400 health, was far too strong, and they turned round. Out of sight it was weak again.
The orders in the replay show it: from 4:11 on four to seven a second to attack the Bunker, mixed with orders to walk home.

A building that shoots now counts as whole while we only remember it (`hit_points` in `bot/judge.py`; the forecast of a fight already did that, the simpler sums did not). The match played again against a copy of him, two games each:

| | times they turned round | who goes, and when |
|---|---|---|
| before | 61 and 17 | 3 units, from 3:48 on |
| now | 0 and 0 | 6 units at 4:31, once |

The same sums are used for Planetary Fortresses, Spine Crawlers and Photon Cannons, so an attack on one of these starts with a truer picture too.

## A fleet that grows

The rematch with BenBotBC (5231602, lost at 18:24) showed what the rules above are worth once the ships have upgrades. The first raid did little damage and at 10:00 our army was the bigger one.
Then the fleet grew by one ship a minute, to 5 at 11:00, 8 at 14:00 and 12 at 17:00, with armor, weapons, Yamato Cannons and six Vikings. Between 10:00 and 13:00 we lost 9,575 for 4,700, and in the whole match about 120 Stalkers for two Battlecruisers.

**Why his ships don't die.** Only the three ships of the first raid jump in. Later ones fly, and keep the jump for the way home: 33 of 33 jumps after 9:25 went to his base, with 100 to 390 of 550 health left.
A ship is gone once it has lost a quarter of its health. To kill one, about 400 damage has to land at once: 27 Stalkers, or 9 Tempests.

**What beats them.** Fights in front of a base with his upgrades and ours at that time, his ships leaving at 71% like the real ones, two rounds each (killed / lost):

| theirs | ours | |
|---|---|---|
| 4 ships, 3 Vikings (3,475) | 8 Tempests (3,400) | 675 / 425, 675 / 0 |
| | 20 Stalkers (3,500) | 0 / 350, 0 / 175 |
| 7 ships, 6 Vikings (6,250) | 15 Tempests (6,375) | 2,050 / 425, 3,450 / 425 |
| | 9 Tempests (3,825) | 2,050 / 425, 2,050 / 425 |
| | 21 Stalkers (3,675) | 0 / 875, 700 / 700 |
| | half Stalkers, half Tempests (6,300) | 2,750 / 1,750, 2,050 / 1,575 |

If they stay down to 42% it is clearer still: 16 Tempests beat ten ships and six Vikings (8,350 / 425 and 6,250 / 1,700), 38 Stalkers for the same money all died and killed nobody. Void Rays with Tempests lost 3,200 for 2,050, Stalkers with
Storm 2,450 for 700, Stalkers with Archons 3,750 for 700.

The table further up calls Tempests useless. That was their old control: it let ships come as close as ground units. Against flyers a Tempest reaches 13 cells, a Battlecruiser 6, and it is a little faster. Now it shoots from the edge and steps
back while it reloads, and all of them shoot at the big ship with the least health (`BULWARK_TEMPEST_FAR`).

**What the bot does now** (`BULWARK_FLEET_TEMPESTS`):

- A Stargate with the first ship, once there are Stalkers enough for one ship more, a Fleet Beacon the moment it stands, up to three Stargates as the fleet grows. From then on Tempests come before everything else that costs gas: 1.5 for each ship
  and two more, 14 at most. Zealots use the minerals that are left. No more Void Rays against ships.
- The Tempests are a group of their own. They stay at home for his ships, also while everybody else attacks or meets his ground army, wait at the base the ships came to last, and go for the closest ship together.

**The match played on from 7:42 to 15:22**, his units coming when and where they really came, our side never attacking:

| | first Tempest begun | Tempests at 12:30 | killed | lost | his ships dead |
|---|---|---|---|---|---|
| live version | none | 0 | 12,475 | 5,375 | 8 of 12 |
| | none | 0 | 10,250 | 9,662 | 3 of 12 |
| first plan | 11:05 | 4 | 7,725 | 4,950 | 3 of 12 |
| | 11:31 | 2 | 11,675 | 4,925 | 4 of 8, his army gone at 13:22 |
| a group of their own | 10:26 | 6 | 11,700 | 5,275 | 6 of 12 |
| | 10:25 | 6 | 11,625 | 9,037 | 5 of 12 |
| waiting where the ships came last (the one that is live now) | 10:39 | 5 | 12,625 | 5,825 | 7 of 12 |
| | 10:33 | 5 | 11,175 | 4,475 | 4 of 12 |

The stage is much easier than the match: the live version, which lost it, holds here too, and one game differs more from the next than one version from the other. So it doesn't show that the new plan wins more, only that it works
and when the Tempests are there. That Tempests are the better answer rests on the staged fights above. The use of the stage was the faults it showed on the way:

- The Fleet Beacon began 45 to 60 seconds after the Stargate stood, because three Gateways and then the Stalkers took its money. Now that is put aside while the Stargate finishes.
- Eight Tempests were handed to the army when ground units came along with the ships. The army left that fight, and nine ships stood over our fourth base for 40 seconds without a shot at them.
- They waited at the natural, 70 cells from the base that was hit three times in a row, and arrived when eight Stalkers were dead.

**Not done:** a rule for giving up an outer base that a fleet will take anyway, and whether Tempests should go along when everybody attacks. An attack that met the whole fleet at his base without them lost 3,150 for 1,275.
