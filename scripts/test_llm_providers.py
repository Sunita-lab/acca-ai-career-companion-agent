"""Offline checks of the backup providers in ask_llm() (no network: the HTTP call and Gemini are replaced).

Run from the project root:  python -m scripts.test_llm_providers
"""
import json
import logging
import os

from google.genai import errors

import src.llm as llm

logging.getLogger("acca.llm").setLevel(logging.CRITICAL)
for _key in ("GROQ_API_KEY", "NVIDIA_API_KEY", "GROQ_MODEL", "NVIDIA_MODEL"):
    os.environ.pop(_key, None)

CHECKS = []
GEMINI_WAITS = [5, 10, 5, 10]   # the waits ask_llm() makes while the two Gemini models keep failing
BUSY = errors.ServerError(503, {"error": {"code": 503, "status": "UNAVAILABLE", "message": "overloaded"}})
BAD = errors.ClientError(400, {"error": {"code": 400, "status": "INVALID_ARGUMENT", "message": "bad"}})


def ok_body(text):
    return 200, json.dumps({"choices": [{"message": {"content": text}}]})


def scenario(name, check, gemini=BUSY, groq=None, nvidia=None, keys=("groq", "nvidia"), json_mode=False,
             env=None):
    """Run ask_llm() with scripted outcomes and let `check(result, error_category, posts, sleeps)` judge it."""
    for var in ("GROQ_API_KEY", "NVIDIA_API_KEY", "GROQ_MODEL", "NVIDIA_MODEL"):
        os.environ.pop(var, None)
    if "groq" in keys:
        os.environ["GROQ_API_KEY"] = "test-groq-key"
    if "nvidia" in keys:
        os.environ["NVIDIA_API_KEY"] = "test-nvidia-key"
    os.environ.update(env or {})
    script = {"groq": list(groq or []), "nvidia": list(nvidia or [])}
    posts, sleeps = [], []

    def fake_generate(model, prompt, config):
        if isinstance(gemini, Exception):
            raise gemini
        return gemini

    def fake_post(url, headers, payload):
        who = "groq" if "groq" in url else "nvidia"
        posts.append({"who": who, "headers": headers, "payload": json.loads(json.dumps(payload))})
        outcome = script[who].pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    llm._generate, llm._post_chat, llm.time.sleep = fake_generate, fake_post, sleeps.append
    try:
        result, category = llm.ask_llm("hello", system="be brief", json_mode=json_mode), None
    except llm.LLMError as e:
        result, category = None, e.category
    ok = bool(check(result, category, posts, sleeps))
    CHECKS.append(ok)
    print(("OK   " if ok else "FAIL ") + name)


scenario("no backup keys: Gemini failing gives up as before and no backup is called",
         lambda r, c, p, s: r is None and c == "unavailable" and p == [], keys=())
scenario("Gemini failing, Groq answers; the answer and the model used are reported",
         lambda r, c, p, s: r == "from groq" and llm.last_used() == {"provider": "groq", "model": "openai/gpt-oss-120b"}
         and len(p) == 1, groq=[ok_body("from groq")])
scenario("the request carries the key as a Bearer header, the system text and the user prompt",
         lambda r, c, p, s: p[0]["headers"]["Authorization"] == "Bearer test-groq-key"
         and p[0]["payload"]["messages"] == [{"role": "system", "content": "be brief"},
                                            {"role": "user", "content": "hello"}],
         groq=[ok_body("x")])
scenario("a model name from the environment is used",
         lambda r, c, p, s: p[0]["payload"]["model"] == "my-model", groq=[ok_body("x")],
         env={"GROQ_MODEL": "my-model"})
scenario("Groq rate limited twice -> NVIDIA answers (one wait between the two Groq tries)",
         lambda r, c, p, s: r == "from nvidia" and [x["who"] for x in p] == ["groq", "groq", "nvidia"] and s == GEMINI_WAITS + [20],
         groq=[(429, "rate limit"), (429, "rate limit")], nvidia=[ok_body("from nvidia")])
scenario("Groq daily limit -> no retry on Groq, NVIDIA answers",
         lambda r, c, p, s: r == "from nvidia" and [x["who"] for x in p] == ["groq", "nvidia"] and s == GEMINI_WAITS,
         groq=[(429, "Rate limit reached ... on tokens per day (TPD)")], nvidia=[ok_body("from nvidia")])
scenario("wrong key on Groq (401) is skipped, not raised; NVIDIA answers",
         lambda r, c, p, s: r == "from nvidia" and [x["who"] for x in p] == ["groq", "nvidia"],
         groq=[(401, "invalid key")], nvidia=[ok_body("from nvidia")])
scenario("every provider failing for good gives up with the last category",
         lambda r, c, p, s: r is None and c == "fatal", groq=[(404, "no model")], nvidia=[(404, "no model")])
scenario("an empty answer from Groq moves on to NVIDIA",
         lambda r, c, p, s: r == "from nvidia", groq=[ok_body("")], nvidia=[ok_body("from nvidia")])
scenario("a broken response body is not a crash: the next provider answers",
         lambda r, c, p, s: r == "from nvidia", groq=[(200, "not json")], nvidia=[ok_body("from nvidia")])
scenario("a connection problem is retried like an overloaded model",
         lambda r, c, p, s: r == "from groq" and s == GEMINI_WAITS + [5],
         groq=[llm.ProviderError("down", "unavailable"), ok_body("from groq")])
scenario("JSON mode asks for a JSON object and tells the model in the system text",
         lambda r, c, p, s: p[0]["payload"]["response_format"] == {"type": "json_object"}
         and "JSON" in p[0]["payload"]["messages"][0]["content"], groq=[ok_body("{}")], json_mode=True)
scenario("a model that rejects JSON mode (400) is asked again without it",
         lambda r, c, p, s: r == "{}" and len(p) == 2 and "response_format" not in p[1]["payload"],
         groq=[(400, "response_format not supported"), ok_body("{}")], json_mode=True)
scenario("a fatal Gemini error still raises at once (unchanged behaviour), no backup is tried",
         lambda r, c, p, s: r is None and c == "fatal" and p == [], gemini=BAD)
scenario("Gemini working: the backups are never called",
         lambda r, c, p, s: r == "gemini answer" and p == [], gemini="gemini answer")

print(f"\n{sum(CHECKS)}/{len(CHECKS)} checks OK")