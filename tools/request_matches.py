"""Ask AI Arena for unranked test matches of our bot against bots of our choice.

    python tools/request_matches.py --bots Atlas,Eris --dry-run              # looks the bots up, asks for nothing
    AIARENA_API_TOKEN=... python tools/request_matches.py --bots Atlas,Eris --count 1

A free account may ask for 30 matches in 30 days (https://aiarena.net/requestmatch/), so every game counts. The matches
don't change the rating. They show up on the bot's page like all others, without an Elo change.

The key is a secret of this repository. The GitHub workflow "match-requests" runs this by hand:
Actions > match-requests > Run workflow.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from ladder_status import SITE, Arena, global_id

MAP_POOL = global_id("MapPoolType", 18)   # "2025 S2": the maps of the running season
FIND = "{bots(name:%s, first:20){edges{node{id databaseId name}}}}"
REQUEST = """mutation($input: RequestMatchInput!) {
  requestMatch(input: $input) { errors { field messages } match { databaseId } }
}"""


class Requests:
    """The arena's GraphQL door with our key. The key goes into the header only, never into a message."""

    def __init__(self, token: str = "") -> None:
        self.arena = Arena()
        self.headers = {"X-CSRFToken": self.arena.http.cookies["csrftoken"], "Referer": SITE}
        if token:
            self.headers["Authorization"] = f"Token {token}"

    def post(self, query: str, variables: dict | None = None) -> dict:
        resp = self.arena.http.post(SITE + "graphql/", json={"query": query, "variables": variables or {}},
                                    headers=self.headers, timeout=60)
        resp.raise_for_status()
        body = resp.json()
        if body.get("errors"):
            raise RuntimeError("; ".join(e["message"] for e in body["errors"]))
        return body["data"]

    def find(self, name: str) -> dict:
        """The bot with exactly this name (the arena's search is a loose one)."""
        rows = [e["node"] for e in self.post(FIND % json.dumps(name))["bots"]["edges"]]
        hits = [r for r in rows if r["name"].lower() == name.lower()]
        if len(hits) != 1:
            raise SystemExit(f"{name}: {len(hits)} bots with this name, similar: {[r['name'] for r in rows]}")
        return hits[0]

    def request(self, us: str, them: str, count: int) -> list[int]:
        """The numbers of the new matches."""
        data = self.post(REQUEST, {"input": {"bot1": us, "bot2": them, "matchCount": count,
                                             "mapSelectionType": "map_pool", "mapPool": MAP_POOL}})["requestMatch"]
        if data["errors"]:
            raise RuntimeError("; ".join(f"{e['field']}: {' '.join(e['messages'])}" for e in data["errors"]))
        return [m["databaseId"] for m in data["match"] or []]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bots", required=True, help="names, separated by commas")
    ap.add_argument("--count", type=int, default=1, help="games against each of them")
    ap.add_argument("--bot", type=int, default=1591, help="number of our bot")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    names = [n.strip() for n in args.bots.split(",") if n.strip()]
    token = os.environ.get("AIARENA_API_TOKEN", "")
    if not token and not args.dry_run:
        print("AIARENA_API_TOKEN is not set; nothing requested. --dry-run looks the bots up without it.")
        return 1
    door = Requests(token)
    bots = [door.find(n) for n in names]      # all of them first: a wrong name must not stop us halfway
    print(f"{len(bots) * args.count} matches: " + ", ".join(f"{b['name']} ({b['databaseId']})" for b in bots))
    if args.dry_run:
        return 0
    for b in bots:
        print(f"{b['name']}: matches {door.request(global_id('BotType', args.bot), b['id'], args.count)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
