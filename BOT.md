# Bulwark: how the bot plays

Macro Protoss that is safe early and attacks from the mid game. Out-mine the opponent, scout constantly,
hold early attacks at home, then from about 10:00 keep hitting their outer bases so they can't take the whole map. Built on [python-sc2 (burnysc2)](https://github.com/BurnySc2/python-sc2) 7.3.

| Module | What it does |
| --- | --- |
| `bot/economy.py` | Assigns every probe its own patch (2 per patch, 3 per gas), perfect opening split, rebalances oversaturation, and **speed mining**. |
| `bot/probe_safety.py` | **Probes run from raids:** when a mineral line is being shot up, its probes mine at a quiet base until it is over. Works out in minerals whether leaving is cheaper than staying (`BULWARK_PROBE_SAFETY=0` switches it off). Against a few raiders with none of our army near, the probes fight them together if they win that (`BULWARK_PROBES_STAND=0`). Against 5 or more zerglings nearly all of them fight to the end, or nobody, and they gather before the zerglings arrive (`BULWARK_STAND_SWARM=0`). Burrowed lurkers that no observer sees count as raiders too. See [research/probe-safety.md](research/probe-safety.md). |
| `bot/probe_fight.py` | **How probes fight:** they walk through each other to the enemy, as they do when they mine, and a hurt one steps out before the shot that would kill it (`BULWARK_PROBE_FIGHT=0`). Against 5 or more zerglings they bunch up on one mineral patch, hit the weakest one in reach and step back while the weapon cools down: 16 probes beat 10 fast zerglings (`BULWARK_PROBE_BUNCH=0`). The same when all their workers attack at the start (`BULWARK_BUNCH_WORKERS=0`). |
| `bot/safe_way.py` | **Ways around raiders:** probes that have to go walk around the enemy, or wait at a quiet spot until they can go back (`BULWARK_SAFE_WAYS=0`). |
| `bot/prism.py` | **Warp prism worker transfers** to each new base. |
| `bot/front_prism.py` | **New units arrive at the front:** the warp prism flies behind our attack and opens when a fight or a base is reached. Off with `BULWARK_FRONT_PRISM=0`. |
| `bot/scouting.py` | Remembers every enemy unit/structure seen, finds their army (biggest recent group) and siege units near our bases. Says when an army is **coming**: a group that has walked towards us for some seconds, or stands right in front of a base, with its base, place and value (`incoming_army`). |
| `bot/early_scout.py` | **The probe scout until 4:40:** leaves with the first pylon, tours their main without crossing the mining lanes, backs off before anything can hit it, and goes back in when a rush would show. A second probe searches our half of the map when their main looks too empty. See `research/early-scouting.md`. |
| `bot/split.py`, `bot/posts.py` | **Army position between fights:** two halves at our two outermost bases when we are ahead, together between them when not, and together where both are in reach when their army could be at one before our other half (`BULWARK_TOGETHER=0`). |
| `bot/rovers.py` | **Roaming stalkers** for vision of the middle, left and right, with a blink escape. |
| `bot/lookouts.py` | **Where lookouts stand** while nobody knows where their army is: two of them see 87% of the ways to three bases, the one on the shortest road saw 38%. |
| `bot/recon.py` | **Hallucinated phoenix rotation** (sentries cast as energy allows, staggered, so one scout is always up from ~7:00) and **two real phoenix guards** over our mineral lines and drop paths. |
| `bot/midgame.py`, `bot/templar.py`, `bot/hunters.py` | **On against Terran only** (`BULWARK_TECH=auto` or `none` overrides): High Templar with Storm, Archons, extra immortals and a phoenix hunting group, chosen by scouting. Results per race: `research/mid-game-units.md`. |
| `bot/pvz.py` | **What to build against Zerg:** stalkers first, then up to three colossi, or Void Rays if the enemy is mostly roaches, and Carriers once 28 stalkers stand. `BULWARK_PVZ=0` turns it off, `BULWARK_PVZ_COLOSSI=0` only the colossi. Results: `research/against-zerg.md`. |
| `bot/airsupport.py` | How Void Rays, Carriers and Tempests fight: behind the stalkers' front line, what can shoot up first, out when their shields are gone. Carriers step back while their interceptors keep hitting. Tempests shoot flyers from 13 cells, step back while they reload, and all pick the big ship with the least health. |
| `bot/pvp.py` | **Army against Protoss:** immortals from an early robotics facility, later disruptors, zealots with charge and archons beside the stalkers, stalkers again when their army flies. `BULWARK_PVP_ARMY=0` turns it off. Results: `research/pvp-army.md`. |
| `bot/pvt.py` | **Army against Terran:** three colossi first, two of them by the first big push at 6:20 to 6:40, then immortals and colossi by turns, from two robotics facilities beside the stalkers; by turns from the start against marauders without marines, immortals only against many Vikings, stalkers when their army flies. `BULWARK_PVT_ROBO=0` turns it off, `BULWARK_PVT_SPLASH=0` only the early colossi, `BULWARK_PVT_EARLY=0` brings them at 7:00 to 8:00 again, after Twilight Council and forge. Results: `research/against-terran.md`. |
| `bot/lance.py` | Colossi: aim where the beam burns the most, keep their distance while they reload. `BULWARK_LANCE=0` turns it off. |
| `bot/chase.py` | Zealots without Charge on an attack: whoever runs two seconds and gets no closer hits a building instead. `BULWARK_CHASE=0` turns it off. |
| `bot/build_read.py` | Turns sightings into a read of the opponent's plan (proxy, 12 pool, zergling flood, one base, timing attack, air, cloak, banelings, greed, worker rush) and a response. |
| `bot/macro.py` | Probes to 70, supply ahead of production, gas, expansions, gateways, forge/twilight/robo, upgrades, chrono boost. While the army is being beaten (`Army.beaten`) only units and pylons are bought. Buildings about to die are cancelled. What leaked and what was fixed: `research/spending.md`. |
| `bot/wall.py`, `bot/wall_planner.py` | **Natural wall from terrain, any map:** finds the natural's choke as a minimum cut of the ground grid, then puts one gateway and its pylon where they narrow the way in the most, leaving at least 3.5 cells. Tested on 15 maps (`tests/test_wall.py`, `tools/wall_preview.py`). |
| `bot/base_spots.py` | Asks the game at the start whether a nexus fits on every base spot and moves the wrong ones (Ley Lines, Magannatha, sometimes Torches). Spots that get blocked later are skipped for a while (`Macro.next_base_spot`). |
| `bot/openings.py`, `bot/third_base.py` | **Ways in:** every opening ground armies can use into a set of bases, with its width. Picks the third base that leaves the least to defend, and has probes mine away a mineral wall in front of it (Torches). |
| `bot/layout.py` | **Main base layout from terrain, any map:** blocks of four buildings around a column of three pylons, 3-cell lanes between them, a wide road to the ramp, mining lanes free. Before each order it checks that nothing gets sealed in. Tested on 24 starting positions in random build orders (`tests/test_layout.py`, `tools/layout_preview.py` draws them). |
| `bot/front.py` | **Room to fight at the other bases:** pylons and gateways that don't fit in the main stand beside the way from a base to the enemy, not in it (`BULWARK_CLEAR_FRONT=0`). With 800 minerals banked and no place left they come closer to it (5 cells instead of 8) and further out from the nexus. |
| `bot/defense.py` | Pylon + shield batteries + cannons at each base facing the enemy, extra cannons by the mineral lines vs air/cloak, Battery Overcharge in fights. |
| `bot/engage.py` | **Group fights:** gather before attacking, blink onto siege units, wide arc with flanks (off by default). |
| `bot/judge.py`, `bot/fight_sim.py` | **Which fights to take:** once armies meet, plays the fight out over the real terrain and decides for the whole group: go in, keep the distance, or leave together. See [research/fight-choices.md](research/fight-choices.md). |
| `bot/answer.py`, `bot/way_home.py` | **Defence in several places:** the army meets their biggest group, a few units each raid. One fixed way home for a group that leaves a fight. |
| `bot/combat.py` | Judges a fight from damage and hit points, and picks one answer for the whole army: fight, hold, or fall back together. Off by default (`BULWARK_GATHER=1`): no gain in tests. |
| `bot/strike.py` | The mid-game attack: when to go, which base, when to come home, reinforcements. |
| `bot/march.py` | An attack on its way: walks past what can't hurt it, doesn't stop on ramps, arrives together. |
| `bot/regroup.py` | **An army in parts meets first:** when we would join a fight at home one group after the other, it compares that with meeting at another base for some seconds. New units follow a whole-army attack in groups of 8. |
| `bot/cliffs.py` | **An army behind a cliff:** when they are close but the way round is long, the army waits at the base they will come to, or goes round in one piece. |
| `bot/recall.py` | **The Nexus brings a group home at once:** a strike or a called-off attack, when they are needed at home or being chased. |
| `bot/warpin.py` | Picks the pylon from which new units reach the army first: 3.8 s next to a nexus or gateway, 11.4 s elsewhere. |
| `bot/nova.py` | Our own disruptors: rolls their shots into the thickest clump, steers them until they go off, keeps the disruptors behind the army. Against Protoss only so far. Results: `research/pvp-army.md`. |
| `bot/buried.py` | **Burrowed lurkers without an observer:** the game stops listing them a second after they went down. The bot remembers the place, or reads it from the spines they shoot, and until an observer is there everybody leaves their reach by the closest side and stays out. |
| `bot/parts.py` | **An error in one part doesn't stop the others.** The army's step is made of about thirty parts, the economy's of fifteen. They used to run one after the other, so with one of them broken everybody after it stood without orders until the end of the game. Each part runs on its own now, and so does each unit's control in a fight. |
| `bot/orders.py` | **Several orders for one unit in the same look:** the last one counts, also when the unit is already doing that. python-sc2 leaves such an order out, and the unit got the one before it (`BULWARK_LAST_ORDER=0`). |
| `bot/dodge.py` | Gets units out of storms, ravager and disruptor shots and nukes, and probes away from banelings. Runs last in every step and overrules everything else. Results: `research/dodging.md`. |
| `bot/army.py` | Gateway production by target mix, warp-ins at the front, defend/attack modes, stalker kiting/focus/blink, zealots, sentries (Guardian Shield), observers, probe pulls vs early rushes and proxies. Units step away from **invisible enemies** until an observer is there. |
| `bot/rush.py` | **Early rushes, until 6:30:** compares both armies by damage and hit points, buys units before anything else while weaker, fights zerglings and zealots as one group with the probes, then kills enemy buildings on our side of the map. See `research/early-rushes.md`. |
| `bot/locusts.py` | **Locusts of Swarm Hosts:** they cost nothing, so the defence took them for nothing. Now each counts 100 when our bases are attacked, and probes leave earlier. Off with `BULWARK_LOCUST_WORTH=0`. |
| `bot/worm.py` | **Nydus worms at our bases:** the closest units shoot one before it opens (14 seconds), probes help only when no units are near. Off with `BULWARK_WORMS=0`. |
| `bot/cannon_watch.py` | **A cannon rush:** read from a Protoss forge before 1:30, or a pylon or cannon beside our natural. One probe walks around our natural until our nexus there is finished, 6 to 10 kill cannons before they are finished, units kill the pylons, and the second nexus starts as soon as no cannon is left. Nobody goes when finished cannons would shoot at them for too long, and nobody mines in reach of one. Off with `BULWARK_CANNON_WATCH=0`. Results: `research/early-rushes.md`. |
| `bot/bunker_watch.py` | **A Bunker beside our natural:** the probe that placed our nexus stays while an SCV waits there or a Terran's main looks empty, four probes kill the SCV that builds, the first four units a finished Bunker. With their barracks at home it is no hidden army, so the nexus is not cancelled. Off with `BULWARK_BUNKER_WATCH=0`. Results: `research/early-rushes.md`. |
| `bot/unblock.py` | **Something on the spot of our second nexus, until 5:00:** an enemy pylon, engineering bay, hatchery or a worker that just stands there. 8 to 12 probes kill the building at once, three chase the worker, and the nexus still comes before the Cybernetics Core. Not while enemies that can fight or finished cannons are near. Off with `BULWARK_UNBLOCK=0`. Results: `research/early-rushes.md`. |
| `bot/spies.py` | **Spies above our bases:** while nobody attacks, up to three close stalkers walk over and shoot overlords, overseers, changelings and visible observers, then go back. **Enemy buildings on our side, from 8:00 on** (before that `bot/rush.py` does it): five go for a pylon or any other building beside ours, ten for a base that is closer to ours than to theirs. Off with `BULWARK_INTRUDERS=0`, everything with `BULWARK_SPIES=0`. |
| `bot/flak.py` | **Flyers over our probes:** counts only units that can shoot up. The gateways make Stalkers next to the base that is hit until that is enough, some come back from an attack, and once flyers were here, Stalkers stay home. Off with `BULWARK_FLAK=0`. |
| `bot/airwatch.py` | **Mutalisks over our probes:** once 5 or more raided a base apart from their ground army, Stalkers worth as much as the flock (at most 45% of who is at home) wait between the inner mineral lines, step up to the base the flock will reach first, and blink over the cliffs on the way. Everybody else ignores the mutalisks. Off with `BULWARK_AIRWATCH=0`. |
| `bot/shipwatch.py` | **Battlecruisers that jump into our bases:** from the first ship or Fusion Core we see, Stalkers come before everything else, five for each ship and five more, and up to three stargates make Tempests behind a Fleet Beacon (`BULWARK_FLEET_TEMPESTS=0`: Void Rays). Some of the Stalkers wait in the main, the Tempests at the base the ships came to last, also while everybody else attacks. When ships come, everybody who can shoot up gathers just out of their reach, goes in when there are four for each ship, and all shoot at the same one. Off with `BULWARK_SHIPWATCH=0`. Results: `research/against-terran.md`. |
| `bot/drops.py` | **Drops:** a Medivac, Warp Prism or Overlord that comes near our bases without its army counts as an enemy worth what it probably carries, from the moment we see it. A squad of the right size leaves for the mineral line it flies to, Stalkers shoot it before those who are out already, the gateways make Stalkers next to that base, and the probes leave 2.5 seconds before it is there unless enough of ours wait for it. Off with `BULWARK_DROPS=0`. Results: `research/against-terran.md`. |
| `bot/runby.py` | **Raids at full supply:** full, 1,500 minerals in the bank, and for 10 seconds they had too much army for an attack of ours: 6 to 12 Zealots with Charge walk around their army to the base furthest from it, kill workers, then the townhall, then the next base, and don't come back. The bank replaces them. They leave when a scout has just seen most of his army (or after 30 seconds more), and look at the next 45 cells of their way every 2 seconds: his army there means another way, another base, or home. Off with `BULWARK_RUNBY=0`. |
| `bot/early_positions.py` | Where the first units stand until 6:30: an arc behind the natural's opening, plus a stalker by the main minerals against reapers, oracles and drops, helped by every stalker that is next to the intruder. Predicts where a reaper enters. See research/early-attacks.md. |
| `bot/glaives.py` | **An early attack on a greedy Zerg:** two bases, nothing but Adepts with Resonating Glaives, and 16 of them leave together at about 4:35. They go from base to base and hunt drones, with shades that run ahead and that the whole group jumps to, then tear down his pool and hatcheries. New ones follow in groups of 8, and from 6:00 on the normal game goes on. Against Atlas, the best bot on the ladder, from the start. Against any other Zerg our probe scout decides between 2:00 and 3:25: he has three bases, or few zerglings in the half of his main that it has searched, and no Roach Warren (`BULWARK_GLAIVES_GREEDY=0` is off). `BULWARK_FOUR_GATE`: 0 never from the start, 1 only against the opponents in `FOUR_GATE_AGAINST`, 2 against every Zerg (for tests). Why and results: [research/atlas.md](research/atlas.md) |
| `bot/four_gate.py` | How the group of such an attack gathers, walks, fights and ends (used by `bot/glaives.py`), and an older plan: gas steal, three gateways on one base, Stalkers at 3:20. It lost its only real match against Atlas and is off (`BULWARK_EARLY_PLAN=gates`) |
| `bot/skirmish.py` | **Small fights against Protoss until 6:30:** the whole group fights, or the whole group goes back to its place, and up our ramp when they are more than twice as strong. Those who are near count against everybody of theirs seen near the fight in the last 10 seconds. Nobody runs after them, nobody walks up alone, a unit steps back while it reloads when more of theirs reach it than of ours can shoot back, and hurt ones leave until their shields are back if the others are strong enough without them. Off with `BULWARK_SKIRMISH=0`. Why and results: [research/early-attacks.md](research/early-attacks.md). |

