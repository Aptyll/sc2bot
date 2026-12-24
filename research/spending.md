# Where the money goes

Question (2026-12-24): does the bot waste money, leave production idle, lose probes or take bases late, and does that lose games?
Measured in all 63 ladder games up to that day, from the replays.

**Mostly no.** The first 10 minutes are clean: about 95 minerals in the bank, 4 to 5% of the time without supply. In all eight
losses past 17:00 our army was worth more than theirs when we first reached 200 supply. Before 10:00, in the games we
lost, we had the bigger army at the start of 24 of 43 fights. Those games were lost in the fights, not in the economy.

There were real leaks all the same. They hurt most when something had already gone wrong.

| Leak | How big | Now | Switch |
| --- | --- | --- | --- |
| Bases, tech and probes are bought while the army is being beaten | 1,400 minerals in each of the last 9 losses, 3 minutes a game | `Macro.units_first()`: units and pylons only, until we recover, for 90 s at most | `BULWARK_UNITS_FIRST` |
| A warpgate we can't pay for looked busy | The game leaves unaffordable units out of the list of abilities, so new buildings took the units' money | The bot remembers when each warpgate is ready again | `BULWARK_POOR_GATES` |
| Only the army waited while we saved for a nexus | Upgrades, phoenixes and late probes kept spending, the nexus came late anyway | Everyone waits | `BULWARK_ALL_WAIT` |
| Probes inside a geyser are invisible to the bot | 76 to 78 probes instead of the 70 we want, 6 to 8 supply less army | Counted | `BULWARK_COUNT_ALL_PROBES` |
| Pylons past 200 supply | 212 to 236 by 9:00: up to 4 pylons | Stop at 200, a nexus that is nearly done counts | `BULWARK_SUPPLY_POINT` |
| Warp prism at 7:40 | 250 minerals, and a pathing bug kept it from ever carrying a probe | Bug fixed, bought from spare money only | `BULWARK_PRISM_LATE` |
| Geysers go down to 2 probes and stay there; dry ones are not replaced | 35% of the places at geysers filled at 25:00 | Refilled and replaced once minerals pile up | `BULWARK_BANK_GAS` |
| Mined out bases replaced only with 66 probes | Made Vesper 31:42, Voltron 35:29 and Enyo 30:00 final | Replaced when patches run dry | `BULWARK_REPLACE_BASES` |
| Buildings shot down before they are finished | 17,525 minerals in 28 games | Cancelled in time (75% back), and not placed where enemies stand | `BULWARK_CANCEL_DYING`, `BULWARK_AVOID_HOT_SPOTS` |
| At 200 supply thousands pile up | 59% of 10:00 to 15:00 at full supply, 1,680 banked | More gateways to rebuild faster. Using the army is `finishing.md` | `BULWARK_BANK_GATEWAYS` |

The second round came from a review of the build order, counted in 23 games:

| Leak | How big | Now | Switch |
| --- | --- | --- | --- |
| Robotics facilities stand idle | 78% of 8:00 to 14:00: gateways take the money first, the last supply later | From 160 supply the next immortal or colossus gets the money first, and its supply stays free | `BULWARK_ROOM_FOR_ROBO` |
| The nexus probe leaves only once the 400 minerals are there | Every nexus 7 to 13 s late, and 400 minerals tied up on the way | It leaves early and arrives with the money | `BULWARK_WALK_AHEAD` |
| No pylon at new bases | The 4th base never got one in 15 of 20 games, so new units walk | One per base, ready with the nexus | `BULWARK_PYLON_PER_BASE` |
| Second gas before the Cybernetics Core | 200 gas unused at 2:30 | After the core | `BULWARK_CORE_BEFORE_GAS` |
| With few probes left, half of them stay on gas | 3 minutes with gas piling up and no minerals in two of 23 games, one of them lost | Minerals first below 7 probes a geyser | `BULWARK_FEW_PROBES_MINE` |
| Probes lost at 200 supply never come back | 4 and 6 minutes in two long losses | One place in the supply per nexus stays free for them | `BULWARK_ROOM_FOR_PROBES` |
| Buildings without power, a dead core or Twilight Council, a gateway without room | Seen in 5 to 8 of 23 games, mostly already lost | New pylon, built again, skipped | `BULWARK_POWER_PYLONS`, `BULWARK_REPLACE_TECH`, `BULWARK_SKIP_FULL` |
| Shields 1 before weapons 3 | Weapons 3 90 s late in all 13 games that got it | Shields last, from a third forge if money piles up | `BULWARK_SHIELDS_LAST`, `BULWARK_THIRD_FORGE` |
| Everything waits while Blink waits for its gas | 75 s with six idle warpgates, 1,285 minerals banked and only two geysers, in one of our test games | Only the gas waits. Geysers, bases, gateways and zealots go on | `BULWARK_ONLY_GAS_WAITS` |

