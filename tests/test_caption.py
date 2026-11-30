"""Caption generation must never return error text for posting."""
import pytest

import main


def test_uses_gemini_when_available(monkeypatch):
    monkeypatch.setattr(main, "gemini_chat_with_image", lambda path, prompt: "gemini caption")
    monkeypatch.setattr(main, "exec_openai_vision", lambda url, prompt: pytest.fail("should not fall back"))
    assert main.generate_caption("/tmp/x.png", "https://example/x", "cat") == "gemini caption"


def test_falls_back_to_openai_when_gemini_fails(monkeypatch):
    def boom(path, prompt):
        raise RuntimeError("402 RESOURCE_EXHAUSTED")

    monkeypatch.setattr(main, "gemini_chat_with_image", boom)
    monkeypatch.setattr(main, "exec_openai_vision", lambda url, prompt: "openai caption")
    assert main.generate_caption("/tmp/x.png", "https://example/x", "cat") == "openai caption"


def test_raises_when_both_fail(monkeypatch):
    def gemini_boom(path, prompt):
        raise RuntimeError("402 RESOURCE_EXHAUSTED")

    def openai_boom(url, prompt):
        raise RuntimeError("openai down")

    monkeypatch.setattr(main, "gemini_chat_with_image", gemini_boom)
    monkeypatch.setattr(main, "exec_openai_vision", openai_boom)
    with pytest.raises(RuntimeError):
        main.generate_caption("/tmp/x.png", "https://example/x", "cat")
