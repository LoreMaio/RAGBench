"""LLM client — supports Ollama (local) and Google Generative Language REST API."""
from __future__ import annotations

import logging

import httpx

logger = logging.getLogger(__name__)

# REST API endpoint format:
# https://generativelanguage.googleapis.com/v1beta/models/<model>:generateContent
_GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class OllamaClient:
    def __init__(self, base_url: str, model: str):
        self.base_url = base_url.rstrip("/")
        self.model = model

    def generate(self, prompt: str, temperature: float = 0.7) -> str:
        url = f"{self.base_url}/api/generate"
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": temperature},
        }
        with httpx.Client(timeout=300) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
            return resp.json().get("response", "").strip()

    def list_models(self) -> list[str]:
        try:
            with httpx.Client(timeout=10) as client:
                resp = client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                return [m["name"] for m in resp.json().get("models", [])]
        except Exception as exc:
            logger.warning("Cannot list Ollama models: %s", exc)
            return []


class GeminiClient:
    """Calls the Google Generative Language REST API directly — no SDK required.

    If `endpoint_url` is provided it is used as-is (e.g. a specific model URL).
    Otherwise the URL is built from `model` using the standard v1beta pattern.
    The API key is appended as the `key` query parameter.
    """

    def __init__(self, api_key: str, model: str, endpoint_url: str = ""):
        self.api_key = api_key
        self.model = model
        # Use explicit URL if given, otherwise build from model name
        self.endpoint_url = endpoint_url or _GEMINI_BASE.format(model=model)

    def generate(self, prompt: str, temperature: float = 0.2) -> str:
        url = f"{self.endpoint_url}?key={self.api_key}"
        gen_config: dict = {
            "temperature": temperature,
            "maxOutputTokens": 4096,
        }
        # thinkingConfig is only valid for Gemini 2.0+ models, not Gemma
        if self.model.startswith("gemini-"):
            gen_config["thinkingConfig"] = {"thinkingBudget": 0}
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": gen_config,
        }
        with httpx.Client(timeout=300) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()

        # Skip thought parts (gemma-4 reasoning traces have "thought": true)
        try:
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p["text"] for p in parts if not p.get("thought", False))
            return text.strip()
        except (KeyError, IndexError) as exc:
            logger.error("Unexpected Gemini response structure: %s", data)
            raise RuntimeError(f"Risposta Gemini non parsabile: {exc}") from exc

    def list_models(self) -> list[str]:
        return [self.model]


def get_llm_client(settings: dict, role: str = "default") -> OllamaClient | GeminiClient:
    """Build the right client. role: 'question_gen' | 'evaluator' | 'default'."""
    provider = settings.get("llm_provider", "ollama")

    if provider == "google":
        api_key      = settings.get("google_api_key", "")
        base_model   = settings.get("google_model", "gemini-2.0-flash")
        role_model   = settings.get(f"{role}_model", "").strip()
        model        = role_model or base_model
        endpoint_url = settings.get("gemini_url", "")
        # If a custom URL is set but no role override, use the URL as-is
        # If there IS a role override, rebuild the URL from the role model name
        if endpoint_url and role_model:
            endpoint_url = _GEMINI_BASE.format(model=role_model)
        return GeminiClient(api_key=api_key, model=model, endpoint_url=endpoint_url)
    else:
        base_model = settings.get("ollama_model", "llama3.2")
        role_model = settings.get(f"{role}_model", "").strip()
        return OllamaClient(
            base_url=settings.get("ollama_base_url", "http://localhost:11434"),
            model=role_model or base_model,
        )
