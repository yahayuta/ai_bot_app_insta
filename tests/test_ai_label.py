"""Instagram posts must be created with the AI label."""
import main


class Res:
    def __init__(self, status=200):
        self.status_code = status
        self.text = "{}"

    def json(self):
        return {"id": "1", "status_code": "FINISHED"}


def _run(monkeypatch, reject_story_label=False):
    posts = []

    def fake_post(url, params=None, **kw):
        params = dict(params or {})
        posts.append((url, params))
        is_labeled_story = params.get("media_type") == "STORIES" and "is_ai_generated" in params
        return Res(400 if reject_story_label and is_labeled_story else 200)

    monkeypatch.setattr(main.requests, "post", fake_post)
    monkeypatch.setattr(main.requests, "get", lambda url, **kw: Res())
    monkeypatch.setattr(main.time, "sleep", lambda s: None)
    main.exec_instagram_post("https://example.com/a.png", "caption")
    containers = [p for url, p in posts if url.endswith("/media")]
    published = [p for url, p in posts if url.endswith("/media_publish")]
    return containers, published


def test_feed_and_story_containers_have_ai_label(monkeypatch):
    containers, published = _run(monkeypatch)
    assert [c.get("is_ai_generated") for c in containers] == ["true", "true"]
    assert len(published) == 2
    # The label is a container parameter, not a media_publish parameter.
    assert all("is_ai_generated" not in p for p in published)


def test_story_retries_without_label_when_rejected(monkeypatch):
    containers, published = _run(monkeypatch, reject_story_label=True)
    assert [c.get("is_ai_generated") for c in containers] == ["true", "true", None]
    assert len(published) == 2
