# Bot advantages

What a bot can do better than any human. These are the "things we give our bot". Each one should get
an annotated screenshot or GIF on the site once it works.

Status key: idea / prototyped / in bot / measured

## Economy

| Trick | What it is | Expected gain | Status |
| --- | --- | --- | --- |
| **Speed mining** | Workers are ordered to move to a point right next to the mineral patch, then gather, then move back next to the townhall before returning cargo. This skips the slow acceleration/deceleration of normal pathing. | A few percent more income per worker (community bots report roughly 5-10%). We measured +10.6% at 16 probes. | measured |
| **Perfect opening split** | At 0:00 assign each worker to its own close patch so no worker waits. | Small, but free. | idea |
| **Optimal saturation** | 2 workers per mineral patch is the efficient point; the 3rd worker gives less. 3 per gas. Transfer workers the moment a new base finishes. | Keeps income near the ceiling all game. | idea |
| **Never idle production** | Townhalls build workers nonstop until the target count; production buildings never sit idle. | Large. Even Masters players slip here in fights. | idea |
| **Perfect macro mechanics** | MULE on cooldown (Terran), Chrono Boost always spent (Protoss), inject every Hatchery on time (Zerg). | Large, especially Zerg injects. | idea |
| **Supply never blocked** | Build supply based on projected usage, not current. | Medium. | idea |

## Micro

| Trick | Race | What it is | Status |
| --- | --- | --- | --- |
| Stutter step / kiting | all ranged | Attack, then move during weapon cooldown. Marines, stalkers, hydras, queens. | idea |
| Focus fire | all | Spread damage so shots don't overkill; target low-HP or high-value units first. | idea |
| Pull back hurt units | all | Retreat units under a HP threshold (blink stalkers, marines to medivacs). | idea |
| Blink micro | Protoss | Blink stalkers with low shields to the back of the army. | idea |
| Marine split vs banelings / storms | Terran | Spread units the instant a threat is detected. | idea |
| Ling/bane surround and connections | Zerg | Run around the enemy to surround rather than attacking into the front. | idea |
| Worker defense | all | Pull workers against early rushes with exact counts; dodge with mineral walking. | idea |
| Multi-pronged harass | all | Hit several places at once while still macroing at home. Humans can't watch it all. | idea |

## Awareness

- **Never forget anything**: track every enemy unit seen, estimate enemy army and tech, remember
  where buildings were.
- **Timing math**: from the first enemy building's start time, compute what they can have by now.
- **Map coverage**: units/changelings/overlords at watch spots for perfect info on attacks.

## APM

- APM itself is not a goal, but a bot is never "too busy". A Masters human averages a few hundred APM
  with a lot of spam; a bot can give thousands of meaningful commands per minute.
- Fairness question for us: do we want to cap APM to make a win feel "fair"? Probably start uncapped,
  then try a cap (e.g. 300-500) to see what wins come from strategy rather than speed.

## How to measure

- Same build, same map, 10 games against the same built-in AI: compare minerals collected at 6:00
  with the trick on vs off. Log it in this file.
