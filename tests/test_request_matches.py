"""Asking AI Arena for test matches, against a stand-in for the site."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import request_matches as rm  # noqa: E402

BOTS = [{"id": "A1", "databaseId": 1, "name": "Atlas"}, {"id": "A2", "databaseId": 2, "name": "AtlasTwo"}]


class Site:
    """Answers like the arena and writes down what it was asked."""

    def __init__(self, errors=()) -> None:
        self.cookies, self.asked, self.errors = {"csrftoken": "c"}, [], list(errors)

    def post(self, url, json, headers, timeout):
        self.asked.append((json, headers))
        if "requestMatch" in json["query"]:
            data = {"requestMatch": {"errors": self.errors, "match": [] if self.errors else [{"databaseId": 77}]}}
        else:
            data = {"bots": {"edges": [{"node": b} for b in BOTS]}}
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"data": data})


@pytest.fixture
def site(monkeypatch):
    site = Site()
    monkeypatch.setattr(rm, "Arena", lambda: SimpleNamespace(http=site))
    return site


def test_the_name_must_fit_exactly(site):
    assert rm.Requests().find("atlas")["databaseId"] == 1
    with pytest.raises(SystemExit):
        rm.Requests().find("Atl")


def test_asks_for_the_matches_with_the_key_in_the_header_only(site, monkeypatch, capsys):
    monkeypatch.setenv("AIARENA_API_TOKEN", "secret-key")
    monkeypatch.setattr(sys, "argv", ["request_matches.py", "--bots", "Atlas", "--count", "2"])
    assert rm.main() == 0
    query, headers = site.asked[-1]
    assert query["variables"]["input"] | {"mapPool": ""} == {
        "bot1": rm.global_id("BotType", 1591), "bot2": "A1", "matchCount": 2, "mapSelectionType": "map_pool", "mapPool": ""}
    assert headers["Authorization"] == "Token secret-key" and "secret-key" not in str(query)
    out = capsys.readouterr().out
    assert "77" in out and "secret-key" not in out


@pytest.mark.parametrize("args, token, code", [(["--dry-run"], "k", 0), ([], "", 1)])
def test_asks_for_nothing_on_a_dry_run_or_without_a_key(site, monkeypatch, args, token, code):
    monkeypatch.setenv("AIARENA_API_TOKEN", token)
    monkeypatch.setattr(sys, "argv", ["request_matches.py", "--bots", "Atlas", *args])
    assert rm.main() == code
    assert not any("requestMatch" in q["query"] for q, _ in site.asked)


def test_says_what_the_arena_refused(site):
    site.errors = [{"field": "bot2", "messages": ["That's enough for this month."]}]
    with pytest.raises(RuntimeError, match="enough for this month"):
        rm.Requests("k").request("U", "A1", 1)
