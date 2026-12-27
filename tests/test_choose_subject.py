"""Subjects are random, but recent ones are not repeated."""
import json

import main
import prompts


class FakeBlob:
    def __init__(self, data=None, fail_write=False):
        self.data = data
        self.fail_write = fail_write

    def exists(self):
        return self.data is not None

    def download_as_text(self):
        return self.data

    def upload_from_string(self, data, content_type=None):
        if self.fail_write:
            raise RuntimeError("no write access")
        self.data = data


def _use(monkeypatch, blob):
    class Client:
        def bucket(self, name):
            return self

        def blob(self, name):
            return blob

    monkeypatch.setattr(main.storage, "Client", Client, raising=False)


def test_no_repeat_within_the_history_window(monkeypatch):
    blob = FakeBlob()
    _use(monkeypatch, blob)
    picks = [main.choose_subject() for _ in range(200)]
    window = main.RECENT_SUBJECTS_LIMIT + 1
    for i in range(len(picks) - window + 1):
        assert len(set(picks[i:i + window])) == window
    assert len(json.loads(blob.data)) == main.RECENT_SUBJECTS_LIMIT


def test_broken_or_missing_history_still_returns_a_subject(monkeypatch):
    _use(monkeypatch, FakeBlob(data="not json"))
    assert main.choose_subject() in prompts.SUBJECTS
    _use(monkeypatch, FakeBlob(data="[]", fail_write=True))
    assert main.choose_subject() in prompts.SUBJECTS

    def boom():
        raise RuntimeError("no storage")

    monkeypatch.setattr(main.storage, "Client", boom, raising=False)
    assert main.choose_subject() in prompts.SUBJECTS
