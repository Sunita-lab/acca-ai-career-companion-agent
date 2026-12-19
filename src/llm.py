"""All LLM calls of the project go through ask_llm().

Order of tries: the primary Gemini model, the fallback Gemini model, then (only when their API keys are
set) Groq and NVIDIA through their OpenAI-compatible chat endpoints. Embeddings are not part of this
chain: they stay on Gemini because the search index was built with them.
"""
import json
import logging
import os
import time

import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

load_dotenv()

logger = logging.getLogger("acca.llm")

PRIMARY_MODEL = os.getenv("PRIMARY_MODEL", "gemini-3.5-flash-lite")
FALLBACK_MODEL = os.getenv("FALLBACK_MODEL", "gemini-3.8-flash")

# Backup providers: (name, key variable, model variable, default model, base URL).
# Model names change often: set GROQ_MODEL / NVIDIA_MODEL in .env to a model your key can use
# (python -m scripts.list_provider_models shows them).
BACKUP_PROVIDERS = (
    ("groq", "GROQ_API_KEY", "GROQ_MODEL", "openai/gpt-oss-120b", "https://api.groq.com/openai/v1"),
    ("nvidia", "NVIDIA_API_KEY", "NVIDIA_MODEL", "qwen/qwen4-35b-a3b",
     "https://integrate.api.nvidia.com/v1"),
)

REQUEST_TIMEOUT_MS = 30_000  # the SDK timeout is in milliseconds
MAX_ATTEMPTS_PER_MODEL = 3
MAX_ATTEMPTS_BACKUP = 2
# Linear backoff: wait = base * attempt number
BASE_WAIT_SECONDS = {"rate_limit": 20, "unavailable": 5, "timeout": 5}

_last_used: dict = {}


class LLMError(RuntimeError):
    """Raised when ask_llm() gives up. `category` helps the UI show a clear message."""

    def __init__(self, message: str, category: str = "unknown"):
        super().__init__(message)
        self.category = category


class ProviderError(RuntimeError):
    """An error from a backup provider, already sorted into the same categories as Gemini errors."""

    def __init__(self, message: str, category: str):
        super().__init__(message)
        self.category = category


def classify_status(status: int, body: str) -> str:
    """Sort an HTTP status of a backup provider into: daily_quota, rate_limit, unavailable, timeout, fatal, unknown."""
    text = body.lower()
    if status == 429:
        if any(w in text for w in ("per day", "daily", "(tpd)", "(rpd)")):
            return "daily_quota"
        return "rate_limit"
    if status in (500, 502, 503, 504):
        return "unavailable"
    if status == 408:
        return "timeout"
    if status in (400, 401, 403, 404, 422):
        return "fatal"
    return "unknown"


def classify_error(e: Exception) -> str:
    """Return one of: daily_quota, rate_limit, unavailable, timeout, fatal, unknown."""
    if isinstance(e, ProviderError):
        return e.category
    text = str(e).lower()
    if isinstance(e, errors.APIError):
        if e.code == 429:
            if "perday" in text or "per day" in text or "daily" in text:
                return "daily_quota"
            return "rate_limit"
        if e.code in (500, 502, 503, 504):
            return "unavailable"
        if e.code == 408:
            return "timeout"
        if e.code in (400, 401, 403, 404):
            return "fatal"
        return "unknown"
    if "timeout" in type(e).__name__.lower() or "timed out" in text:
        return "timeout"
    return "unknown"


# SDK-level retry is switched off (attempts=1): all retrying happens in ask_llm().
_client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY"),
    http_options=types.HttpOptions(
        timeout=REQUEST_TIMEOUT_MS,
        retry_options=types.HttpRetryOptions(attempts=1),
    ),
)


def _generate(model: str, prompt: str, config: types.GenerateContentConfig) -> str | None:
    response = _client.models.generate_content(
        model=model, contents=prompt, config=config
    )
    return response.text


