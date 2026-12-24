"""The upload to the ladder waits out a short outage of the site."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

requests = pytest.importorskip("requests")
spec = importlib.util.spec_from_file_location("upload", Path(__file__).resolve().parent.parent / "ladder" / "upload.py")
upload = importlib.util.module_from_spec(spec)
spec.loader.exec_module(upload)


@pytest.mark.parametrize("answers, code, slept", [
    ([200], 200, []),
    ([502, 200], 200, [10]),
    ([requests.ConnectionError(), requests.Timeout(), 503, 200], 200, [10, 20, 40]),
    ([403, 200], 403, []),                      # a wrong token stays wrong
    ([502] * 5, 502, [10, 20, 40, 60]),         # the job fails, so somebody sees it
])
def test_it_tries_again_while_the_fault_is_on_their_side(monkeypatch, tmp_path, answers, code, slept):
    path = tmp_path / "Bulwark.zip"
    path.write_bytes(b"zip")
    sent, waited = [], []

    def patch(url, files, **options):
        sent.append(files["bot_zip"][1].read())
        answer = answers[len(sent) - 1]
        if isinstance(answer, Exception):
            raise answer
        return SimpleNamespace(status_code=answer)

    monkeypatch.setattr(upload.requests, "patch", patch)
    monkeypatch.setattr(upload.time, "sleep", waited.append)
    assert upload.upload("https://example.org", "token", path).status_code == code
    assert waited == slept and sent == [b"zip"] * (len(slept) + 1)           # the whole file every time


def test_a_site_that_stays_away_is_an_error(monkeypatch, tmp_path):
    path = tmp_path / "Bulwark.zip"
    path.write_bytes(b"zip")

    def patch(url, **options):
        raise requests.ConnectionError

    monkeypatch.setattr(upload.requests, "patch", patch)
    monkeypatch.setattr(upload.time, "sleep", lambda seconds: None)
    with pytest.raises(requests.ConnectionError):
        upload.upload("https://example.org", "token", path)
