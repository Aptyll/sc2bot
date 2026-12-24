"""tools/youtube: the parts that need neither the game nor Google."""

import json
import sys
from pathlib import Path

import pytest

FOLDER = Path(__file__).resolve().parent.parent / "tools" / "youtube"
sys.path.insert(0, str(FOLDER))

requests = pytest.importorskip("requests")
import upload  # noqa: E402

FACTS = {"match": 7, "us": 2, "map": "TorchesAIE_v4", "names": {"1": "Eris", "2": "Bulwark"}, "races": {"1": "Zerg", "2": "Protoss"}}


class Reply:
    def __init__(self, code=200, body=None, headers=None):
        self.status_code, self.body, self.headers, self.ok, self.text = code, body, headers or {}, code < 400, str(body)

    def json(self):
        return self.body


def tube(http):
    made = upload.YouTube.__new__(upload.YouTube)
    made.http = http
    return made


def test_description_names_the_match_so_it_is_found_again():
    made = upload.about(FACTS, "private")
    assert made["snippet"]["title"] == "Bulwark vs Eris: Protoss vs Zerg, full StarCraft 2 AI match"
    assert "https://aiarena.net/matches/7/" in made["snippet"]["description"]
    assert made["status"]["privacyStatus"] == "private"


def test_titles_fit_and_their_thumbnails_exist():
    for match, special in json.loads((FOLDER / "titles.json").read_text()).items():
        assert len(special["title"]) <= 100
        assert (FOLDER / "thumbnails" / f"{match}.jpg").exists()


def test_upload_carries_on_after_a_lost_connection(tmp_path, monkeypatch):
    video = tmp_path / "7.mp4"
    video.write_bytes(bytes(range(256)) * 40)
    size = video.stat().st_size
    monkeypatch.setattr(upload, "PIECE", 4096)
    monkeypatch.setattr(upload.time, "sleep", lambda _: None)

    class Server:
        got, broken = b"", False

        def request(self, method, url, **kw):
            assert kw["headers"]["X-Upload-Content-Length"] == str(size)
            return Reply(headers={"Location": "https://upload"})

        def put(self, url, data=None, headers=None, timeout=None):
            if data is not None:
                if len(self.got) == 4096 and not self.broken:  # half of this piece arrives, then the line drops
                    self.got += data[:2048]
                    self.broken = True
                    raise requests.ConnectionError
                start = int(headers["Content-Range"].split()[1].split("-")[0])
                assert start == len(self.got)
                self.got += data
            if len(self.got) == size:
                return Reply(200, {"id": "abc"})
            return Reply(308, headers={"Range": f"bytes=0-{len(self.got) - 1}"})

    server = Server()
    assert tube(server).send(video, {}) == "abc"
    assert server.got == video.read_bytes()


def test_channel_list_reads_every_page_and_an_empty_channel():
    def item(match, video):
        return {"snippet": {"description": f"x https://aiarena.net/matches/{match}/", "resourceId": {"videoId": video}}}

    class Server:
        empty = False

        def request(self, method, url, **kw):
            return Reply(200, {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU"}}}]})

        def get(self, url, params=None, timeout=None):
            if self.empty:
                return Reply(404)
            if params["pageToken"]:
                return Reply(200, {"items": [item(2, "b")]})
            return Reply(200, {"items": [item(1, "a")], "nextPageToken": "p"})

    Reply.raise_for_status = lambda self: None
    server = Server()
    assert tube(server).videos() == {"1": "a", "2": "b"}
    server.empty = True
    assert tube(server).videos() == {}


def test_later_parts_are_shorter_and_leave_no_gap():
    pytest.importorskip("aiohttp")
    pytest.importorskip("numpy")
    import film
    parts = film.split(18562, 4)
    assert parts[0][0] == 0 and parts[-1][1] == 18562
    assert all(a[1] == b[0] for a, b in zip(parts, parts[1:]))
    sizes = [b - a for a, b in parts]
    assert sizes == sorted(sizes, reverse=True)
