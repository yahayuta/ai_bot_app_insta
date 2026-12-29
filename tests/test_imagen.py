"""Tests for Imagen image generation and fallback."""
import pytest

import main


def test_generate_imagen_post_image_uses_gemini_when_available(monkeypatch):
    calls = []

    def mock_gemini(prompt, path):
        calls.append(("gemini", prompt, path))

    def mock_openai(prompt, path):
        pytest.fail("OpenAI fallback should not be called when Gemini succeeds")

    monkeypatch.setattr(main, "generate_gemini_image", mock_gemini)
    monkeypatch.setattr(main, "generate_openai_image_file", mock_openai)

    provider = main.generate_imagen_post_image("a cute anime cat", "/tmp/test.png")
    assert provider == "gemini"
    assert len(calls) == 1
    assert calls[0][1] == "a cute anime cat"


def test_generate_imagen_post_image_falls_back_to_openai_when_gemini_fails(monkeypatch, capsys):
    def mock_gemini(prompt, path):
        raise RuntimeError("402 RESOURCE_EXHAUSTED: prepayment credits depleted")

    openai_calls = []

    def mock_openai(prompt, path):
        openai_calls.append(("openai", prompt, path))

    monkeypatch.setattr(main, "generate_gemini_image", mock_gemini)
    monkeypatch.setattr(main, "generate_openai_image_file", mock_openai)

    provider = main.generate_imagen_post_image("a cute anime cat", "/tmp/test.png")
    assert provider == "openai"
    assert len(openai_calls) == 1
    out = capsys.readouterr().out
    assert "WARNING: Gemini image generation failed, falling back to OpenAI" in out
    assert "402 RESOURCE_EXHAUSTED" in out


def test_generate_imagen_post_image_raises_when_both_fail(monkeypatch):
    def mock_gemini(prompt, path):
        raise RuntimeError("Gemini error")

    def mock_openai(prompt, path):
        raise RuntimeError("OpenAI error")

    monkeypatch.setattr(main, "generate_gemini_image", mock_gemini)
    monkeypatch.setattr(main, "generate_openai_image_file", mock_openai)

    with pytest.raises(RuntimeError) as exc_info:
        main.generate_imagen_post_image("prompt", "/tmp/test.png")
    assert "OpenAI error" in str(exc_info.value)


def test_imagen_post_insta_endpoint_cleans_up_on_failure(monkeypatch):
    monkeypatch.setenv("JOB_TOKEN", "")
    monkeypatch.setattr(main, "invent_concept", lambda: "a cat in a teacup")
    monkeypatch.setattr(main, "generate_imagen_post_image", lambda prompt, path: "openai")

    def mock_upload(*args):
        raise RuntimeError("GCS upload failed")

    cleaned_up = []
    monkeypatch.setattr(main, "upload_to_bucket", mock_upload)
    monkeypatch.setattr(main, "remove_img_file", lambda path: cleaned_up.append(path))

    client = main.app.test_client()
    response = client.get("/imagen_post_insta")
    assert response.status_code == 500
    assert len(cleaned_up) == 1


def test_imagen_post_insta_success_uses_fallback_hashtags(monkeypatch):
    monkeypatch.setenv("JOB_TOKEN", "")
    monkeypatch.setattr(main, "invent_concept", lambda: "a cat in a teacup")
    monkeypatch.setattr(main, "generate_imagen_post_image", lambda prompt, path: "openai")
    monkeypatch.setattr(main, "upload_to_bucket", lambda time_str, path, bucket: "https://gcs/test.png")
    monkeypatch.setattr(main, "generate_caption", lambda path, url, prompt: "Stunning anime artwork")

    posted_captions = []
    monkeypatch.setattr(main, "exec_instagram_post", lambda url, caption: posted_captions.append(caption))
    monkeypatch.setattr(main, "post_to_threads_safely", lambda url, caption: True)
    monkeypatch.setattr(main, "remove_img_file", lambda path: None)

    client = main.app.test_client()
    response = client.get("/imagen_post_insta")
    assert response.status_code == 200
    assert len(posted_captions) == 1
    assert "Stunning anime artwork" in posted_captions[0]
    assert "#gptimage2" in posted_captions[0]
