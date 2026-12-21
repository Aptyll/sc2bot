"""Upload dist/Bulwark.zip to an existing AI Arena bot through its API.

    AIARENA_API_TOKEN=... AIARENA_BOT_ID=... python ladder/upload.py [--zip dist/Bulwark.zip]

The bot must already exist (create it once at https://aiarena.net/botupload/). The token is on your
AI Arena profile page; the bot id is the number in the bot's URL (https://aiarena.net/bots/<id>/).
The GitHub workflow runs this on every push to main when both are set as repository secrets.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", type=Path, default=ROOT / "dist" / "Bulwark.zip")
    args = ap.parse_args()
    token, bot_id = os.environ.get("AIARENA_API_TOKEN"), os.environ.get("AIARENA_BOT_ID")
    if not token or not bot_id:
        print("AIARENA_API_TOKEN and AIARENA_BOT_ID must be set; nothing uploaded.")
        return 1
    url = f"https://aiarena.net/api/bots/{bot_id}/"
    with args.zip.open("rb") as f:
        resp = requests.patch(
            url,
            headers={"Authorization": f"Token {token}"},
            data={"bot_zip_publicly_downloadable": "false", "bot_data_enabled": "true"},
            files={"bot_zip": (args.zip.name, f, "application/zip")},
            timeout=300,
        )
    print(f"PATCH {url} -> {resp.status_code}")
    if not resp.ok:
        print(resp.text[:2000])
        return 1
    print("Uploaded. AI Arena uses the new zip from the bot's next match.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
