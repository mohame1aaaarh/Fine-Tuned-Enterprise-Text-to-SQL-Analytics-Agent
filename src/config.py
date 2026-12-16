"""Settings loaded from environment variables (or a .env file).

Everything provider-specific lives here. The rest of the code never names a
vendor: it only knows a base_url, a model name and an API key, so any
OpenAI-compatible endpoint works (Gemini, OpenAI, Groq, OpenRouter, Ollama,
LM Studio, vLLM, a company gateway...).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - dotenv is a convenience, not a requirement
    def load_dotenv(*_args, **_kwargs):
        return False

REPO_ROOT = Path(__file__).resolve().parents[1]

# Handy starting points. They are only defaults for the sidebar / .env file;
# any other OpenAI-compatible URL works just as well.
PROVIDER_PRESETS: dict[str, dict[str, str]] = {
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "model": "gemini-flash-latest",
        "api_key_hint": "Google AI Studio key",
    },
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "api_key_hint": "OpenAI key",
    },
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "model": "llama-3.3-70b-versatile",
        "api_key_hint": "Groq key",
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "model": "qwen/qwen-2.5-coder-32b-instruct",
        "api_key_hint": "OpenRouter key",
    },
    "ollama": {
        "base_url": "http://localhost:11434/v1",
        "model": "qwen2.5-coder:7b",
        "api_key_hint": "any value, e.g. ollama",
    },
    "lmstudio": {
        "base_url": "http://localhost:1234/v1",
        "model": "local-model",
        "api_key_hint": "any value",
    },
}


@dataclass(frozen=True)
class Settings:
    llm_base_url: str = ""
    llm_model: str = ""
    llm_api_key: str = ""
    llm_temperature: float = 0.0
    database_url: str = "sqlite:///database/ecommerce.db"
    max_rows: int = 500
    query_timeout_s: int = 15
    max_attempts: int = 2
    provider: str = ""

    def replace(self, **kwargs) -> "Settings":
        return replace(self, **kwargs)


def load_settings(**overrides) -> Settings:
    """Read settings from the environment, then apply explicit overrides."""
    load_dotenv(REPO_ROOT / ".env")

    provider = (os.getenv("LLM_PROVIDER") or "").strip().lower()
    preset = PROVIDER_PRESETS.get(provider, {})

    settings = Settings(
        provider=provider,
        llm_base_url=(os.getenv("LLM_BASE_URL") or preset.get("base_url", "")).strip(),
        llm_model=(os.getenv("LLM_MODEL") or preset.get("model", "")).strip(),
        llm_api_key=(os.getenv("LLM_API_KEY") or "").strip(),
        llm_temperature=float(os.getenv("LLM_TEMPERATURE", "0") or 0),
        database_url=(os.getenv("DATABASE_URL") or Settings.database_url).strip(),
        max_rows=int(os.getenv("MAX_ROWS", Settings.max_rows) or Settings.max_rows),
        query_timeout_s=int(os.getenv("QUERY_TIMEOUT_S", Settings.query_timeout_s) or Settings.query_timeout_s),
        max_attempts=int(os.getenv("MAX_ATTEMPTS", Settings.max_attempts) or Settings.max_attempts),
    )
    return settings.replace(**{k: v for k, v in overrides.items() if v not in (None, "")})
