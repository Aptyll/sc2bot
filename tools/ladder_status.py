"""Show Bulwark's AI Arena record, and refresh the results table on the website.

    python tools/ladder_status.py                # print Elo, rank, record and every match
    python tools/ladder_status.py --write        # also update docs/data/ladder.js (the site reads it)
    python tools/ladder_status.py --tags 10      # the newest matches with the tags our bot gave them (ladder/README.md)

Uses AI Arena's public GraphQL API, so no account or token is needed. A new season is a new
competition: pass its id with --competition (it is the number in the competition's URL on aiarena.net).
"""

from __future__ import annotations

import argparse
import base64
import json
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://aiarena.net/"
STEPS_PER_SECOND = 22.4  # game steps per second at "faster" speed

BOT_QUERY = """{node(id:"%s"){... on BotType{name matchParticipations(first:100%s){
  pageInfo{hasNextPage endCursor}
  edges{node{result resultCause eloChange avgStepTime bot{user{username}}
    match{databaseId started result{gameSteps} map{name}
    tags(first:100){edges{node{databaseId tag user{username}}}}
    participant1{databaseId name playsRace{name}} participant2{databaseId name playsRace{name}}}}}}}}}"""
COMPETITION_QUERY = """{node(id:"%s"){... on CompetitionType{name participants(first:100%s){
  pageInfo{hasNextPage endCursor}
  edges{node{active elo divisionNum matchCount winCount lossCount tieCount crashCount bot{databaseId}}}}}}}"""


class Arena:
    def __init__(self) -> None:
        self.http = requests.Session()
        self.http.get(SITE, timeout=60).raise_for_status()  # sets the CSRF cookie

    def query(self, text: str) -> dict:
        headers = {"X-CSRFToken": self.http.cookies["csrftoken"], "Referer": SITE}
        resp = self.http.post(SITE + "graphql/", json={"query": text}, headers=headers, timeout=60)
        resp.raise_for_status()
        body = resp.json()
        if body.get("errors"):
            raise RuntimeError(body["errors"])
        return body["data"]["node"]

    def pages(self, template: str, node_id: str, connection: str) -> tuple[str, list[dict]]:
        """All rows of a paged connection, and the node's name."""
        rows, after = [], ""
        while True:
            node = self.query(template % (node_id, after))
            page = node[connection]
            rows += [e["node"] for e in page["edges"]]
            if not page["pageInfo"]["hasNextPage"]:
                return node["name"], rows
            after = ', after:"%s"' % page["pageInfo"]["endCursor"]


def global_id(kind: str, number: int) -> str:
    return base64.b64encode(f"{kind}:{number}".encode()).decode()


def match_row(part: dict, bot_id: int) -> dict:
    match = part["match"]
    sides = [match["participant1"], match["participant2"]]
    enemy = next((s for s in sides if s["databaseId"] != bot_id), sides[1])
    seconds = round(((match["result"] or {}).get("gameSteps") or 0) / STEPS_PER_SECOND)
    return {
        "id": match["databaseId"],
        "started": match["started"],
        "opponent": enemy["name"],
        "race": enemy["playsRace"]["name"],
        "map": match["map"]["name"],
        "result": part["result"],
        "length": f"{seconds // 60}:{seconds % 60:02d}",
        "ranked": part["eloChange"] is not None,
        "change": part["eloChange"] or 0,
    }


def our_tags(part: dict) -> list[str]:
    """What our bot told about the match (bot/report.py), in the order it did. The enemy's tags are in the same list."""
    us = part["bot"]["user"]["username"]
    tags = [(e["node"]["databaseId"], e["node"]["tag"]) for e in part["match"]["tags"]["edges"]
            if (e["node"]["user"] or {}).get("username") == us]
    return [tag for _, tag in sorted(tags)]


def print_tags(parts: list[dict], bot_id: int, newest: int) -> None:
    played = sorted((p for p in parts if p["result"]), key=lambda p: p["match"]["started"], reverse=True)
    for p in played[:newest]:
        m = match_row(p, bot_id)
        print(f"{m['started'][:16]}  {m['result']:<5} {m['length']:>5}  {m['opponent']} ({m['race']}), {m['map']}, "
              f"Elo {p['eloChange'] or 0:+d}, {1000 * (p['avgStepTime'] or 0):.0f} ms per step, match {m['id']}")
        print(f"    {' '.join(our_tags(p)) or 'no tags'}")


def fetch(bot_id: int, competition: int) -> dict:
    arena = Arena()
    name, parts = arena.pages(BOT_QUERY, global_id("BotType", bot_id), "matchParticipations")
    season, entries = arena.pages(COMPETITION_QUERY, global_id("CompetitionType", competition), "participants")
    active = [e for e in entries if e["active"]]
    me = next((e for e in active if e["bot"]["databaseId"] == bot_id), None)
    if me is None:
        raise SystemExit(f"Bot {bot_id} is not active in {season}. Rejoin from the bot's page on aiarena.net.")
    played = sorted((match_row(p, bot_id) for p in parts if p["result"]), key=lambda m: m["started"], reverse=True)
    return {
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "bot": name,
        "botUrl": f"{SITE}bots/{bot_id}/",
        "season": season,
        "elo": me["elo"],
        "rank": 1 + sum(e["elo"] > me["elo"] for e in active),
        "bots": len(active),
        "division": me["divisionNum"],
        "divisions": max(e["divisionNum"] for e in active),
        "wins": me["winCount"],
        "losses": me["lossCount"],
        "ties": me["tieCount"],
        "crashes": me["crashCount"],
        "queued": sum(not p["result"] for p in parts),
        "matches": played,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bot", type=int, default=1591)
    ap.add_argument("--competition", type=int, default=38)
    ap.add_argument("--write", action="store_true", help="update docs/data/ladder.js")
    ap.add_argument("--tags", type=int, metavar="N", help="only the newest N matches, with step times and our tags")
    args = ap.parse_args()
    if args.tags:
        _, parts = Arena().pages(BOT_QUERY, global_id("BotType", args.bot), "matchParticipations")
        print_tags(parts, args.bot, args.tags)
        return
    data = fetch(args.bot, args.competition)
    print(f"{data['bot']} in {data['season']}: {data['wins']}-{data['losses']}-{data['ties']} (W-L-T), "
          f"{data['crashes']} crashes, Elo {data['elo']}, rank {data['rank']} of {data['bots']}, "
          f"division {data['division']} of {data['divisions']}, {data['queued']} queued")
    for m in data["matches"]:
        print(f"  {m['started'][:16]}  {m['result']:<5} {m['length']:>5}  {m['opponent']} ({m['race']}), {m['map']}"
              f"{'' if m['ranked'] else '  [requested, unranked]'}")
    if args.write:
        out = ROOT / "docs" / "data" / "ladder.js"
        out.write_text("// Generated by tools/ladder_status.py --write. Do not edit by hand.\n"
                       f"window.LADDER = {json.dumps(data, indent=2)};\n")
        print(f"Wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