The third round is about games that an early attack has set back:

| Leak | How big | Now | Switch |
| --- | --- | --- | --- |
| Tech, gateways and the third nexus come by the clock, also with 30 probes instead of 48 | In a test game only 22% of the minerals went into the army from 5:00 to 6:00, and six gateways stood idle half of the time | They wait for the probes that pay for them (`Macro.plan_time`), 150 s at most | `BULWARK_PLAN_BY_PROBES` |
| Bases, forge and stargate are bought with a tiny army | In 11 of our 23 ladder losses: Seraph with a forge at 6:19 and 6 army supply, then a nexus at 7:17 with 10 | Not below about 60% of the usual army for that time (`Macro.small_army`), unless 1,200 minerals are banked | `BULWARK_SMALL_ARMY_FIRST` |

**The fourth base before the fight.** We bought it between 7:16 and 7:45 in nearly every ladder game, just when the big fights
start. It costs a round of units and pays from about 10:00 on, when the main runs dry. How soon a fight followed, 53 games:

| Armies when we bought it | Games | Fight within 45 s |
| --- | --- | --- |
| Theirs is bigger | 12 | 10 |
| Ours is worth 1 to 1.3 times theirs | 9 | 4 |
| Ours is worth 1.3 times theirs or more | 32 | 11 |

Now it waits until our army is worth 1.3 times theirs, until 9:00, or until there is money for units too (`Macro.fight_before_fourth`,
`BULWARK_FOURTH_AFTER_FIGHT`). On paper that holds it back in 21 of 52 games, for 2 to 103 seconds, and the fight comes first in 16.

The fourth round is about the minutes between the scout's warning and the attack. Copies of ladder attacks
(`tools/attack_lab.py`) showed that a "timing attack" read made our army smaller, not bigger: 4,800 instead of 5,800 at 7:00 in one
of them. The money went into gateways that it could not feed, or lay in the bank:

| Leak | How big | Now | Switch |
| --- | --- | --- | --- |
| More gateways than the income feeds | Seven at 4:40 on an income for four. In 26 normal ladder games every third one stood still from 4:00 to 9:00, with about 80 minerals in the bank | As many as the income keeps busy beside probes, pylons and robotics facilities (`Macro.gates_we_feed`), one more from 500 banked | `BULWARK_GATES_BY_INCOME` |
| Probes stop with every gateway busy | 45 seconds, up to 375 minerals banked | What the gateways can't use buys probes and geysers (`Macro.gates_fed`) | `BULWARK_SPARE_FOR_PROBES` |
| Two of three probes leave the gas when an attack is read | Blink, robotics facility, sentry and stargate then waited for gas one after the other | They leave it when the attack is here. The stargate for phoenixes waits until 7:00 | `BULWARK_GAS_UNTIL_THEY_COME` |
| Warpgates wait for gas on a full bank | All five idle from 5:12 to 5:58 on 300 to 750 minerals | From 250 spare minerals they make zealots, also early on | `BULWARK_NO_IDLE_GATES` |

Three small ones came up when tonight's version was compared with last evening's on the same four games (same income, 14% more army
at 7:00):

| Leak | How big | Now | Switch |
| --- | --- | --- | --- |
| Gas lies unused before the first Blink | 200 to 340 from 3:10 to 4:20 in nearly every game, while the second sentry waited for 4:30 | It comes from 3:10 on when 200 gas is there | `BULWARK_SECOND_SENTRY` |
| Nobody looks at their army from 4:21 to 5:13 | The second sentry's first energy was kept for Guardian Shield | It goes into a scout, unless an attack is read or here (`Recon._cast`) | the same |
| Slow zealots | Zealots from spare minerals: 13 to 18 at 8:00 in quiet games, Charge done at 10:35 | With 8 zealots Charge follows Blink directly (`Macro.charge_due`) | `BULWARK_CHARGE_FOR_ZEALOTS` |

