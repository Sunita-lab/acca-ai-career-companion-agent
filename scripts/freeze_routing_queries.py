"""Freeze the 20 routing test queries BEFORE the router is run on them.

Each query has a memory state, the tool a sensible assistant should choose, and (where it can
be worked out) the expected job id(s). The queries are written by the developer, are few,
and none of them appears in the router prompt; treat the result as a small experiment.

States (student profile: P1_ml):
  A: nothing selected, no list shown yet
  B: a list of three jobs was shown (JOB-022, JOB-006, JOB-010), nothing selected
  C: JOB-006 is selected and the same list was shown
"""
import json
from pathlib import Path

OUT_PATH = Path("data/eval/routing_queries.json")

STATES = {
    "A": {"profile_id": "P1_ml", "selected_job_id": None, "last_job_ids": []},
    "B": {"profile_id": "P1_ml", "selected_job_id": None, "last_job_ids": ["JOB-022", "JOB-006", "JOB-010"]},
    "C": {"profile_id": "P1_ml", "selected_job_id": "JOB-006", "last_job_ids": ["JOB-022", "JOB-006", "JOB-010"]},
}

QUERIES = [
    # state A
    ("A", "Which internships suit me?", "recommend_internships", {}),
    ("A", "Find internships in data analytics", "search_internships", {}),
    ("A", "Show me remote machine learning internships", "search_internships", {}),
    ("A", "What are the requirements for JOB-022?", "job_details", {"job_id": "JOB-022"}),
    ("A", "What skills am I missing for JOB-010?", "skill_gap", {"job_id": "JOB-010"}),
    ("A", "Hi, can you help me with my internship search?", "none", {}),
    ("A", "Tell me about this job", "none", {}),
    ("A", "How should I prepare for an interview?", "none", {}),
    # state B
    ("B", "Why is the second one a good match for me?", "explain_match", {"job_id": "JOB-006"}),
    ("B", "Compare the first two", "compare_jobs", {"job_ids": ["JOB-022", "JOB-006"]}),
    ("B", "Compare all three for me", "compare_jobs", {"job_ids": ["JOB-022", "JOB-006", "JOB-010"]}),
    ("B", "What does the third one involve day to day?", "job_details", {"job_id": "JOB-010"}),
    ("B", "Help me write a cover letter for the first one", "tailor_application", {"job_id": "JOB-022"}),
    # state C
    ("C", "What should I learn to improve my chances?", "skill_gap", {"job_id": "JOB-006"}),
    ("C", "Give me interview questions for it", "interview_prep", {"job_id": "JOB-006"}),
    ("C", "Tailor my resume for this internship", "tailor_application", {"job_id": "JOB-006"}),
    ("C", "What is the stipend and location?", "job_details", {"job_id": "JOB-006"}),
    ("C", "How well do I fit this role?", "explain_match", {"job_id": "JOB-006"}),
    ("C", "Thanks, that was helpful!", "none", {}),
    ("C", "Should I apply to this one or the first one in the list?", "compare_jobs", {"job_ids": ["JOB-006", "JOB-022"]}),
]

data = {
    "states": STATES,
    "queries": [{"id": f"Q{i:02d}", "state": s, "message": m, "expected_tool": t, "expected_args": a}
                for i, (s, m, t, a) in enumerate(QUERIES, 1)],
}
OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
OUT_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

from collections import Counter
print(f"Saved {len(data['queries'])} queries to {OUT_PATH}")
print("expected tools:", dict(Counter(q["expected_tool"] for q in data["queries"])))
print("states:", dict(Counter(q["state"] for q in data["queries"])))