"""Gemini client selection: Vertex AI (Google Cloud billing) or AI Studio API key."""
import main


class Recorder:
    def __init__(self):
        self.kwargs = None

    def __call__(self, **kwargs):
        self.kwargs = kwargs
        return object()


def test_uses_vertex_ai_when_enabled(monkeypatch):
    recorder = Recorder()
    monkeypatch.setattr(main.genai, "Client", recorder, raising=False)
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "True")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "yahayuta")
    monkeypatch.delenv("GOOGLE_CLOUD_LOCATION", raising=False)

    main.get_genai_client()
    assert recorder.kwargs == {"vertexai": True, "project": "yahayuta", "location": "global"}


def test_uses_api_key_by_default(monkeypatch):
    recorder = Recorder()
    monkeypatch.setattr(main.genai, "Client", recorder, raising=False)
    monkeypatch.delenv("GOOGLE_GENAI_USE_VERTEXAI", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "key-123")

    main.get_genai_client()
    assert recorder.kwargs == {"api_key": "key-123"}


def test_false_value_keeps_api_key(monkeypatch):
    recorder = Recorder()
    monkeypatch.setattr(main.genai, "Client", recorder, raising=False)
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "false")
    monkeypatch.setenv("GEMINI_API_KEY", "key-123")

    main.get_genai_client()
    assert "api_key" in recorder.kwargs


def test_caption_model_is_not_a_retired_2_5_model():
    assert not main.GEMINI_CAPTION_MODEL.startswith("gemini-2.5")