The first ladder game with all of this (TYPHON, Zerg, won at 16:55) showed one more. A zergling flood was read at 3:21 and never came:

| Leak | How big | Now | Switch |
| --- | --- | --- | --- |
| Both nexuses idle although money lies there | 4:05 to 4:45 on 230 to 530 minerals: with probes off the gas and no third nexus yet, 40 probes were all we wanted | With 250 minerals banked, up to 10 probes for the next base are made early, until 6:30 | `BULWARK_PROBES_FROM_BANK` |
| One pylon at a time below 60 supply | Full or nearly full three times from 3:48 to 4:31 | One more on its way with 250 minerals banked | `BULWARK_PYLON_FROM_BANK` |

A copy of that game with and without the fix: 47 probes instead of 40 at 4:45, 60 instead of 54 at 6:11, 3% more minerals collected by 6:00.
The army is the same size or slightly bigger all the way to 7:45, the third nexus comes 11 s later.

**Three building bugs** came up when the orders in the logs of our test games were compared with what was begun in the replays:

| Bug | How big | Now | Switch |
| --- | --- | --- | --- |
| The builder is the closest probe in a straight line | 1 to 10 of about 30 places in the main lie closer to a base below the cliff, on every ladder map. That walk is up to 13 s longer. On Incorporeal every building there was begun 18 to 24 s after the order instead of 4 to 5, and at 6:25 the supply was full for 30 s with up to 550 minerals banked | The walk counts (`Economy.pick_worker`, `ProbeSafety.detour`) | `BULWARK_BUILDERS_ON_FOOT` |
| A place closed off by our own buildings is ordered again and again | A pylon place between two gateways and two pylons 11 times from 6:54 to 12:14, one at a cliff 12 times. The game says yes, the probe walks there, the order vanishes | Skipped. And nothing is begun that would close the way of a probe still walking (`Macro.shut_in`) | `BULWARK_SKIP_SHUT_IN` |
| Pylons without end from 1,500 minerals on | The game's own supply number stops at 200, so 232 was never reached: 123 pylons in one test game, 52 in the ladder loss to NexusPrime, 28 of them after 10:00 | We count pylons and nexuses ourselves (`Macro.supply_made`) | `BULWARK_SUPPLY_POINT` |

**The savings went at every pylon** (found on 2026-12-24 in a ladder game against Zerg whose second base came late). While we save for a
nexus or a tech building, the gateways leave that money alone. But each look at what to build starts with the pylon. When it ordered
one it stopped there, and until the next look, half a second later, nothing was being saved for, so the gateways took what was there.
In a practice game a pylon at 3:00 had left us 170 minerals for the second nexus, and two units got them. The same happened 14
seconds later, and the nexus came at 3:37. Now the bot goes on saving (`Macro._go_on_saving`, `BULWARK_KEEP_SAVING`). Three quiet
openings, one per race, before and now:

| | Terran, Torches | Zerg, Persephone | Protoss, Ley Lines |
| --- | --- | --- | --- |
| Third nexus | 4:33, now 4:11 | 4:10, now 3:59 | 4:15, now 3:58 |
| First colossus or immortal | 5:40, now 5:50 | none by 8:00 | 5:49, now 5:28 |
| Army at 4:00 | 925, now 775 | 1,275, now 925 | 1,275, now 925 |
| Army at 5:00 | 1,725, now 1,900 | 2,150, now 2,150 | 1,975, now 1,625 |
| Army at 6:00 | 2,925, now 2,925 | 3,175, now 3,525 | 3,450, now 3,450 |
| Army at 7:00 | 4,675, now 4,975 | 5,375, now 5,375 | 5,400, now 5,475 |
| Probes at 6:00 | 61, now 65 | 64, now 64 | 65, now 65 |

So one or two stalkers fewer around 4:00, and the same army from 6:00 on with the third base 11 to 22 seconds earlier. When an early
attack is read we don't save for a nexus at all, so this changes nothing there.

