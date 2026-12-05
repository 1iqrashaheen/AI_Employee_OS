"""AI provider behind a small wrapper (the team uses Gemini through `google-genai`, like the CRM module).
No key, DOC_LLM=off, or any provider error means the caller uses the rules-based fallback."""
from typing import Optional

from .config import Settings, get_settings


class LLM:
    name = "llm"
    model = ""

    def generate(self, system: str, user: str) -> str:          # pragma: no cover - interface
        raise NotImplementedError


class GeminiLLM(LLM):
    name = "gemini"

    def __init__(self, api_key: str, model: str, timeout_ms: int = 30000):
        self.api_key, self.model, self.timeout_ms = api_key, model, timeout_ms

    def generate(self, system: str, user: str) -> str:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=self.api_key, http_options=types.HttpOptions(
            timeout=self.timeout_ms, retry_options=types.HttpRetryOptions(attempts=1)))
        resp = client.models.generate_content(
            model=self.model, contents=user,
            config=types.GenerateContentConfig(system_instruction=system, temperature=0.1))
        return (resp.text or "").strip()


def get_llm(settings: Optional[Settings] = None) -> Optional[LLM]:
    s = settings or get_settings()
    if s.llm_mode == "off" or not s.gemini_api_key:
        return None
    return GeminiLLM(s.gemini_api_key, s.gemini_model)
