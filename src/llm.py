import logging
import os
import time

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

load_dotenv()

logger = logging.getLogger("acca.llm")

PRIMARY_MODEL = os.getenv("PRIMARY_MODEL", "gemini-3.5-flash-lite")
FALLBACK_MODEL = os.getenv("FALLBACK_MODEL", "gemini-3.8-flash")

REQUEST_TIMEOUT_MS = 30_000  # the SDK timeout is in milliseconds
MAX_ATTEMPTS_PER_MODEL = 3
# Linear backoff: wait = base * attempt number
BASE_WAIT_SECONDS = {"rate_limit": 20, "unavailable": 5, "timeout": 5}


class LLMError(RuntimeError):
    """Raised when ask_llm() gives up. `category` helps the UI show a clear message."""

    def __init__(self, message: str, category: str = "unknown"):
        super().__init__(message)
        self.category = category


def classify_error(e: Exception) -> str:
    """Return one of: daily_quota, rate_limit, unavailable, timeout, fatal, unknown."""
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


def ask_llm(prompt: str, system: str | None = None, json_mode: bool = False,
            temperature: float = 0.0) -> str:
    config = types.GenerateContentConfig(
        system_instruction=system,
        response_mime_type="application/json" if json_mode else None,
        temperature=temperature,
    )
    last_error: Exception | None = None
    last_category = "unknown"

    for model in (PRIMARY_MODEL, FALLBACK_MODEL):
        for attempt in range(1, MAX_ATTEMPTS_PER_MODEL + 1):
            try:
                text = _generate(model, prompt, config)
                if text:
                    return text
                last_error, last_category = ValueError("empty response"), "unknown"
                logger.warning("LLM empty response | model=%s", model)
                break  # try the next model
            except Exception as e:  # noqa: BLE001
                category = classify_error(e)
                last_error, last_category = e, category
                logger.warning(
                    "LLM error | model=%s attempt=%d category=%s | %s: %s",
                    model, attempt, category, type(e).__name__, str(e)[:300],
                )
                if category == "fatal":
                    raise LLMError(f"Fatal LLM error on {model}: {e}", category) from e
                if category in ("daily_quota", "unknown"):
                    break  # retrying the same model will not help
                if attempt < MAX_ATTEMPTS_PER_MODEL:
                    time.sleep(BASE_WAIT_SECONDS[category] * attempt)

    raise LLMError(f"All models failed ({last_category}): {last_error}", last_category)