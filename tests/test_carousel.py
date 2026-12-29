"""One scene in several styles, published as a single labeled carousel."""
import pytest

import main


class Res:
    text = "{}"

    def __init__(self, new_id="0", status=200):
        self.new_id, self.status_code = new_id, status

    def json(self):
        return {"id": self.new_id, "status_code": "FINISHED", "status": "FINISHED"}


def _fake_api(monkeypatch, fail_on=None):
    posts = []

    def fake_post(url, params=None, **kw):
        posts.append((url.rsplit("/", 1)[1], dict(params)))
        return Res(str(len(posts)), 400 if len(posts) == fail_on else 200)

    monkeypatch.setattr(main.requests, "post", fake_post)
    monkeypatch.setattr(main.requests, "get", lambda url, **kw: Res())
    return posts


def test_label_and_caption_are_on_the_carousel_container_only(monkeypatch):
    posts = _fake_api(monkeypatch)
    main.exec_instagram_carousel(["u1", "u2", "u3"], "caption")
    assert [endpoint for endpoint, _ in posts] == ["media"] * 4 + ["media_publish"]
    for _, params in posts[:3]:
        assert params["is_carousel_item"] == "true"
        assert "is_ai_generated" not in params and "caption" not in params
    parent = posts[3][1]
    assert parent["media_type"] == "CAROUSEL" and parent["children"] == "1,2,3"
    assert parent["is_ai_generated"] == "true" and parent["caption"] == "caption"
    assert posts[4][1]["creation_id"] == "4"


@pytest.mark.parametrize("fail_on", [2, 4])
def test_nothing_is_published_when_a_container_fails(monkeypatch, fail_on):
    posts = _fake_api(monkeypatch, fail_on=fail_on)
    with pytest.raises(Exception):
        main.exec_instagram_carousel(["u1", "u2", "u3"], "caption")
    assert "media_publish" not in [endpoint for endpoint, _ in posts]


def test_threads_carousel_carries_the_text_on_the_parent(monkeypatch):
    posts = _fake_api(monkeypatch)
    assert main.post_to_threads_safely(["u1", "u2", "u3"], "x" * 600) is True
    assert [endpoint for endpoint, _ in posts] == ["threads"] * 4 + ["threads_publish"]
    assert all(p["is_carousel_item"] == "true" and "text" not in p for _, p in posts[:3])
    parent = posts[3][1]
    assert parent["media_type"] == "CAROUSEL" and parent["children"] == "1,2,3"
    assert len(parent["text"]) == 500


def test_threads_carousel_failure_does_not_raise(monkeypatch):
    posts = _fake_api(monkeypatch, fail_on=2)
    assert main.post_to_threads_safely(["u1", "u2", "u3"], "text") is False
    assert "threads_publish" not in [endpoint for endpoint, _ in posts]


def test_story_failure_does_not_raise_and_cleans_up(monkeypatch):
    def boom(url):
        raise RuntimeError("story down")

    removed = []
    monkeypatch.setattr(main, "build_story_collage", lambda paths, out: None)
    monkeypatch.setattr(main, "upload_to_bucket", lambda *a: "https://gcs/story")
    monkeypatch.setattr(main, "exec_instagram_story", boom)
    monkeypatch.setattr(main, "remove_img_file", removed.append)
    assert main.post_carousel_story_safely(["a", "b", "c"], "1") is False
    assert len(removed) == 1


def _run_endpoint(monkeypatch, failing_styles):
    monkeypatch.setenv("JOB_TOKEN", "")
    monkeypatch.setattr(main, "invent_concept", lambda: "a cat in a teacup")
    styles = ["oil painting", "stained glass", "low poly 3D art", "papercut art"]
    monkeypatch.setattr(main.prompts, "pick_carousel_styles", lambda: styles)

    def draw(prompt, path):
        assert prompt.startswith("A cat in a teacup")
        if any(style in prompt for style in failing_styles):
            raise RuntimeError("both providers down")
        return "gemini"

    monkeypatch.setattr(main, "generate_imagen_post_image", draw)
    monkeypatch.setattr(main, "upload_to_bucket", lambda name, path, bucket: f"https://gcs/{name}")
    monkeypatch.setattr(main, "gemini_chat_with_image", lambda path, request: "Hook\nTAGS: cat, teacup, tea")
    removed, published = [], []
    monkeypatch.setattr(main, "remove_img_file", removed.append)
    monkeypatch.setattr(main, "exec_instagram_carousel", lambda urls, caption: published.append((urls, caption)))
    stories, threads = [], []
    monkeypatch.setattr(main, "post_carousel_story_safely", lambda paths, stamp: stories.append(paths))
    monkeypatch.setattr(main, "post_to_threads_safely", lambda urls, caption: threads.append((urls, caption)))
    status = main.app.test_client().get("/carousel_post_insta").status_code
    assert len(removed) == 4
    assert threads == published
    assert [len(paths) for paths in stories] == [len(urls) for urls, _ in published]
    return status, published


def test_failed_slide_is_dropped_and_the_list_follows(monkeypatch):
    status, published = _run_endpoint(monkeypatch, ["stained glass"])
    assert status == 200
    urls, caption = published[0]
    assert len(urls) == 3
    assert "1. Oil painting\n2. Low poly 3D art\n3. Papercut art" in caption


def test_too_few_images_posts_nothing(monkeypatch):
    status, published = _run_endpoint(monkeypatch, ["stained glass", "papercut art"])
    assert status == 500 and published == []