"The army is being beaten" (`Army.beaten`) means one of two things. We lost a fifth of the army within 20 seconds, at least 300, and
more than we killed. Or, from 6:00 to 7:30, the enemies seen in the last 40 seconds would beat our whole army, by damage
and health. On paper the first rule was on for 32 s a game in the 14 recent wins and for 180 s in the 9 recent losses. Against Zerg the
rating has to be below 0.6: it counts Blink Stalkers at about half of what they do against zerglings (23 of them rated 0.51 came out
even with 128 zerglings), and probes had stopped at 42 for 90 s with an army that was already bigger.

Why only from 6:00 to 7:30: a probe pays for itself in about 70 seconds, so stopping probes helps only when the fight comes sooner
than that. In the 63 ladder games, a fight followed within 60 seconds this often:

| | 2:45-4:30 | 4:30-6:00 | 6:00-7:30 | 7:30-9:30 |
| --- | --- | --- | --- | --- |
| Their army is worth more than ours | 17% | 19% | 49% | 27% |
| Ours is worth 1.2 times theirs or more | 11% | 13% | 31% | 63% |

So before 6:00 a bigger army at their base is no alarm. One that walks towards us is.

**The third base into an attack.** Opponents who prepared an early attack (four gateways, three barracks or an early roach warren
on two bases) won 15 of 27 ladder games against us, the others 8 of 36. In five of our losses the first fight came 22 to 79
seconds after we had paid for the third nexus. With such a read, 20 army supply stands first now, or it is 5:15
(`BULWARK_THIRD_AFTER_ARMY`).

## Facts worth knowing

- The game takes the money for a building when the probe gets the order, and gives it back when the probe is stopped or dies.
- `get_available_abilities(ignore_resource_requirements=True)` ignores cooldowns as well, so it can't tell which warpgates are
  ready. Cooldowns measured on the 4.10 client: Zealot 20.0 s, Stalker and Sentry 22.9 s, High Templar 32 s.
- The first two probes of a patch do nearly all the work. A third one is worth something only on the patches far from the nexus.

## Tests

All against CheatInsane with the same seed for both versions, unless it says otherwise.

**Round one, 12 pairs of 10-minute games** (4 maps, 3 races). Army built so far, value plus losses:

| | 6:00 | 7:00 | 8:00 | 9:00 | 10:00 |
| --- | --- | --- | --- | --- | --- |
| Before | 3,140 | 4,526 | 6,621 | 8,745 | 11,379 |
| Round one | 3,098 | 5,084 | 7,326 | 9,381 | 11,541 |
| Better in | | 11 of 12 | 12 of 12 | 11 of 12 | 7 of 12 |

The price is income: 7 probes fewer from 7:00 on, and 4% less collected by 10:00. The attacks that beat us come between 6:30 and 9:00.

**Round two, 6 pairs of openings** (2 maps, 3 races): core at 1:27 instead of 1:32, Warp Gate research 5 s earlier, army supply at 4:00
14.7 instead of 12.0, probes 36.7 instead of 37.2.

**Round three, 4 pairs of 10-minute games.** One game lost 14 probes and its army to 40 zerglings at 3:30. There the army was worth
2,394 instead of 1,747 at 7:00, and 16% more army had been made by 9:00, with the third nexus two minutes later. The other three
games were quiet enough that little or nothing changed.

**Second sentry, 3 normal openings** (practice opponents that expand, one per race, `tools/rush_lab.py`): a scout at 4:25 to 4:28
as well. Army value 3,025 instead of 2,500 at 4:00 in all three together, 5,825 instead of 5,400 at 5:00, equal at 6:00. Same probes, third
nexus 1 to 5 s later.

**Practice attacks** (`tools/attack_lab.py`: the units that beat us on the ladder, at the same seconds, 1.25 times our usual army).
"Held" means two bases, 35 probes and 70% of their army at 9:30. One game each, and the last rules were still being added, so read
the table as a whole.

| Attack | Before | Now |
| --- | --- | --- |
| Enyo | held, army 3,275 left | held, army 7,600 left |
| Vesper | lost at 8:03 | held, 51 probes |
| Vesper, second game | lost at 9:09, 3,100 killed | still there with 53 probes, 10,400 killed |
| Enyo, second game | lost at 9:12, 5,400 killed | army won, 9,725 killed, but only 9 probes left |
| LiquidZ | lost at 8:34 | lost at 8:23 in one game, army won in the other |
| Seraph | lost at 8:27 | lost at 7:42 |

