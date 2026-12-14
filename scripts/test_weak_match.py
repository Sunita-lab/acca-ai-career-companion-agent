"""Offline test: free-text search results are flagged as a weak match below the confidence level.

Run: python -m scripts.test_weak_match   (no API calls; search is replaced by a fake)
"""
import json

import src.assistant.tools as tools
from src.assistant.session import Session
from src.profile.schema import CandidateProfile, Education, Project, Skills

profile = CandidateProfile(
    name="Test Student",
    education=[Education(degree="B.Tech CSE", institution="Test University", year="2027")],
    skills=Skills(technical=["Python"]),
    projects=[Project(title="Sentiment Classifier", technologies=["Python"])],
)


def mk(job_id):
    return {"job_id": job_id, "title": "Intern " + job_id, "company": "Acme", "location": "Remote", "domain": "ML/AI",
            "duration": "3 months", "stipend": "INR 10000/month", "required_skills": ["Python"], "preferred_skills": []}


JOBS = {"JOB-001": mk("JOB-001"), "JOB-002": mk("JOB-002")}
results = []


def check(name, ok):
    results.append(bool(ok))
    print(f"{'OK  ' if ok else 'FAIL'} {name}")


def run_with_scores(*scores):
    ids = ["JOB-001", "JOB-002"]
    tools.search_jobs = lambda q, k=10, where=None: [{"job_id": ids[i], "score": s} for i, s in enumerate(scores)]
    s = Session(profile=profile, jobs=JOBS)
    return tools.run_tool("search_internships", {"query": "anything", "k": 2}, s), s


r, s = run_with_scores(0.70, 0.60)
check("best score above the level: no weak-match flag", "weak_match" not in r["data"] and "note" not in r["data"])
r, s = run_with_scores(0.50, 0.45)
check("best score below the level: weak_match is true and a note is given",
      r["data"]["weak_match"] is True and "Weak match" in r["data"]["note"])
check("the closest postings are still listed and remembered",
      len(r["data"]["internships"]) == 2 and s.last_job_ids == ["JOB-001", "JOB-002"])
r, s = run_with_scores(0.40, 0.652)
check("the flag depends on the best score, not the first one", "weak_match" not in r["data"])
r, s = run_with_scores(tools.WEAK_MATCH_SCORE)
check("a score exactly at the level is not flagged", "weak_match" not in r["data"])
tools.search_jobs = lambda q, k=10, where=None: []
r = tools.run_tool("search_internships", {"query": "anything", "k": 2}, Session(profile=profile, jobs=JOBS))
check("no results at all is a weak match", r["data"]["weak_match"] is True and r["data"]["internships"] == [])
check("the flag survives compact_for_llm and is valid JSON",
      json.loads(json.dumps(tools.compact_for_llm(r)))["data"]["weak_match"] is True)
print(f"\n{sum(results)}/{len(results)} checks OK")