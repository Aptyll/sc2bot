# Our matches on YouTube

Every six hours a GitHub workflow (`.github/workflows/youtube.yml`) takes Bulwark's two newest AI Arena matches that
have no video yet, films them from their replays and uploads them. It runs on GitHub's machines, so no computer has to
be on. Until the key below exists it does nothing.

Videos start as **private**: only the channel's own account sees them. To change that, set the repository variable
`YOUTUBE_PRIVACY` to `unlisted` or `public`, or change one video with `python tools/youtube/upload.py show 5231586 public`.

## Setting it up, once (about 15 minutes, on a computer)

Use the same Google account for every step.

1. **Channel.** Sign in to the Google account for the channel, go to https://www.youtube.com/create_channel, then verify a phone number at
   https://www.youtube.com/verify. Without the phone number YouTube refuses our thumbnails and videos over 15 minutes.
   Use the account's own first channel: whether Google's personal mode works with a second ("brand") channel is not documented.
2. **Project.** Open https://console.cloud.google.com/auth/overview/personal
   - Application type: **Web application**.
   - Authorized redirect URI: `https://developers.google.com/oauthplayground`
   - Continue, then keep the window with the **client ID** and **client secret** open.
   - Open https://console.cloud.google.com/apis/library/youtube.googleapis.com in a new tab, check that the same project is
     selected at the top, and press **Enable**.
3. **Key.** Open https://developers.google.com/oauthplayground
   - Gear icon, tick **Use your own OAuth credentials**, paste the client ID and secret.
   - In "Input your own scopes" paste `https://www.googleapis.com/auth/youtube` and press **Authorize APIs**. Pick the channel's account and allow it.
   - Press **Exchange authorization code for tokens** and copy the **refresh token**.
4. **Save.** At https://github.com/Aptyll/sc2bot/settings/secrets/actions press **New repository secret** three times:
   `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN`. Nobody can read a secret back, and it never appears in a log.

To take the permission away again: https://myaccount.google.com/connections

Why personal mode: a normal project in testing gets keys that die after 7 days
([Google](https://developers.google.com/identity/protocols/oauth2#expiration)); one in personal mode does not, and needs no review
([Google](https://support.google.com/cloud/answer/15549945)). Since 2 November 2026 uploads from projects Google has not reviewed are
no longer forced to private ([YouTube](https://developers.google.com/youtube/v3/revision_history)).

## The parts

| File | Does |
| --- | --- |
| `film.py` | one match from start to end: `python tools/youtube/film.py 5231586 out/` |
| `scan.py` | reads the replay without drawing: where every unit is, what gets hurt, what dies |
| `director.py` | decides where the camera looks, for the whole match at once |
| `render.py` | has the game draw every step, four copies at once, each a quarter of the match |
| `hud.py` | score bar, minimap, first and last card |
| `music.py` | quiet music made with code; replays hold no game sound |
| `thumb.py`, `thumbnails/`, `titles.json` | thumbnails and titles. A match without its own gets a close-up of its biggest fight |
| `upload.py` | the channel: what is missing, upload, private or public |
| `setup.sh` | everything a fresh Ubuntu needs, StarCraft II included |

To give a match its own title and thumbnail, add it to `titles.json` and put `thumbnails/<match>.jpg` (1280x720) next to it.
Titles must be true for that match.
