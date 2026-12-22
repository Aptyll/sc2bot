# Working on Bulwark

Everything you need to pick this project up, whether you are new to it or coming back after a break.

## Set up

```
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m pytest
```

The unit tests don't need StarCraft II. Real games do:

- **Windows or Mac:** install StarCraft II from Battle.net, start it once, and put `.SC2Map` files in its `Maps` folder.
  `play.py` and `Bulwark.exe` download a map pack if there are none.
- **Linux (no graphics, good for batches):** unzip Blizzard's
  [4.10 build](https://github.com/Blizzard/s2client-proto#downloads), add maps to its `Maps` folder, and set `SC2PATH` to it. The zip password
  on that page means you accept Blizzard's AI licence.

Then watch a game:

```
python run.py --list-maps
python run.py --map AcropolisLE --race zerg --difficulty VeryHard --realtime --debug
```

`VeryHard` is the level the game calls Elite.

## Find your way around

Read [BOT.md](BOT.md) first. `bot/main.py` calls each module in a fixed order every other game frame, and an error in one module
is logged instead of ending the game. Numbers worth tuning are in `bot/config.py`.

## Test a change

1. Run `python -m pytest`. Add a test if the logic can be checked without the game.
2. Play a batch before and after, on at least two maps and all three races:

   ```
   python tools/batch.py --difficulty CheatInsane --maps AcropolisLE ThunderbirdLE --games 2 --out replays/after.jsonl
   python tools/scorecard.py replays/before.jsonl replays/after.jsonl
   ```

3. Compare the scorecards at 3, 6, 10 and 15 minutes. With a few games per cell, treat differences under about 25% as noise.
   Give both versions the same `--seed`: the built-in AI decides at random whether it attacks early, and that alone can
   make one version look twice as good.
4. For fight micro, `python tools/micro_arena.py` stages fights without the economy (run it at most twice at once), and
   `python tools/fight_report.py game.SC2Replay --start 12:20 --end 13:10` counts how many stalkers were shooting in a replay.
5. Put the numbers in the pull request, including the ones that got worse.

To stop on errors while testing instead of logging them, set `BULWARK_STRICT=1`.

## What a merge to main does

| Changed files | What happens |
| --- | --- |
| Anything | Unit tests run |
| `bot/`, `ladder/`, `requirements.txt` | The bot is packaged and **uploaded to AI Arena**, and plays its next ranked match |
| `bot/`, `play.py`, `requirements.txt` | A new `Bulwark.exe` is **released**, and the website's download button serves it |
| `docs/` | The website updates |

So a merge that touches `bot/` is a deploy. The upload needs the `AIARENA_API_TOKEN` repository secret. Forks don't have it and skip the upload.

## Coming back after a break

- [ ] `python tools/ladder_status.py` shows the current record. Add `--write` to refresh the website.
- [ ] AI Arena deactivates bots when a season ends. Rejoin from the [bot's page](https://aiarena.net/bots/1591/), then update the
      competition id in `tools/ladder_status.py`.
- [ ] If the live game has been patched, run one game from `play.py` on Windows and look for errors in the window.
- [ ] New maps need no work. To see the planned wall on one, use `tools/wall_preview.py`.

## Open tasks

Roughly in order of how much they should help.

1. **Explain the ladder drop.** Bulwark went 15-0, then 5-14 once PRs 19 and 20 were live. Sort the losses by race, map and when
   each was decided, then play the version from before PR 19 against the current one, switching changes off one at a time.
2. **Judge fights properly.** A first version (`BULWARK_GATHER=1`) compares damage and hit points and falls back together. It did not beat
   main in 18 full games each. [research/army-losses.md](research/army-losses.md) has the results and what to try next. After each batch of
   ladder games, `python tools/army_losses.py --last 10` shows where units died.
3. **Test early rushes.** Play 12-pool, proxy gateway, proxy reaper and cannon rush opponents. AI Arena allows 30 requested matches
   a month, and has bots that do these.
4. **Play people.** Record games against humans of any level, and save the replays.
5. **Test the phoenix guards** against an opponent that drops or sends mutalisks.
6. **Measure warp prism transfers.** The bot logs each one, but nobody has compared them with walking.
7. **Forcefields.** Sentries never use them.

What has been tried and dropped is in the decision log on the [Strategy page](https://aptyll.github.io/sc2bot/strategy.html#log) and in
[research/early-game.md](research/early-game.md).