def _post_chat(url: str, headers: dict, payload: dict) -> tuple[int, str]:
    """Send one chat request and return (HTTP status, body text). Tests replace this function."""
    try:
        response = httpx.post(url, headers=headers, json=payload, timeout=REQUEST_TIMEOUT_MS / 1000)
    except httpx.TimeoutException as e:
        raise ProviderError(f"timed out: {e}", "timeout") from e
    except httpx.TransportError as e:
        raise ProviderError(f"connection problem: {e}", "unavailable") from e
    return response.status_code, response.text


def _generate_compatible(provider: str, model: str, prompt: str, system: str | None,
                         json_mode: bool, temperature: float) -> str | None:
    """One call to a backup provider (OpenAI-compatible chat completions)."""
    _, key_var, _, _, base_url = next(p for p in BACKUP_PROVIDERS if p[0] == provider)
    headers = {"Authorization": f"Bearer {os.getenv(key_var)}", "Content-Type": "application/json"}
    system_text = system or ""
    if json_mode:
        system_text = (system_text + "\nReply with one valid JSON object only, no other text.").strip()
    messages = ([{"role": "system", "content": system_text}] if system_text else []) + \
               [{"role": "user", "content": prompt}]
    payload = {"model": model, "messages": messages, "temperature": temperature}
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    status, body = _post_chat(f"{base_url}/chat/completions", headers, payload)
    if status == 400 and json_mode:  # this model may not support JSON mode: ask again without it
        payload.pop("response_format")
        status, body = _post_chat(f"{base_url}/chat/completions", headers, payload)
    if status != 200:
        raise ProviderError(f"HTTP {status}: {body[:200]}", classify_status(status, body))
    try:
        return json.loads(body)["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise ProviderError(f"unexpected response: {body[:200]}", "unknown") from e


def _backup_models() -> list[tuple[str, str]]:
    """Backup (provider, model) pairs whose API key is set. Read at call time so Cloud secrets work."""
    return [(name, os.getenv(model_var, default))
            for name, key_var, model_var, default, _ in BACKUP_PROVIDERS if os.getenv(key_var)]


def last_used() -> dict:
    """Which provider and model answered the latest successful ask_llm() call."""
    return dict(_last_used)


def ask_llm(prompt: str, system: str | None = None, json_mode: bool = False,
            temperature: float = 0.0) -> str:
    config = types.GenerateContentConfig(
        system_instruction=system,
        response_mime_type="application/json" if json_mode else None,
        temperature=temperature,
    )
    last_error: Exception | None = None
    last_category = "unknown"
    chain = [("gemini", PRIMARY_MODEL), ("gemini", FALLBACK_MODEL)] + _backup_models()

    for provider, model in chain:
        attempts = MAX_ATTEMPTS_PER_MODEL if provider == "gemini" else MAX_ATTEMPTS_BACKUP
        for attempt in range(1, attempts + 1):
            try:
                if provider == "gemini":
                    text = _generate(model, prompt, config)
                else:
                    text = _generate_compatible(provider, model, prompt, system, json_mode, temperature)
                if text:
                    _last_used.update(provider=provider, model=model)
                    if (provider, model) != chain[0]:
                        logger.warning("LLM backup used | provider=%s model=%s", provider, model)
                    return text
                last_error, last_category = ValueError("empty response"), "unknown"
                logger.warning("LLM empty response | provider=%s model=%s", provider, model)
                break  # try the next model
            except Exception as e:  # noqa: BLE001
                category = classify_error(e)
                last_error, last_category = e, category
                logger.warning(
                    "LLM error | provider=%s model=%s attempt=%d category=%s | %s: %s",
                    provider, model, attempt, category, type(e).__name__, str(e)[:300],
                )
                if category == "fatal":
                    if provider == "gemini":
                        raise LLMError(f"Fatal LLM error on {model}: {e}", category) from e
                    break  # a wrong key or model name on a backup provider: skip that provider
                if category in ("daily_quota", "unknown"):
                    break  # retrying the same model will not help
                if attempt < attempts:
                    time.sleep(BASE_WAIT_SECONDS[category] * attempt)

    raise LLMError(f"All models failed ({last_category}): {last_error}", last_category)