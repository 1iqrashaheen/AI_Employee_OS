import os
import tempfile
from pathlib import Path

import pytest

SAMPLES = Path(__file__).resolve().parent.parent / "sample_files"


@pytest.fixture(autouse=True)
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("DOC_STORAGE_DIR", str(tmp_path / "files"))
    monkeypatch.setenv("DOC_DB_PATH", str(tmp_path / "docs.db"))
    monkeypatch.setenv("DOC_LLM", "off")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    for k in ("DOC_MAX_UPLOAD_MB", "DOC_MAX_PAGES", "DOC_OCR_ENABLED"):
        monkeypatch.delenv(k, raising=False)


def sample(name: str) -> bytes:
    return (SAMPLES / name).read_bytes()


class FakeLLM:
    name, model = "fake", "fake-1"

    def __init__(self, reply="", error=None):
        self.reply, self.error, self.calls = reply, error, []

    def generate(self, system, user):
        self.calls.append((system, user))
        if self.error:
            raise self.error
        r = self.reply
        return r(system, user) if callable(r) else r
