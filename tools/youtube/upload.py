"""Puts films made by film.py on the YouTube channel, and says which matches still need one.

    python tools/youtube/upload.py todo --count 2          # match numbers without a video yet, newest first
    python tools/youtube/upload.py send out/5231586.mp4    # uploads it with title, description and thumbnail
    python tools/youtube/upload.py show 5231586 public     # private, unlisted or public

Everything goes up as private unless YOUTUBE_PRIVACY says otherwise. The channel itself is the list of what is
done: each description names its match, so nothing is ever uploaded twice.

Needs YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET and YOUTUBE_REFRESH_TOKEN (tools/youtube/README.md says how to get
them). They let this script manage videos on one channel and can be cancelled at myaccount.google.com/connections.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
API = "https://www.googleapis.com/youtube/v3/"
SEND = "https://www.googleapis.com/upload/youtube/v3/"
MATCH_URL = "https://aiarena.net/matches/%s/"
PIECE = 16 * 1024 * 1024  # bytes per request; must be a multiple of 256 KB
SHORTEST = 240  # seconds; shorter matches are not worth a video
GAMING = "20"


class YouTube:
    def __init__(self) -> None:
        reply = requests.post("https://oauth2.googleapis.com/token", timeout=60, data={
            "client_id": os.environ["YOUTUBE_CLIENT_ID"].strip(),
            "client_secret": os.environ["YOUTUBE_CLIENT_SECRET"].strip(),
            "refresh_token": os.environ["YOUTUBE_REFRESH_TOKEN"].strip(), "grant_type": "refresh_token"})
        if reply.status_code != 200:
            error = reply.json().get("error", reply.status_code)
            raise SystemExit(f"Google refused the key ({error}). Make a new one: tools/youtube/README.md, steps 3 and 4.")
        self.http = requests.Session()
        self.http.headers["Authorization"] = f"Bearer {reply.json()['access_token']}"

    def call(self, method: str, url: str, **kw) -> requests.Response:
        for wait in (2, 8, 30, None):
            try:
                reply = self.http.request(method, url, timeout=300, **kw)
            except requests.ConnectionError:
                if wait is None:
                    raise
            else:
                if reply.status_code < 500 or wait is None:
                    if reply.status_code >= 400:
                        raise SystemExit(f"YouTube said {reply.status_code}: {reply.text[:600]}")
                    return reply
            time.sleep(wait)
        raise AssertionError("unreachable")

    def videos(self) -> dict[str, str]:
        """match number -> video id, for everything already on the channel."""
        channels = self.call("GET", API + "channels", params={"part": "contentDetails", "mine": "true"}).json()
        if not channels.get("items"):
            raise SystemExit("This Google account has no YouTube channel yet.")
        uploads = channels["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        found, page = {}, ""
        while True:
            reply = self.http.get(API + "playlistItems", timeout=60, params={
                "part": "snippet", "playlistId": uploads, "maxResults": 50, "pageToken": page})
            if reply.status_code == 404:  # a new channel has no upload list until its first video
                return found
            reply.raise_for_status()
            for item in reply.json()["items"]:
                match = re.search(r"aiarena\.net/matches/(\d+)", item["snippet"]["description"])
                if match:
                    found[match[1]] = item["snippet"]["resourceId"]["videoId"]
            page = reply.json().get("nextPageToken")
            if not page:
                return found

    def send(self, video: Path, about: dict) -> str:
        """Uploads in pieces, and carries on from the last good one after a hiccup."""
        size = video.stat().st_size
        start = self.call("POST", SEND + "videos", params={"uploadType": "resumable", "part": "snippet,status"}, json=about,
                          headers={"X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"})
        place, at, failures = start.headers["Location"], 0, 0
        with video.open("rb") as f:
            while True:
                f.seek(at)
                piece = f.read(PIECE)
                try:
                    reply = self.http.put(place, data=piece, timeout=600, headers={
                        "Content-Range": f"bytes {at}-{at + len(piece) - 1}/{size}"})
                    if reply.status_code >= 500:
                        raise requests.ConnectionError(reply.status_code)
                except (requests.ConnectionError, requests.Timeout):
                    failures += 1
                    if failures > 6:
                        raise
                    time.sleep(2 ** failures)
                    reply = self.http.put(place, timeout=60, headers={"Content-Range": f"bytes */{size}"})  # how far did it get?
                if reply.status_code in (200, 201):
                    return reply.json()["id"]
                if reply.status_code != 308:
                    raise SystemExit(f"YouTube said {reply.status_code}: {reply.text[:600]}")
                got = reply.headers.get("Range")
                at = int(got.split("-")[1]) + 1 if got else 0


def about(facts: dict, privacy: str) -> dict:
    """Title, description and settings of a match's video."""
    match, us = str(facts["match"]), str(facts["us"])
    foe = "2" if us == "1" else "1"
    names, races = facts["names"], facts["races"]
    special = json.loads((HERE / "titles.json").read_text()).get(match, {})
    title = special.get("title") or f"{names[us]} vs {names[foe]}: {races[us]} vs {races[foe]}, full StarCraft 2 AI match"
    lines = [f"{names[us]} ({races[us]}) against {names[foe]} ({races[foe]}) on {facts['map'].split('AIE')[0]}. "
             "Both sides are played by programs, nobody is at the controls."]
    if special.get("note"):
        lines.append(special["note"])
    lines += ["", f"The match on AI Arena: {MATCH_URL % match}", "The bot's code, written by AI: https://github.com/Aptyll/sc2bot",
              "How it works: https://aptyll.github.io/sc2bot/", "",
              "The camera and the numbers on the screen are made from the replay. The music is made with code.",
              "StarCraft II is a trademark of Blizzard Entertainment. This channel is not affiliated with Blizzard."]
    return {"snippet": {"title": title[:100], "description": "\n".join(lines), "categoryId": GAMING, "defaultLanguage": "en",
                        "tags": ["StarCraft 2", "SC2", "AI", "bot", "AI Arena", races[us], races[foe]]},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}}