What still beats us there is probes dying while the army stands somewhere else. `bot/probe_safety.py` is about that.

**Long games** (seed 21, Ultralove). Protoss: won both, at 14:34 before and 15:23 now. Terran: a tie at 20:00 before. The new
version first lost at 11:00, because it had just paid for the third nexus when 16 units came at 4:05. With "army before the third
base" it held that attack and had five bases and 190 supply at 15:00. Zerg: won at 19:07 before. The new version stood still from
7:16 to 8:30 waiting for Blink's gas. With that fixed it had 60 probes at 10:00 instead of 48, still behind the 70 of the old one,
which took its natural a minute earlier after the first fight. It then lost its army in an attack from 12:28 on, and "units first"
stayed on for six minutes. Dead probes were not replaced, 64 became 29, and at 20:00 it was losing. Since then the rule ends after
90 seconds, because a probe pays for itself in 70.

## The long games, played again

The nine long ladder games we did not win on 2026-12-22 and 23 (17:53 to 45:00), against copies of the same opponents: the same units
at the same times, 30% more of them (`tools/ghost.py REPLAY --strength 1.3`), one game each, version of 2026-12-24 05:09 UTC. All
nine were won:

| Opponent | On the ladder | The copy | Killed / lost |
| --- | --- | --- | --- |
| Prodoc | lost 17:53 | won 12:10 | 20,200 / 1,200 |
| Vesper | lost 18:36 | won 12:02 | 28,925 / 4,425 |
| Vesper | lost 31:42 | won 11:59 | 29,425 / 5,975 |
| Blinkstep | lost 21:10 | won 13:11 | 23,950 / 4,125 |
| Enyo | lost 30:00 | won 12:29 | 24,175 / 2,825 |
| LoveBuzz | lost 25:24 | won 14:47 | 30,350 / 4,050 |
| v1 | lost 19:52 | won 17:44 | 25,250 / 4,025 |
| PaperCuts | tie 45:00 | won 17:45 | 29,050 / 11,800 |
| Voltron | lost 35:29 | won 19:32 | 32,600 / 3,700 |

Not nine wins to count on, and not stable either: played again an hour later, the copies of v1 and Voltron stood undecided at 20:00
(next section). A copy only walks at us: no focus fire, no spells, no upgrades, tanks never
siege, and it does not answer what we do. Copied ladder attacks that start between 5:20 and 8:40 are harder: four of seven were held,
and the fight at home decided the other three, not the money. That was spent in all seven.

## Full supply and a full bank

At 200 supply the bank grows by almost 2,000 minerals a minute, and nothing changes until somebody dies. Copies of two Terran
opponents (v1 and Voltron) stood undecided at 20:00 like that: we had 23,000 minerals, 12 to 20 gateways, and had lost next to
nothing. Three reasons, three changes:

| Reason | How big | Now | Switch |
| --- | --- | --- | --- |
| The gateways fill the supply before the units that win against Terran are out | Full at 9:00 with one colossus of the six we want, two to three immortals and 45 stalkers and zealots. The third to fifth phoenix took the last room, from 190 supply on | The gateways leave room for the next two units of each robotics facility and for the phoenixes. Right after a lost fight they fill it | `BULWARK_ROOM_FOR_PLAN` |
| Attacks set out because of the bank and turn round when they meet the army | Seven times from 10:45 to 17:29 | A worse trade is good enough when we have more bases, see below | `BULWARK_BANK_PAYS` |
| 12 gateways, because the main is full | They bring back 5,400 of army a minute, 20 bring back 9,000 | From 2,000 minerals at full supply, a gateway that fits nowhere gets a pylon at another base | `BULWARK_BANK_GATEWAYS` |

**When does a bad trade pay?** 68 ladder games have 21 moments with full supply and 3,000 minerals banked in which 40 seconds
cost us 1,500 or more. Two minutes later we were full again, or nearly, after 19 of them. The other two were in games we lost:

| Game | Trade | Army before | Bases | What happened |
| --- | --- | --- | --- | --- |
| Voltron, 12:25 | 5,650 for 1,450 | 9,625 against 6,325 | 5 against 9 | They had 4,900 minerals banked and rebuilt too |
| Blinkstep, 13:05 | 3,050 for 2,100, then everything | 10,350 against 11,050 | 5 against 5 | 10,000 minerals and 12 gateways made 11 units every 20 s, and their army killed those as they came |

