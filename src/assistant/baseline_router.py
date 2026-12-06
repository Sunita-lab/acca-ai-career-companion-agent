"""Baseline router for the evaluation: plain keyword rules, no LLM, no memory.

The rules were written once, before the LLM router was run on the test queries, and were not
tuned afterwards. It resolves only job ids written in the message (e.g. JOB-022); words like
"the second one" are not understood. The first matching rule wins.
"""
import re

from src.assistant.session import Session
from src.assistant.tools import NO_TOOL, validate_tool_call

RULES = [
    ("compare", "compare_jobs"),
    ("interview", "interview_prep"),
    ("cover letter", "tailor_application"),
    ("resume", "tailor_application"),
    ("missing", "skill_gap"),
    ("learn", "skill_gap"),
    ("requirement", "job_details"),
    ("stipend", "job_details"),
    ("location", "job_details"),
    ("involve", "job_details"),
    ("good match", "explain_match"),
    ("fit", "explain_match"),
    ("suit", "recommend_internships"),
    ("recommend", "recommend_internships"),
    ("find", "search_internships"),
    ("show me", "search_internships"),
    ("search", "search_internships"),
]


def baseline_route(message: str, session: Session) -> tuple[str, dict | None]:
    """Return (tool, resolved_args). resolved_args is None if the arguments are not valid."""
    text = message.lower()
    tool = next((t for kw, t in RULES if kw in text), NO_TOOL)
    ids = re.findall(r"JOB-\d+", message.upper())
    args: dict = {}
    if tool == "compare_jobs":
        args = {"job_ids": ids}
    elif tool == "search_internships":
        args = {"query": message}
    elif ids:
        args = {"job_id": ids[0]}
    problems, resolved = validate_tool_call(tool, args, session)
    return tool, (None if problems else resolved)