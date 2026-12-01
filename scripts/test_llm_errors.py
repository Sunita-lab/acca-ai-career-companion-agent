from google.genai import errors

from src.llm import classify_error


def fake(cls, code, status, message):
    return cls(code, {"error": {"code": code, "status": status, "message": message}})


cases = [
    ("429 per-minute", fake(errors.ClientError, 429, "RESOURCE_EXHAUSTED",
                            "Quota exceeded for requests per minute"), "rate_limit"),
    ("429 per-day", fake(errors.ClientError, 429, "RESOURCE_EXHAUSTED",
                         "Quota exceeded: GenerateRequestsPerDayPerProjectPerModel"), "daily_quota"),
    ("503", fake(errors.ServerError, 503, "UNAVAILABLE",
                 "The model is overloaded"), "unavailable"),
    ("400", fake(errors.ClientError, 400, "INVALID_ARGUMENT",
                 "Bad request"), "fatal"),
    ("timeout", TimeoutError("timed out"), "timeout"),
    ("other", ValueError("x"), "unknown"),
]

for name, err, expected in cases:
    got = classify_error(err)
    print(f"{'OK  ' if got == expected else 'FAIL'} {name}: expected={expected} got={got}")