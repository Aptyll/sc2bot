# Attacking early when far ahead

Until 2026-12-24 the bot never left home before 8:30. Between 5:00 and 8:30 it now attacks when what it can send is worth
at least 1.5 times the enemy's whole army, as far as our scouts know it, and they have just looked
(`early_lead` in `bot/strike.py`, `EARLY_LEAD_*` in `bot/config.py`, `BULWARK_EARLY_LEAD=0` turns it off).

## Why

- **We are often far ahead and do nothing with it.** In 63 ladder games our army was worth at least 1.5 times theirs in 43%
  of them at 5:00 and in 52% at 8:00. In the loss to yenniku (2026-12-23) our phoenix saw their whole army at 6:51,
  worth 425. Ours was worth 2,800 and stayed home; we lost at 15:30.
- **The best Protoss bots win in exactly this window.** The eight strongest ones on AI Arena attack with their whole army
  between 4:30 and 8:30 when they are ahead.
- **The lead has to be big.** 916 attacks between 4:30 and 9:00 in 585 bot games, all races, by army value at the start:

| Attacker's army / defender's | Attacks | Killed per lost | Killed more than it lost | Won the game |
| --- | --- | --- | --- | --- |
| under 0.75 | 125 | 0.8 | 24% | 24% |
| 0.75 to 1 | 151 | 1.4 | 45% | 47% |
| 1 to 1.25 | 161 | 2.0 | 48% | 55% |
| 1.25 to 1.5 | 106 | 2.0 | 48% | 56% |
| 1.5 to 2 | 119 | 2.7 | 61% | 71% |
| 2 to 3 | 111 | 3.2 | 72% | 78% |
| over 3 | 143 | 6.8 | 90% | 87% |

  The last column also says that whoever has that much more army wins anyway. "Killed" counts workers and buildings.

## Can the bot know it?

Yes, well enough. The bot's memory was run over our ladder replays with our own fog. Between 5:00 and 8:30 their real army
was 0.9 times our estimate (median) and 1.15 times in the worst tenth. A recent look at most of it was there 60 to 90%
of the time.