## Game plan

- **Opening (race-neutral, safe before the scout returns):** 14 pylon, 15-16 gateway, gas,
  nexus (~1:15), Cybernetics Core (~1:35), second gateway in the main (~2:00), warpgate, stalkers and a
  sentry. At most 2 zealots before 6:00 unless a rush is read.
  An early pool or a proxy gets a second gateway at once and units before everything else, and probes join when that
  wins the fight. From 2:30 on, once our first units are twice as strong as every zergling seen and not killed, the
  early pool counts as over and the second base goes down (`BULWARK_POOL_OVER`), sooner when our scout has seen their
  second base and the few zerglings at home (`BULWARK_POOL_AT_HOME`). See `research/early-army.md` and `research/early-rushes.md`. Against Terran and Protoss the nexus waits
  until 1:22 at most while the scout has not seen a gateway or barracks: then they are hidden, and a nexus that has just
  been started is cancelled once we find them (`research/early-scouting.md`). No probe harass (dropped 2026-12-21: not worth the probes).
  Against a known Protoss the nexus waits for a second gateway (PvP).
- **Mid game (herO's skeleton, see `research/pro-study/hero.md`):** third nexus ~3:45-4:00,
  twilight once 8 army supply stands (~3:30) and Blink first against every race (Charge from 9:00, against Protoss or with 8 zealots 6:30), forge and +1 weapons ~4:30, gateways scale with
  probes to ~10, robo ~5:30 for an observer and the logistics prism (against Protoss 3:50, for immortals; robo and observer first when a starport tech lab, a very early
  starport, a dark shrine or an invisible unit is seen), fourth ~7:00, second forge. From 6:00 on gas is what the army waits for,
  so the two assimilators of a new base start 28 s before its nexus is done (`BULWARK_GAS_AHEAD=0`: after it).
- **Natural wall:** pylon at the natural's choke once two gateways are down (~2:05), the third gateway beside
  it (~2:55). Together they leave a way in about 4-5 cells wide. The army waits just behind that gap while
  the natural is the front.
- **Third base:** the one with the fewest and narrowest ways in, counted together with the natural, not
  simply the closest one.
- **Main base:** each block opens with its middle pylon, which powers all four buildings; the other two pylons
  come later as supply, so one lost pylon doesn't switch gateways off. Robos and gateways that still train units
  only go where units can walk out. Mains hold 13 to 21 buildings; later ones go next to pylons at other bases.
- **Upgrades:** first forge ~4:40 (weapons), second forge at 6:00 (armor) so both run together. Against Terran colossi and their longer range come before Blink and both forges
  (6:00 to 6:45, `BULWARK_PVT_EARLY=0` for the old order), see `research/against-terran.md`, "The push at 6:20".
  Against Terran the gateways make no zealots from 160 supply on, unless units are dying: at full supply a stalker is worth much more
  (`BULWARK_PVT_ZEALOT_SUPPLY=999` for zealots until 200).
- **No static defense** (Noah, 2026-12-22): no batteries or cannons; vision instead. `BULWARK_STATIC_DEFENSE=1` brings the old natural 2 batteries + 1 cannon, other bases 1 + 1 back for A/B tests. A read of danger adds
  batteries/cannons at the natural, holds the next expansion and adds gateways.
- **Sentries:** 1 with the core, 2 by 4:30 (from 3:10 when 200 gas lies unused), 3 by ~5:45, so from ~7:00 a hallucinated phoenix is always scouting the enemy half. A 4th and 5th (7:00, 8:20) only while the army is healthy (6 other units per sentry, not under threat); from the 4th on every second phoenix watches the counterattack routes instead of their side. From 2 sentries on one always keeps 75 energy for Guardian Shield, but not before 5:30 while nothing attacks: scouting comes first.
- **Stargate ~5:00** (4:00 if air or drop units are seen) for 2 phoenix guards. Not against Zerg, see the next point.
- **Against Zerg, stalkers first** (from 4:00): no zealots, phoenix guards, second forge or prism until about 9:00. That gives
  28 instead of 20 stalkers at 7:00, when the first flood of zerglings and roaches comes. The robotics facility follows from
  4:50 with 11 stalkers and the bay from 5:30 with 14, then 3 colossi in a row, the first one out at about 7:20, because floods
  of zerglings and hydralisks beat stalkers alone (`BULWARK_PVZ_EARLY=0`: a minute later). If more than half of their army is
  roaches, 4 Void Rays come instead (Stargate from 5:00, or after 2 colossi once the bay is paid for), and when
  mutalisks or a spire are seen the 2 phoenix guards. Carriers, up to 8, come from spare gas after the first 2 colossi and 28
  stalkers. Weapons 2 comes before armor 1, because with it a colossus kills a zergling in one shot (`BULWARK_PVZ_WEAPONS_FIRST=0`:
  armor 1 first).
- **Stalkers with Blink are the core of the army** (Noah, 2026-12-22): 80% of gateway units, 10% zealots, 10% sentries.
  Zealots fill in when gas runs out, and lead only against an early pool until 5:00. Sentries walk and fight behind the
  middle of the stalkers and cast Guardian Shield when three or more ranged enemies are about to hit them.
  Against Protoss from 7:20: 50% stalkers, 40% zealots, 10% sentries, beside up to 10 immortals and 6 archons.
- **Taking a fight** (`bot/engage.py`): when attacking, the first stalkers to arrive wait out of siege range (at most 10
  seconds) until 70% are there, instead of running in one by one. When clearly stronger, groups of 4-5 blink next to
  siege tanks, colossi, disruptors and lurkers. `BULWARK_CONCAVE=1` adds a wide arc with flanks. It wins staged fights
  but did not help in full games, so it is off.
- **Army position:** on two bases it waits in an arc behind the natural's opening, with one stalker by the main minerals against
  reapers and air harass (until 6:30). From 5:00 (`bot/split.py`, `bot/posts.py`), with three or more bases:
  - **We have the bigger army** (1.3x our best guess of theirs, with what they probably made since we last saw it, and at least 6 units per half): half of every unit type
    stands at each of our two outermost bases, measured by walking distance from the enemy. A raid is handled by one half
    if it clearly wins; anything bigger, and siege units near our bases, brings both halves together at once, also when scouts only see it coming.
  - **We don't:** the whole army waits together between those two bases, instead of all at the newest one.
  - **Their army is close** and could be at one of the two bases before the other half of ours: everyone waits together, at the
    base it goes to, or in between while it can still go to either. The first few units that walk towards us count for all of
    their army that could have walked there since we last saw it (up to two minutes ago).
    Flyers on their own don't: while less than half of the army we know of flies, three Banshees are a raid, whatever they are worth
    (`BULWARK_AIR_SQUADS=0`). In a test game they pulled 35 units to one base, and the push met 12 of them at the other one.
    It stays where it is as long as both bases are reached 3 s before them, as another place would win less than 2 s, and once
    they could be there in 6 s: nobody walks to and fro in front of an attack, or to the base the first few seem to go to
    (`BULWARK_ONE_PLACE=0`).
  - **The roads.** Lookouts stand on the way from their army to each of our two outermost bases (`BULWARK_BOTH_ROADS=0`: only to where we wait), and the army
    faces along the one to where it waits (`BULWARK_FACE_THE_ROAD=0`). A nexus still being built moves nobody while their army could come (`BULWARK_TOGETHER_READY_ONLY=0`),
    and the first few units of an army we wait for are no raid, nor are the last few of one that we already face (`BULWARK_ANSWER_FRONTS=0`).
- **Who a stalker shoots:** the enemy whose death saves us the most damage per shot it still takes, counting the shots of the other stalkers that are on their way. `BULWARK_FOCUS=0` brings back "the weakest first".
- **Carriers and Brood Lords:** stalkers go straight for the ship, past what stands in front of it, and leave its Interceptors and
  Broodlings alone (archons too), unless they would have to walk around a cliff. Before, 4 Carriers beat 16 stalkers in staged fights
  without losing one. `BULWARK_MAKERS_FIRST=0` turns it off.
- **Enemies we can't see properly.** Units that shoot from fog or high ground are shown by the game with their exact place, so they count and are attacked like any other. Dark Templar, Banshees and Ghosts without detection are shown too, but can't be attacked: our units leave their range, and an observer goes there. A strike takes an observer along when it has to expect them or when most of the army goes, waits for one once we know of lurkers, and goes home if it loses units to something it can't hit. Burrowed lurkers are not shown at all without an observer, so the bot remembers them (`bot/buried.py`). When the last observer is dead and such enemies are near, a colossus in production is stopped for a new one, and from 8:00 there are two: one over the army, one at our bases. `BULWARK_BURIED=0`, `BULWARK_EYES_AT_ONCE=0` and `BULWARK_SECOND_OBSERVER=0` turn these off.
- **Lookouts:** at most a quarter of the army (or 2 units). While nobody has seen their army for 90 s, two (from 16 units on three) stand
  where they together see most of the ways to our bases, 30 to 46 cells out (`bot/lookouts.py`, `BULWARK_WATCH_LINE=0` for the old single one
  on the shortest road). Once we know where their army is, the roads from there come first, and our next expansions last. With fewer
  than 16 units all of them come home as soon as a push is on its way, a bigger army keeps them out until at least half of the army we know
  of is coming (`BULWARK_EYES_STAY=0`): the first few may be a feint. From 5:30, with 8 and 14 stalkers, one and then two **rovers**
  (`bot/rovers.py`) keep walking the left and right side of the middle, always to the place not seen for the longest.
  They leave when something stronger is near and blink away when it is about to shoot. All come home during a big attack.
  A lookout that gives up its place walks home around them and takes no orders from the army until it is there. Nobody goes back
  for 30 seconds to a place where one died.
- **Fights** (`bot/judge.py`, from 6:30; `BULWARK_JUDGE=0` for the old rules): once a second the bot plays the fight in front of it out over the
  real terrain. Clearly stronger, everyone goes in and nobody steps back (against Marines and Marauders only far stronger: they walk backwards faster than
  we follow, `BULWARK_CLOSE_IN_BIO`). About even, stalkers keep their distance while they reload. Weaker,
  everyone leaves together, shooting on the way, to one base; at our own bases nobody runs. After leaving, attacks go somewhere else for 90 s.
  Away from home with more than about 1.4 times what they have there, an even trade is good enough to stay (`BULWARK_JUDGE_LEAD`), and
  once we have gone in, only real losses turn us round (`BULWARK_JUDGE_LEAD_IN=0` for the old rule). What the head of a column lost while
  it waited for the others doesn't count against all of them (`BULWARK_JOINED`).
  A Planetary Fortress, bunkers, cannons and spines are part of that fight, also without units beside them; the workers that repair
  them are shot first (`BULWARK_FORTS`).
  At full supply, with money banked and more bases than they have, even a losing trade is good enough if our gateways replace it within a
  minute and what is left of them can't finish us (`BULWARK_BANK_PAYS`).
  Their units out of sight count too, if we saw them in the last two minutes and they had the time to walk there.
- **Defence** (`bot/answer.py`, from 6:30; `BULWARK_ANSWER=0`): the army goes for the most valuable group of attackers, and small groups get a few
  units each. Before, it went for whatever enemy was closest to the middle of our bases. From 7 units on this also holds before 6:30, there
  only for tiny groups: one Zergling no longer leads the whole army around (`BULWARK_ANSWER_EARLY_UNITS=0`).
  Nobody is sent at a few that stand in front of our army while we don't know where theirs is: they may be its front (`BULWARK_ANSWER_FRONTS=0`).
- **Waiting at home** (from 6:30): an army that is not worth walking out to is met where we stand. Everybody stays in the rows and shoots until a
  good part of it is upon us (`BULWARK_WAIT_LATE=0`, `BULWARK_BRACE=0`), except when it reaches further than we do, like tanks and Liberators.
- `BULWARK_GATHER=1` turns on the older fall-back process for the home defence, see [research/army-losses.md](research/army-losses.md).
- **Whole-army attacks:** siege units near our bases are attacked while the army can win that fight. Moves out at
  185 supply, or with a 2x army value lead on known enemy units after 6:30. It first gathers at the rally point (85% of the army, at most
  25 s), and turns back if half the army is lost.
- **One army, not several small ones** (from 5:00, [research/army-losses.md](research/army-losses.md)):
  - *Meet first* (`bot/regroup.py`): a small fight model compares joining the fight as everyone arrives with meeting at a base
    out of their reach and going together. It waits only when that promises clearly more, and what they destroy meanwhile
    counts against it. It never waits longer than it first said, unless more units do join. Units already in the fight stay
    in it. `BULWARK_REGROUP=0` turns it off.
  - *Recall* (`bot/recall.py`): for 50 energy a nexus brings up to 18 or so units home in 3.6 seconds. Used for groups of 8 or
    more that are called home or chased, when that saves 5 seconds or more. Of a bigger group only a part comes, if that is enough
    for home to hold. From 7:30 the nexus at the army keeps 50 energy for it, from 9:00 every nexus does. `BULWARK_RECALL=0`.
  - *Cliffs* (`bot/cliffs.py`, from 6:00): their army can be 20 cells away in a straight line and 40 on foot, like below our 4th base on Ley
    Lines. While a cliff is in between, the army waits up to 25 seconds at the base they are closest to on foot, and shoots what
    comes in range. If they are already in a base or shell it, everybody goes round the same way. `BULWARK_CLIFFS=0`.
  - *Fighters first:* from 6:00, while our bases are attacked or a lost army is rebuilt, only one unit in seven is a sentry.
    `BULWARK_FIGHTERS_FIRST=0`.
- **Strikes** (`bot/strike.py`; Noah, 2026-12-22): from 10:00, or 8:30 when the enemy is greedy (more bases than us, or
  as many with a much smaller army), 10+ stalkers, immortals, colossi and Charge zealots attack the enemy base that is
  furthest from their main and army. They kill it and go on to the next; new units follow in packs of 6+. A quarter of the
  army (at least 6 units) stays home. The group leaves when the enemy on the spot is stronger, when it lost a third of its
  value without killing as much, or when home can't hold an attack. Pause: 25 s after a good trade, 75 s after a bad one.
  `BULWARK_STRIKE=0` turns it off, `1` allows one base per trip. With strikes on, the whole army no longer attacks an army
  bigger than ours just because we are maxed and rich. Results: [research/mid-game-strikes.md](research/mid-game-strikes.md).
- **New units arrive at the front** (2026-12-24, `BULWARK_FRONT_PRISM=0` turns it off): our big attacks fight about 64 cells from
  home, a walk of 20 seconds or more for every new unit. Now a warp prism follows 8 cells behind the attack, out of reach of
  everything that shoots up. When a fight or the enemy base is reached it opens, and the gateways send their units there: ready
  3.6 seconds after the order. We attack with full supply, so each unit that dies makes room for the next one. The gateways
  wait up to 5 seconds for the prism, because they used to fill that room at home within a second. It folds when the attack
  moves on or when it is hit. Nothing arrives there during a raid on our bases, or while fewer units are at home than an attack
  leaves there. It is built from 8:15 with 150 supply, after three Colossi and Immortals (seven Immortals and Disruptors
  against Protoss).
- **Using a lead** (2026-12-24, `BULWARK_LEAD=0` turns it off): near full supply and with 1.4 times our guess of their army,
  nearly everyone attacks (a big bank lowers that). Against Protoss 1.0 times is enough, and below that nobody goes instead of
  a part (`BULWARK_PVP_EVERYONE`). The guess is every army unit we saw and did not see die. Before 10:00 a
  strike needs a recent look at their army. A raid at home gets just enough units back instead of the whole attack; they go
  straight home and don't fight on the way, or a nexus recalls them (`BULWARK_GUARD_GOES_HOME`). An army that is busy with our
  attack does not count for a raid (`BULWARK_FOUGHT`).
  Against next to nothing we finish the game: bases first, then every building, phoenixes for the ones that fly.
  When the game is won and a strike is out, it takes the closest base next, and the units at home take another one as a second
  group, if they alone are 1.5 times their whole army (`BULWARK_FINISH_TOGETHER=0`).
  Lone stalkers search the map for hidden buildings only once hardly any army of theirs is left (`BULWARK_HUNT_LAST`).
  Evidence: [research/finishing.md](research/finishing.md).
- **On the way** (`bot/march.py`, `BULWARK_WALK_PAST=0`): until 10 cells from its target every attack walks past buildings that can't shoot,
  because an attack order stops at each of them. Nobody waits for the others on a ramp. Before, four stalkers shot at a gateway above
  the enemy's ramp while 17 units stood below it for 45 seconds.
- **Arrives together** (`bot/march.py`, `BULWARK_MARCH_TOGETHER=0`): Stalkers are a third faster than Colossi, Immortals and Sentries. Those in
  front stand still until all but the last tenth of the attack, measured by worth, is within 9 cells of walking (12 units) to 13 cells (40 units). Nobody waits in a
  fight, under fire, on a ramp or for longer than 10 seconds. Why: [research/mid-game-strikes.md](research/mid-game-strikes.md).
- **Against Protoss the front row first:** Zealots, Immortals and Archons walk 4 cells in front of everybody else, and the column is 7 to 9 cells
  long (`BULWARK_FRONT_ROW=0`). A few lookouts don't end the march: who has one in range shoots, the others stay together until a third of their army, or as
  much as a fifth of ours, is within 14 cells (`BULWARK_LOOKOUTS=0`).
- **Everyone fights** (`BULWARK_TO_THE_FIGHT=0`): once the attack meets an army and stays, everyone within 30 cells goes for the enemies of that
  fight. Before, whoever had nobody within 12 walked on to the base: six Colossi passed by a fight 15 cells away.
- **Stays on its way** (`bot/march.py`, `BULWARK_LURES=0`): an enemy that is nearly alone and worth less than a tenth of the attack gets
  the two or three closest of ours. Everybody else shoots when it is in range, and walks on.
- **Takes the base first** (`BULWARK_HALL_FIRST=0`): in front of a town hall nobody follows their army up or down a ramp. Whoever has no enemy
  in reach shoots at the town hall, which is gone in about five seconds.
- **Early strikes:** from 5:00, when what we can send is worth 1.35 times (against Protoss 1.15 times) everything they will have when we get there (what our
  scouts know, and they have just looked, plus 45 seconds of building, `BULWARK_EARLY_WALK`), everyone but two units attacks,
  the lookouts too (`BULWARK_EARLY_EVERYONE`).
  `BULWARK_EARLY_LEAD=0` turns it off. A base they come across on
  the way is hit first, they walk past buildings that can't shoot, new units follow in fours, and only what somebody has seen
  turns them back (`BULWARK_EARLY_HITS`). Zealots without Charge that catch nobody tear down buildings (`bot/chase.py`,
  `BULWARK_CHASE`). Why: [research/early-lead.md](research/early-lead.md).

## The bot-only tricks

- **Speed mining ("worker APM").** Near the end of each trip the probe is told to move to a point
  just in front of the patch (or nexus) and the harvest order is queued behind it, so it skips the
  slow stop-and-path. Several hundred extra commands a minute. `economy.speed_mine_commands`
  counts them. Measured gain: **+10.6% minerals per probe** at 16 probes (`tools/mining_test.py`).
- **Probes leave in time.** Several times a second the bot compares, for every base, what a raid will kill if the
  probes keep mining with what the walk to another base costs. How fast raiders kill is a guess from 12 ladder games
  that gets corrected by what these ones really kill, and how long it goes on depends on when our army wins. One weak
  unit doesn't stop a base: only the probe it hits runs. If raiders come after the probes, the bot remembers that for
  the rest of the game. On the way they go around the enemy, or wait out of sight if there is no way round, and nobody
  changes bases past an enemy army.
- **Warp prism transfers.** When a nexus finishes and the ground path from the most saturated base
  is long (and the air path clearly shorter), up to 8 probes ride the prism: it range-loads them,
  flies straight over cliffs and drops them on the new patches. A "leapfrog" mode does the
  in-and-out version (drop, fly ahead, re-load from max range). **Honest note:** on paper leapfrog is
  not faster than simply carrying them, because the probes walk at about the prism's speed while
  dropped. The math is in `geometry.leapfrog_travel_time` and tested. Real gains come from range
  pickup, straight air paths and dropping right at the patches. Both modes log time and distance
  per transfer so we can measure it; switch with `PRISM_TRANSFER_MODE` in `bot/config.py`.
- **Hallucinated phoenix rotation.** A sentry spends 75 energy for a fake phoenix (lives 42.8 s,
  measured). Casts are spaced by energy, 75 / (0.7875 x sentries) s apart, so 3 sentries keep one in
  the air at all times. From 4:30 on a scout first looks for their army when most of it has not been seen for 30 s
  (`research/early-lead.md`). Otherwise it picks the most useful place, scored by how long ago we
  last saw it: their army's last position, tank/contain spots around our bases, their bases and
  likely next bases, and four places that together show their whole main. It flies in until it takes fire, backs out of range for 2.5 s and
  moves on; at low hp it orbits around anti-air instead. In a fight sentries keep 75 energy for
  Guardian Shield. What it sees goes into the build read and the army's positioning.
- **Phoenix guards.** Two real phoenixes loop behind our mineral lines and out to the nearest map
  edge (drop paths). They hunt mutas, medivacs, liberators, oracles, prisms, banshees and overlords
  near our bases when the anti-air around the target allows, and call the army to drops.

## What is tested, and what isn't

Results up to 2026-12-22. Samples are small.

| Opponent | Result | Version |
| --- | --- | --- |
| AI Arena ladder, ranked | 15 wins, 0 losses (division 7 of 12) | before PRs 19 and 20 |
| AI Arena ladder, ranked | 5 wins, 14 losses (divisions 7 and 5) | PRs 19 and 20 |
| Built-in Elite AI | 6 of 6 wins | PR 18 |
| Built-in CheatInsane AI | 6 of 6 wins | PR 18 |
| Built-in Elite AI, stopped at 12:00 | far ahead in 6 of 6 | PR 19 |

- **Current ladder record:** `python tools/ladder_status.py`.
- **How our economy and army stood in the newest ladder games, next to the ones before:** `python tools/ladder_numbers.py`.
- **Measured in games:** speed mining (+10.6% minerals per probe at 16 probes), hallucination lifetime (42.8 s),
  scout coverage from 7:00 to 9:00, battery energy spent, upgrade timings. Details in
  [research/early-game.md](research/early-game.md) and the pull requests.
- **Unit tests** (`python -m pytest`): mining and prism geometry, build-read rules, formation and scout geometry,
  and the wall and main base planners on 24 starting positions. They don't start the game.
- **Not tested:** a recorded game against a human; the newest version (wall, second forge, constant
  scouting) against CheatInsane; phoenix guards against real drops; most early rushes; how much warp prism transfers save.
- **Patch numbers** were checked on Liquipedia (2026-12-20). The bot asks the game which building offers
  Warpgate research, because patches have moved it. AI Arena and the Linux build run game version 4.10, while
  Battle.net installs run the live patch, so `bot/compat.py` tolerates abilities the library doesn't know.

- **What we build against Zerg** (2026-12-24, `BULWARK_PVZ=0` switches it off): 10 pairs of games against practice Zergs that copy
  ladder opponents (`tools/zerg_lab.py`): 6 won, 2 open, 2 lost, against 4, 2 and 4 before. Details in
  [research/against-zerg.md](research/against-zerg.md).
- **Practice attacks from our ladder losses** (2026-12-24): `python tools/attack_lab.py --attacks all` sends the units that beat us
  in 21 ladder games, at the same seconds. Use it when a change is about surviving an attack: the built-in AI doesn't beat us.
- **Probes that run** (2026-12-24): 42 staged raids cost 11.5 probes each instead of 17.3, at the same income
  (`tools/raid_lab.py --drill`). On 12 raids replayed from the ladder there was no clear gain. See
  [research/probe-safety.md](research/probe-safety.md).
- **Army split and rovers** (2026-12-22): `python tools/stage_attacks.py` stages the same raids and pushes; `BULWARK_SPLIT=0`
  and `BULWARK_ROVERS=0` switch them off. Splitting without an army lead lost 3 of 4 full games against CheatInsane, so the
  lead is required. Attacks that left straight from the two halves arrived in pieces and traded badly against Terran
  (0.66 killed per lost in 6 games); with everyone gathering first it is 1.68 in 12 games, against 1.09 in 18 without the
  split. The difference to the version without is not statistically certain (p = 0.2).
- **A Terran who fights like a person** (2026-12-24): `python tools/bio_lab.py REPLAY --push 500` plays against Marines, Marauders and
  Medivacs with Stimpack that step between two shots. The built-in AI and the copies of ladder bots only attack-move. With `--drops 345`
  it also flies Marines into our mineral lines and picks them up again, with `--vikings` it answers our colossi. See [research/against-terran.md](research/against-terran.md).
- **An army in two places** (2026-12-24): `python tools/called_home.py` plays 90 real ladder attacks again while 60% of our army is out.
  With the recall we killed 1.46 per 1 lost instead of 1.04 (12 fights), see [research/army-losses.md](research/army-losses.md). `tools/restage.py`
  plays any moment of a ladder replay on with today's bot, but one run says little: two runs of the same moment differ by up to 3,600.
  With `--skilled` their ground army steps back between two shots, shoots the same target and pulls hurt units out (`tools/duelist.py`),
  as the best ladder bots do and a good human will.

## Known gaps / next ideas

- No forcefields. The natural wall is partial (at least 3.5 cells left open) on purpose: the army has to get out.
- One warp prism at most. While it carries probes to a new base, an attack gets its new units from the pylon closest to it.
- The build read shifts the gateway mix and static defense. Against Protoss immortals follow a fixed plan (`bot/pvp.py`),
  against Terran so do immortals and colossi (`bot/pvt.py`), both with phoenix guards at ~5:00. Against Zerg the tech
  follows what scouting sees (`bot/pvz.py`).
- The played-out fight (`bot/fight_sim.py`) knows nothing about blink, storms, forcefields, stim or enemy micro, and only the enemies we have seen.
- No resign logic; the bot plays every game out.