In the games we won, 11 of the 14 such trades were against somebody with next to nothing in the bank, the other three against
less than half our army. A bank can't be scouted, bases can. So:

- The bar goes down by log2(our bases / their bases), at most 1.5, and only as far as bank and gateways bring the losses back
  within a minute. We know their number of bases well: right in 33 of 42 looks after 8:00, one short in 7.
- Not at all when what is left of them after the fight would be stronger than what we have left and make in a minute.
- The same allowance holds for calling off a running attack, or it would leave halfway (`Judge._going_wrong`, `bad_trade`).

**Three quick games with all of it, no errors.** Copies of ladder opponents with 30% more units, one game each:

| Opponent | Before | Now |
| --- | --- | --- |
| v1 (Terran) | undecided at 20:00 (won at 17:44 an hour earlier), one colossus and three immortals begun by 10:03 | won at 16:33, four colossi and three immortals by 10:03, then 12,750 killed for 4,500 in the minute after 13:00 |
| Voltron (Terran) | undecided at 20:00, 14,300 killed (won at 19:32 an hour earlier) | still undecided at 20:00, but the last base was gone at 19:45: 33,400 killed for 6,675. Four attacks turned back until 13:28, at 15:36 it stayed in a fight it used to leave |
| Prodoc (Protoss) | won at 12:10 | won at 11:43 |

A copy never runs out of money, so the bases we destroy do nothing to it, and it does not come after us when a fight goes wrong. The
ladder has to show whether these trades are as good against somebody who does.

## On the ladder

`python tools/ladder_numbers.py` shows probes, army and bank minute by minute in the newest ladder games, next to the average of the
games before them. The ten ranked games from 06:28 to 13:10 UTC on 2026-12-24, all with everything above in them, 9 won (six
Terran, two Zerg, one of two Protoss), against the 25 games up to 03:32 UTC, 16 won:

| Minute | 5 | 6 | 7 | 8 | 10 | 12 | 14 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Probes | 47 | 60 | 66 | 67 | 61 | 67 | 70 |
| Probes, before | 41 | 53 | 64 | 67 | 68 | 67 | 65 |
| Army | 1,968 | 2,978 | 4,070 | 5,375 | 7,212 | 9,764 | 10,117 |
| Army, before | 1,772 | 2,660 | 3,974 | 5,950 | 8,214 | 8,858 | 7,988 |
| Army lost by then | 48 | 228 | 882 | 1,895 | 3,712 | 5,621 | 11,283 |
| Army lost, before | 174 | 252 | 376 | 520 | 2,340 | 4,952 | 10,977 |
| Army killed by then | 105 | 240 | 980 | 2,065 | 4,870 | 9,450 | 18,050 |
| Army killed, before | 329 | 485 | 714 | 1,025 | 3,954 | 8,531 | 12,215 |
| Minerals banked | 98 | 118 | 208 | 132 | 702 | 1,704 | 1,956 |
| Minerals banked, before | 58 | 73 | 113 | 60 | 700 | 3,245 | 5,384 |

Nearly full supply (185 or more) with 3,000 minerals unused: 115 seconds a game, before 240. Ten games are few, and the other changes
of that night are in them too, so this shows that the money is spent, not that spending it won the games.

What is left, looked at and not changed:

- **Minerals that wait against Terran**: 900 to 1,500 of them at some point from 8:20 to 10:20 in 3 of 6 ladder games, up to 1,680 in
  three quick games. Gas is what is missing: six geysers feed colossi, immortals, stalkers and upgrades. The rest would have to
  become zealots, and a zealot takes the place of a unit that is worth more half a minute later.
- **Gateways that wait after a fight** although 14 supply is free and 800 minerals lie there: 90 seconds in all in the ten fights
  against Terran that cost us a tenth of the army within 20 seconds, each followed for 90 seconds. More gateways would not help, the
  room is kept for colossi and immortals.
- **Geysers** bring what three probes each can carry in 52 of 67 looks, one a minute from 5:00 to 11:00. The others are mostly raids
  and attacks: two Banshees killed 67 probes in the game against Reynard (fixed since, `bot/flak.py`), and the loss to Minomega.
