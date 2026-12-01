"""A story failure must not fail the job after the feed post is published."""
import pytest

import main


class Res:
    def __init__(self, status=200, body=None):
        self.status_code = status
        self._body = body or {"id": "1", "status_code": "FINISHED"}
        self.text = str(self._body)

    def json(self):
        return self._body


def _patch(monkeypatch, publish_results):
    posts = []

    def fake_post(url, **kw):
        posts.append((url, kw.get("params", {})))
        if url.endswith("/media_publish"):
            return publish_results.pop(0)
        return Res()

    monkeypatch.setattr(main.requests, "post", fake_post)
    monkeypatch.setattr(main.requests, "get", lambda url, **kw: Res())
    monkeypatch.setattr(main.time, "sleep", lambda s: None)
    return posts


def test_story_failure_does_not_raise(monkeypatch, capsys):
    not_found = Res(400, {"error": {"code": 24, "error_subcode": 2207006}})
    posts = _patch(monkeypatch, [Res(), not_found])
    main.exec_instagram_post("https://example.com/a.png", "caption")  # must not raise
    assert "Instagram story post failed" in capsys.readouterr().out
    assert sum(url.endswith("/media_publish") for url, _ in posts) == 2


def test_feed_failure_still_raises(monkeypatch):
    _patch(monkeypatch, [Res(400, {"error": "boom"})])
    with pytest.raises(Exception):
        main.exec_instagram_post("https://example.com/a.png", "caption")
