# Strategy ideas

Ranked roughly by how promising they look for a bot vs a Masters human. Each idea lists why it
might work and how a Masters player beats it, so we stay honest.

## 1. Macro-safe opener into a perfectly executed timing attack

- **What:** A standard, safe opening, then one strong timing attack (e.g. Terran 2-base
  marine-tank-medivac push, Protoss blink stalker push, Zerg roach-ravager) executed with perfect
  production and micro.
- **Why it might work:** The bot's army at the timing is larger than a human's at the same time,
  because it never misses a worker, MULE, inject or chrono. Then it micros better in the fight.
- **How a Masters player beats it:** Scouts the timing and gets a hard-counter composition, or
  out-positions the army (fighting under static defense or in chokes).
- **Bot work needed:** build order runner, army gathering, attack/retreat logic, micro.

## 2. Constant multi-prong harass

- **What:** Small squads (drops, warp prisms, ling run-bys, mutas, hellions) hitting 2-3 bases at once
  while the main army holds.
- **Why it might work:** Humans can only look at one screen. Even pros lose workers to multi-prong.
- **How a Masters player beats it:** Static defense and good unit positioning; counter-attacking the bot.
- **Bot work needed:** squad system, threat-aware pathing (avoid the army), retreat logic.

## 3. Worker-count advantage and outmacro

- **What:** Play greedy but safe, take bases on time, and win with a bigger economy plus speed mining.
- **Why it might work:** Speed mining and perfect saturation are free income.
- **How a Masters player beats it:** Early aggression or a well-timed all-in that the bot misreads.
- **Bot work needed:** solid scouting and threat estimation so greed turns into defense in time.

## 4. Cheese / proxy rush (backup plan)

- **What:** Proxy reapers, proxy gates, 12 pool, cannon rush.
- **Why it might work:** Perfect worker micro and unit micro on a cheese can beat humans who are
  slightly out of position. vs Random, the human may not have a practiced hold for every race's cheese.
- **How a Masters player beats it:** Scouting it; holding with workers; then they're far ahead.
- **Verdict:** fun as a surprise game, risky as the main plan. Good for a best-of-3 game 1.

## 5. Air/harass unit specialty

- **What:** Mutalisk (Zerg), Oracle/Phoenix (Protoss), Banshee/Liberator (Terran) with micro humans can't match.
- **Why it might work:** Mutas and phoenixes reward perfect micro a lot.
- **How a Masters player beats it:** Early static defense, scouting the tech.

## Rules for picking

1. Must be safe against all three races' early aggression until we know the race.
2. Must lean on bot strengths (macro, micro, multitasking) rather than decision making.
3. Must be measurable: we can play it 20 times vs bots and see the win rate.

## Idea backlog (one-liners)

- Detect enemy race from their scouting worker and change the build before ours arrives.
- Track enemy production building count to predict all-ins.
- Use replays of the friend to build a profile of their favourite builds per race.
- Fake an attack at one base to pull the army, then drop the other.
- Retreat when losing fights instead of trading badly (bots often fight to the death).
