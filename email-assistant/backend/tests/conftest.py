"""Safety net for every test: never touch the developer's real drafts, token, activity log or the real internet."""
import httpx
import pytest

from app import config, http, llm, main
from app.activity import ActivityLog
from app.automation_store import AutomationStore
from app.drafts import DraftStore


def _no_internet(request: httpx.Request) -> httpx.Response:
    raise AssertionError(f"A test tried to call the real internet: {request.url}")


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "GOOGLE_TOKEN_FILE", tmp_path / "isolated.google.token.json")
    monkeypatch.setattr(config, "ACTIVITY_FILE", tmp_path / "isolated.activity.jsonl")
    monkeypatch.setattr(main, "activity", ActivityLog(tmp_path / "isolated.activity.jsonl"))
    monkeypatch.setattr(config, "DRAFTS_FILE", tmp_path / "isolated.drafts.json")
    monkeypatch.setattr(main, "store", DraftStore(tmp_path / "isolated.drafts.json"))
    monkeypatch.setattr(config, "AUTOMATION_FILE", tmp_path / "isolated.automation.json")
    monkeypatch.setattr(main, "auto_store", AutomationStore(tmp_path / "isolated.automation.json"))
    monkeypatch.setattr(config, "SCHEDULER_INTERVAL_SECONDS", 0)
    monkeypatch.setattr(http, "TRANSPORT", httpx.MockTransport(_no_internet))


class ScriptedModel:
    """Stands in for the AI in a test: reply(fn) decides the answer, prompts records what the model was sent."""

    def __init__(self):
        self.prompts: list[str] = []
        self.systems: list[str] = []
        self.fn = lambda system, user: "{}"

    def reply(self, fn_or_text):
        self.fn = fn_or_text if callable(fn_or_text) else (lambda system, user: fn_or_text)


@pytest.fixture
def model(monkeypatch):
    m = ScriptedModel()

    def provider(system: str, user: str) -> str:
        m.systems.append(system)
        m.prompts.append(user)
        return m.fn(system, user)

    monkeypatch.setattr(llm, "PROVIDERS", {**llm.PROVIDERS, "scripted": provider})
    monkeypatch.setattr(llm, "KEYLESS", set(llm.KEYLESS) | {"scripted"})
    monkeypatch.setattr(config, "LLM_PROVIDER", "scripted")
    return m