def todo(done: dict[str, str], count: int) -> list[int]:
    """Newest finished matches without a video. Ranked games and test matches both count."""
    sys.path.insert(0, str(HERE.parent))
    from ladder_status import BOT_QUERY, STEPS_PER_SECOND, Arena, global_id
    _, parts = Arena().pages(BOT_QUERY, global_id("BotType", 1591), "matchParticipations")
    played = [p["match"] for p in parts if p["result"] and p["match"]["result"]]
    played = [m for m in played if (m["result"]["gameSteps"] or 0) / STEPS_PER_SECOND >= SHORTEST
              and str(m["databaseId"]) not in done]
    return [m["databaseId"] for m in sorted(played, key=lambda m: m["started"], reverse=True)[:count]]


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="what", required=True)
    sub.add_parser("todo").add_argument("--count", type=int, default=2)
    sub.add_parser("send").add_argument("video", type=Path)
    show = sub.add_parser("show")
    show.add_argument("match")
    show.add_argument("privacy", choices=("private", "unlisted", "public"))
    args = ap.parse_args()
    tube = YouTube()
    done = tube.videos()
    if args.what == "todo":
        print(json.dumps(todo(done, args.count)))
        return
    if args.what == "show":
        if args.match not in done:
            raise SystemExit(f"Match {args.match} has no video on the channel.")
        tube.call("PUT", API + "videos", params={"part": "status"}, json={
            "id": done[args.match], "status": {"privacyStatus": args.privacy, "selfDeclaredMadeForKids": False}})
        print(f"Match {args.match} is now {args.privacy}.")
        return
    facts = json.loads(args.video.with_suffix(".json").read_text())
    match = str(facts["match"])
    if match in done:
        print(f"Match {match} is on the channel already.")
        return
    video = tube.send(args.video, about(facts, os.environ.get("YOUTUBE_PRIVACY") or "private"))
    print(f"Uploaded match {match}: https://youtu.be/{video}", flush=True)
    picture = next((p for p in (HERE / "thumbnails" / f"{match}.jpg", args.video.with_suffix(".jpg")) if p.exists()), None)
    if picture:
        reply = tube.http.post(SEND + "thumbnails/set", params={"videoId": video}, data=picture.read_bytes(),
                               headers={"Content-Type": "image/jpeg"}, timeout=120)
        # A channel without a verified phone number may not set thumbnails. The video is up all the same.
        print("Thumbnail set." if reply.ok else f"No thumbnail ({reply.status_code}): {reply.text[:300]}")


if __name__ == "__main__":
    main()
