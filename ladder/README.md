# AI Arena ladder

Bulwark plays on the [AI Arena](https://aiarena.net) bot ladder as a Python bot.

| File | What it is |
| --- | --- |
| `run.py` | The ladder entry point. It becomes `run.py` at the zip root and reads AI Arena's `--GamePort --StartPort --LadderServer --OpponentId` flags. |
| `make_zip.py` | Builds `dist/Bulwark.zip`: `run.py`, `bot/`, and vendored `sc2/` (burnysc2 7.3.0) and `s2clientprotocol/`, because the ladder image ships an older burnysc2 (7.1.3). |
| `upload.py` | Uploads the zip to an existing AI Arena bot through the API (`PATCH /api/bots/<id>/`). |
| `local_match.py` | Plays a match the way the ladder starts bots, inside AI Arena's bot image (Python 3.12 and the ladder's packages). |

`.github/workflows/ladder.yml` builds and import-checks the zip on every change to `bot/` or `ladder/`, keeps it as a
workflow artifact, and on `main` uploads it when the `AIARENA_API_TOKEN` and `AIARENA_BOT_ID` repository secrets are set.

## First upload (done once, by hand)

1. Make an account at https://aiarena.net and sign in.
2. Download `Bulwark.zip` from the latest `ladder-zip` workflow run (Actions tab), or build it with
   `pip install -r requirements.txt && python ladder/make_zip.py`.
3. Go to https://aiarena.net/botupload/: name `Bulwark`, race Protoss, type `python`, upload the zip.
4. On your profile, open the bot's Competitions and join the active Melee ladder.
5. For automatic updates: copy your API token from your profile and the bot's id (the number in its URL) into
   GitHub, Settings > Secrets and variables > Actions, as `AIARENA_API_TOKEN`. The bot id defaults to 1591 (Bulwark);
   set an `AIARENA_BOT_ID` secret or variable only to upload to a different bot.

## How the ladder scores

Every bot starts at 1600 Elo (K-factor 16). Active bots in a division play round-robin rounds. Seasons last a few
months; bots are deactivated when a new season starts, so rejoin then. Results, replays and the bot's logs (everything
`run.py` prints, including the `[ladder]` step-time lines) are on the bot's page.

## Match tags

Our log on the ladder is only for the owner of the bot, but the tags of a match are public. So `run.py` sends a few with
team chat messages like `Tag:v_1762e9b` (`bot/report.py`; other bots do the same). They show on the match's page, and
`python tools/ladder_status.py --tags 10` prints them for the newest matches, together with our time per step.

| Tag | Meaning |
| --- | --- |
| `v_1762e9b` | The commit that played |
| `err_army_1029` | That part of the bot (the names in `BulwarkBot.on_step`) failed at 10:29 for the first time. After three errors in `army`, fight choices, regroup, recall and cliffs stay off for the rest of the game (`Army.play_safe`), after six everyone gets a plain attack order |
| `err_army_strike_1029` | A part inside the army's step failed (the names in `Army.step`; `macro_...` and `economy_...` are the same for the economy). The rest goes on without it (`bot/parts.py`). After three errors its units join the army for 20 seconds |
| `read_early_pool_0057` | What the scouts made of the opening (`Signal` in `bot/build_read.py`), and when for the first time |
| `opp_d9a9a116` | The first eight characters of the opponent's id, as the ladder hands it to us (`--OpponentId`) |
| `glaives_0000`, `glaives-hall_0702`, `glaives-over_0810` | This game was played with the early Adept attack of `bot/glaives.py`, their first base died, and the attack was over. `fourgate_0000` and `gas-steal-1_0055` (how many geysers we took): the same for the older plan in `bot/four_gate.py` |
| `cliff_1422` | The army waited for an army behind a cliff (`bot/cliffs.py`), and when for the first time |
| `runby_1103` | The first Zealot raid at full supply (`bot/runby.py`) left at 11:03 |
| `unblock_0110` | At 1:10 probes went to clear an enemy building or worker from the spot of our second nexus (`bot/unblock.py`) |
| `held-33s_0645` | Against Protoss, until 6:45: 33 seconds in which we expected an attack from two bases and put everything into units (`Macro.holding`). Long in a quiet game = false alarm |
| `intruder_1225` | The first squad of Stalkers went for an enemy building beside our bases (`bot/spies.py`) at 12:25 |
| `t06_w42_a28_b2_k5_l3` | At 6:00: probes, army supply, bases, killed and lost in hundreds of resources |
| `x08_rg1_rc0_st1_sq3_pf2_uf60` | Until 8:00: regroups, Nexus recalls, strikes that are over, squads sent against raids, times probes ran away, seconds in which units came before everything else |

AI Arena keeps 32 tags per match, so the last six places are kept for errors.

## Local ladder-style test

Needs Docker. SC2 4.10 for Linux comes out of AI Arena's own `aiarena/arenaclient-sc2` image:

```bash
docker create --name sc2x aiarena/arenaclient-sc2:v0.8.0 && docker cp sc2x:/root/StarCraftII ./StarCraftII && docker rm sc2x
# put .SC2Map files in StarCraftII/Maps, unzip dist/Bulwark.zip into bots/Bulwark (and bots/Bulwark2 for a mirror)
docker run --rm -v $PWD/bots:/bots -v $PWD/StarCraftII:/root/StarCraftII -v $PWD/ladder:/tools \
  --entrypoint python aiarena/arenaclient-bot:v0.8.0 /tools/local_match.py \
  --map AcropolisLE --bot /bots/Bulwark:P --opponent computer:Random:VeryHard
```

AI Arena's own [local-play-bootstrap](https://github.com/aiarena/local-play-bootstrap) also works on a normal PC with
Docker Desktop. (It needs IPv6 inside its containers, which the cloud sandbox we test in doesn't have.)
