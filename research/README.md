# Research

Working notes for the bot. Everything here is a draft: add, cross out, argue in the margins.

| File | What it covers |
| --- | --- |
| [framework.md](framework.md) | Which bot library to build on and how to test it |
| [vs-random.md](vs-random.md) | The special problem of facing a Random player |
| [bot-advantages.md](bot-advantages.md) | Things a bot can do that a human can't (faster mining, APM, micro) |
| [races/terran.md](races/terran.md) | Terran notes and matchups |
| [races/protoss.md](races/protoss.md) | Protoss notes and matchups |
| [races/zerg.md](races/zerg.md) | Zerg notes and matchups |
| [strategies/ideas.md](strategies/ideas.md) | Strategy ideas to try, ranked by how promising they look |
| [pro-study/hero.md](pro-study/hero.md) | herO's upgrade paths and timing pushes, turned into bot build orders |
| [pro-study/hero-builds.yml](pro-study/hero-builds.yml) | Draft Ares openings (Random opener, PvT, PvZ, PvP) from herO's builds |
| [pro-study/hero-replays.md](pro-study/hero-replays.md) | Per-game data from 13 herO replays |
| [early-army.md](early-army.md) | More units by 3:45, holding an early pool, what it costs the economy |
| [early-scouting.md](early-scouting.md) | What we saw of 63 ladder openings, the probe scout that lives, how each early rush is recognised and how often that is wrong |
| [early-attacks.md](early-attacks.md) | Common attacks of the first 5 minutes, where they come from, where our units stand |
| [fight-choices.md](fight-choices.md) | Which mid-game fights we lost, why army cost doesn't tell, and how the bot now chooses to go in, keep its distance or leave |
| [probe-safety.md](probe-safety.md) | How many probes raids kill, when it pays to run, staged raids with and without it |
| [mid-game-units.md](mid-game-units.md) | High Templar, Archons, Immortals, phoenix hunters: what was measured, and why they are on against Terran only |
| [dodging.md](dodging.md) | Stepping out of storms, ravager and disruptor shots: what it saves |
| [spending.md](spending.md) | Where the money goes in 63 ladder games, what leaked, and what was changed |
| [finishing.md](finishing.md) | Were we ahead in the long losses, how big a lead an attack needs, and how the bot now uses one |
| [against-zerg.md](against-zerg.md) | What to build against Zerg and when: why stalkers first, then Void Rays or Carriers, with test results |
| [human-zergs.md](human-zergs.md) | What 110 Masters Zergs from Blizzard's published ladder games have minute by minute, copies of their attacks played against our bot, and the zergling flood from three bases |
| [human-protoss.md](human-protoss.md) | What 200 strong human Protoss players have minute by minute in the mirror, and what we do when they start two gateways early |
| [pvp-army.md](pvp-army.md) | Which army against Protoss: immortals, zealots with charge and archons beside the stalkers, tested in real ladder fights |
| [early-lead.md](early-lead.md) | Attacking from 5:00 on when we are far ahead: how often we are, when such attacks pay off, how we know |
| [against-terran.md](against-terran.md) | Colossi and immortals beside the stalkers against Terran, why no Tempests, and how to hold the big Marine and Marauder push at 8:30 |
| [open-questions.md](open-questions.md) | Things we still need to decide or test |

## Ground rules

- Balance changes every patch. Any number (build times, damage, supply) should be checked
  against the current patch on Liquipedia before we rely on it. Mark numbers you have verified.
- The opponent is a Masters player. Masters players hold most cheese if they scout it,
  so plans that rely on them *not* scouting are weak. Plans that are good even when scouted are strong.
- Bots win on execution (perfect macro, perfect micro, never forgetting anything) and lose on
  judgement (reading unusual situations, adapting mid-game). Pick strategies that lean on the first.
