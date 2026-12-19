import os

from google.genai import errors

import src.llm as llm

# This test checks the two Gemini models only: switch the backup providers off, even when .env has their keys.
for _key in ("GROQ_API_KEY", "NVIDIA_API_KEY"):
    os.environ.pop(_key, None)

P, F = llm.PRIMARY_MODEL, llm.FALLBACK_MODEL


def fake_err(cls, code, status, message):
    return cls(code, {"error": {"code": code, "status": status, "message": message}})


RATE = fake_err(errors.ClientError, 429, "RESOURCE_EXHAUSTED", "Quota exceeded for requests per minute")
DAILY = fake_err(errors.ClientError, 429, "RESOURCE_EXHAUSTED", "Quota exceeded: GenerateRequestsPerDayPerProjectPerModel")
BUSY = fake_err(errors.ServerError, 503, "UNAVAILABLE", "The model is overloaded")
BAD = fake_err(errors.ClientError, 400, "INVALID_ARGUMENT", "Bad request")


def run(name, plan, result=None, models=None, sleeps=None, category=None):
    calls, slept, counters = [], [], {}

    def fake_generate(model, prompt, config):
        calls.append(model)
        outcomes = plan[model]
        i = counters.get(model, 0)
        counters[model] = i + 1
        outcome = outcomes[min(i, len(outcomes) - 1)]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    llm._generate = fake_generate
    llm.time.sleep = lambda s: slept.append(s)

    try:
        got, got_cat = llm.ask_llm("hi"), None
    except llm.LLMError as e:
        got, got_cat = None, e.category

    ok = (got == result and got_cat == category
          and calls == models and slept == sleeps)
    print(f"{'OK  ' if ok else 'FAIL'} {name}")
    if not ok:
        print("   got:", got, got_cat, calls, slept)


run("rate limit twice, then success", {P: [RATE, RATE, "ok"]},
    result="ok", models=[P, P, P], sleeps=[20, 40])
run("daily quota -> fallback", {P: [DAILY], F: ["ok-fb"]},
    result="ok-fb", models=[P, F], sleeps=[])
run("fatal 400 -> raise, no fallback", {P: [BAD]},
    category="fatal", models=[P], sleeps=[])
run("503 on both models -> give up", {P: [BUSY], F: [BUSY]},
    category="unavailable", models=[P, P, P, F, F, F], sleeps=[5, 10, 5, 10])
run("empty text -> fallback", {P: [""], F: ["ok-fb"]},
    result="ok-fb", models=[P, F], sleeps=[])