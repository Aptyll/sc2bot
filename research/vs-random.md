# Playing against Random

The friend plays Random, so the bot does not know the enemy race at game start. This is both a
problem and an opportunity.

## What we know at game start

- Our race, the map, and the enemy start location (on 2-player maps it is fixed).
- `self.enemy_race` is `Race.Random` until we see an enemy unit or building.

## Finding out the race

- The first enemy worker or building we see reveals it. Options:
  - Send a worker scout early (around 13-14 supply, or after the first supply building).
  - Watch for the enemy's own scout arriving at our base, which reveals the race for free.
  - Terran: a scan is too expensive this early. Zerg: overlord toward their natural. Protoss: worker scout.
- Code idea: a `RaceDetector` that sets `self.detected_race` the first time any enemy unit appears,
  then switches the build to the matching branch.

## Build design for Random

- Every build needs a **race-neutral opening** that is safe until the scout returns (roughly the first
  2 minutes), then **branches** into a matchup-specific plan.
- The opening must not be hard-countered by any of the three races' common early aggression:
  - vs Zerg: 12 pool, early lings
  - vs Protoss: proxy gates, early adept/zealot pressure
  - vs Terran: proxy reaper, proxy barracks, proxy 2-rax
- Random players are often less polished in one race. Worth asking: which race is the friend weakest at?
  If we can tell from replays, the bot can be extra aggressive in that matchup.

## Human tendencies to exploit

- Random players usually have one main race and two "off" races with simpler, standard builds.
- They may scout later than a fixed-race player, because their own build depends on our race too.
