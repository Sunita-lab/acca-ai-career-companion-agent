import json

import src.matching.score as score
from src.llm import LLMError
from src.profile.schema import CandidateProfile

profile = CandidateProfile(name="Test Student")
job = {"job_id": "JOB-T", "title": "Test Intern", "company": "X", "location": "Remote",
       "description": "d", "responsibilities": [], "required_skills": ["Python"],
       "preferred_skills": []}
GOOD = json.dumps({"job_id": "JOB-T", "score": 80, "matched_skills": ["Python"],
                   "missing_skills": [],
                   "reasoning": "Strong match on core skills and relevant projects."})


def run(name, replies, calls, expect):
    seen = []

    def fake(prompt, system=None, json_mode=False, temperature=0.0):
        seen.append(prompt)
        r = replies[min(len(seen) - 1, len(replies) - 1)]
        if isinstance(r, Exception):
            raise r
        return r

    score.ask_llm = fake
    try:
        score.score_job(profile, job)
        got = "ok"
    except LLMError as e:
        got = "LLMError:" + e.category
    except RuntimeError:
        got = "RuntimeError"
    ok = got == expect and len(seen) == calls
    print(f"{'OK  ' if ok else 'FAIL'} {name}: got={got} llm_calls={len(seen)}")


run("daily quota goes straight up, no extra waiting",
    [LLMError("quota", "daily_quota")], 1, "LLMError:daily_quota")
run("invalid JSON, then valid", ["not json", GOOD], 2, "ok")
run("always invalid -> gives up after 3 tries", ["not json"], 3, "RuntimeError")