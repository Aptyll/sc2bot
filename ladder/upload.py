"""Upload dist/Bulwark.zip to an existing AI Arena bot through its API.

    AIARENA_API_TOKEN=... AIARENA_BOT_ID=... python ladder/upload.py [--zip dist/Bulwark.zip]

The bot must already exist (create it once at https://aiarena.net/botupload/). The token is on your
AI Arena profile page; the bot id is the number in the bot's URL (https://aiarena.net/bots/<id>/).
The GitHub workflow runs this on every push to main when both are set as repository secrets.

A short outage of the site is waited out. On 2026-12-24 one 502 was enough, and the ladder would have gone on with the version before.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
WAITS = (10, 20, 40, 60)          # seconds before each new try. Not for long: the upload of the next merge must not come first


def upload(url: str, token: str, path: Path) -> requests.Response:
    """Send the zip. Again when the site can't be reached or says that the fault is on its side."""
    for wait in (*WAITS, None):
        try:
            with path.open("rb") as f:
                resp = requests.patch(
                    url,
                    headers={"Authorization": f"Token {token}"},
                    data={"bot_zip_publicly_downloadable": "false", "bot_data_enabled": "true"},
                    files={"bot_zip": (path.name, f, "application/zip")},
                    timeout=300,
                )
        except (requests.ConnectionError, requests.Timeout) as error:
            if wait is None:
                raise
            print(f"PATCH {url} -> {type(error).__name__}")
        else:
            print(f"PATCH {url} -> {resp.status_code}")
            if resp.status_code < 500 or wait is None:
                return resp
        print(f"trying again in {wait} s")
        time.sleep(wait)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", type=Path, default=ROOT / "dist" / "Bulwark.zip")
    args = ap.parse_args()
    token, bot_id = os.environ.get("AIARENA_API_TOKEN"), os.environ.get("AIARENA_BOT_ID")
    if not token or not bot_id:
        print("AIARENA_API_TOKEN and AIARENA_BOT_ID must be set; nothing uploaded.")
        return 1
    resp = upload(f"https://aiarena.net/api/bots/{bot_id}/", token, args.zip)
    if not resp.ok:
        print(resp.text[:2000])
        return 1
    print("Uploaded. AI Arena uses the new zip from the bot's next match.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
