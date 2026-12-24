# Where the money goes

Question (2026-12-24): does the bot waste money, leave production idle, lose probes or take bases late, and does that lose games?
Measured in all 63 ladder games up to that day, from the replays.

**Mostly no.** The first 10 minutes are clean: about 95 minerals in the bank, 4 to 5% of the time without supply. In all eight
losses past 17:00 our army was worth more than theirs when we first reached 200 supply. Before 10:00, in the games we
lost, we had the bigger army at the start of 24 of 43 fights. Those games were lost in the fights, not in the economy.

There were real leaks all the same. They hurt most when something had already gone wrong.

| Leak | How big | Now | Switch |
| --- | --- | --- | --- |
| Bases, tech and probes are bought while the army is being beaten | 1,400 minerals in each of the last 9 losses, 3 minutes a game | `Macro.units_first()`: units and pylons only, until we recover | `BULWARK_UNITS_FIRST` |
| A warpgate we can't pay for looked busy | The game leaves unaffordable units out of the list of abilities, so new buildings took the units' money | The bot remembers when each warpgate is ready again | `BULWARK_POOR_GATES` |
| Only the army waited while we saved for a nexus | Upgrades, phoenixes and late probes kept spending, the nexus came late anyway | Everyone waits | `BULWARK_ALL_WAIT` |
| Probes inside a geyser are invisible to the bot | 76 to 78 probes instead of the 70 we want, 6 to 8 supply less army | Counted | `BULWARK_COUNT_ALL_PROBES` |
| Pylons past 200 supply | 212 to 236 by 9:00: up to 4 pylons | Stop at 200, a nexus that is nearly done counts | `BULWARK_SUPPLY_POINT` |
| Warp prism at 7:40 | 250 minerals, and a pathing bug kept it from ever carrying a probe | Bug fixed, bought from spare money only | `BULWARK_PRISM_LATE` |
| Geysers go down to 2 probes and stay there; dry ones are not replaced | 35% of the places at geysers filled at 25:00 | Refilled and replaced once minerals pile up | `BULWARK_BANK_GAS` |
| Mined out bases replaced only with 66 probes | Made Vesper 31:42, Voltron 35:29 and Enyo 30:00 final | Replaced when patches run dry | `BULWARK_REPLACE_BASES` |
| Buildings shot down before they are finished | 17,525 minerals in 28 games | Cancelled in time (75% back), and not placed where enemies stand | `BULWARK_CANCEL_DYING`, `BULWARK_AVOID_HOT_SPOTS` |
| At 200 supply thousands pile up | 59% of 10:00 to 15:00 at full supply, 1,680 banked | More gateways to rebuild faster. Using the army is `finishing.md` | `BULWARK_BANK_GATEWAYS` |

"The army is being beaten" (`Army.beaten`) means one of two things. We lost a fifth of the army within 20 seconds, at least 300, and
more than we killed. Or, from 6:00, the enemies seen in the last 40 seconds would beat our whole army, by damage and
health. On paper the first rule was on for 32 s a game in the 14 recent wins and for 180 s in the 9 recent losses.

## Facts worth knowing

- The game takes the money for a building when the probe gets the order, and gives it back when the probe is stopped or dies.
- `get_available_abilities(ignore_resource_requirements=True)` ignores cooldowns as well, so it can't tell which warpgates are
  ready. Cooldowns measured on the 4.10 client: Zealot 20.0 s, Stalker and Sentry 22.9 s, High Templar 32 s.
- The first two probes of a patch do nearly all the work. A third one is worth something only on the patches far from the nexus.

## Tests

RESULTS
