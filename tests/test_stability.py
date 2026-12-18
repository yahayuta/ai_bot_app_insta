"""Stability AI Stable Image Core (REST) and the OpenAI fallback."""
import pytest

import main


class FakeResponse:
    def __init__(self, status_code=200, content=b"PNGDATA", headers=None, text=""):
        self.status_code = status_code
        self.content = content
        self.headers = headers if headers is not None else {"finish-reason": "SUCCESS"}
        self.text = text


def test_generate_stability_image_calls_core_endpoint(monkeypatch, tmp_path):
    calls = []

    def fake_post(url, headers, files, data, timeout):
        calls.append((url, headers, data))
        return FakeResponse()

    monkeypatch.setattr(main.requests, "post", fake_post)
    path = tmp_path / "out.png"
    main.generate_stability_image("a fox", "blurry", str(path))

    url, headers, data = calls[0]
    assert url.endswith("/v2beta/stable-image/generate/core")
    assert headers["accept"] == "image/*"
    assert headers["authorization"].startswith("Bearer ")
    assert data["aspect_ratio"] == "4:5"
    assert data["negative_prompt"] == "blurry"
    assert path.read_bytes() == b"PNGDATA"


def test_generate_stability_image_raises_on_http_error(monkeypatch, tmp_path):
    monkeypatch.setattr(main.requests, "post",
                        lambda *a, **k: FakeResponse(status_code=403, text="content_moderation"))
    with pytest.raises(RuntimeError, match="403"):
        main.generate_stability_image("a fox", "", str(tmp_path / "x.png"))


def test_generate_stability_image_raises_on_filtered_result(monkeypatch, tmp_path):
    monkeypatch.setattr(main.requests, "post",
                        lambda *a, **k: FakeResponse(headers={"finish-reason": "CONTENT_FILTERED"}))
    with pytest.raises(RuntimeError, match="CONTENT_FILTERED"):
        main.generate_stability_image("a fox", "", str(tmp_path / "x.png"))


def test_stability_post_image_uses_stability_when_available(monkeypatch):
    monkeypatch.setattr(main, "generate_stability_image", lambda p, n, path: None)
    monkeypatch.setattr(main, "generate_openai_image_file",
                        lambda p, path: pytest.fail("should not fall back"))
    assert main.generate_stability_post_image("kw", "neg", "sentence", "/tmp/x.png") == "stability"


def test_stability_post_image_falls_back_to_openai(monkeypatch, capsys):
    def boom(p, n, path):
        raise RuntimeError("engine retired")

    used = []
    monkeypatch.setattr(main, "generate_stability_image", boom)
    monkeypatch.setattr(main, "generate_openai_image_file", lambda p, path: used.append(p))
    assert main.generate_stability_post_image("kw", "neg", "sentence", "/tmp/x.png") == "openai"
    assert used == ["sentence"]
    assert "falling back to OpenAI" in capsys.readouterr().out


def test_stability_endpoint_posts_with_provider_hashtag(monkeypatch):
    monkeypatch.setenv("JOB_TOKEN", "")
    monkeypatch.setattr(main, "generate_stability_post_image", lambda *a: "openai")
    monkeypatch.setattr(main, "upload_to_bucket", lambda *a: "https://gcs/test.png")
    monkeypatch.setattr(main, "generate_caption", lambda *a: "Tiny lighthouse, big light")
    posted = []
    monkeypatch.setattr(main, "exec_instagram_post", lambda url, caption: posted.append(caption))
    monkeypatch.setattr(main, "post_to_threads_safely", lambda url, caption: True)
    cleaned = []
    monkeypatch.setattr(main, "remove_img_file", lambda path: cleaned.append(path))

    response = main.app.test_client().get("/stability_post_insta")
    assert response.status_code == 200
    assert "#gptimage2" in posted[0]
    assert len(cleaned) == 1


def test_stability_endpoint_returns_500_when_all_providers_fail(monkeypatch):
    monkeypatch.setenv("JOB_TOKEN", "")

    def boom(*a):
        raise RuntimeError("both down")

    monkeypatch.setattr(main, "generate_stability_post_image", boom)
    response = main.app.test_client().get("/stability_post_insta")
    assert response.status_code == 500
