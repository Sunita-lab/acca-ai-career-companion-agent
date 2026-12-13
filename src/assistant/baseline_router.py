"""Baseline router for the evaluation: plain keyword rules, no LLM, no memory.

The rules were written once, before the LLM router was run on the test queries, and were not
tuned afterwards. It resolves only job ids written in the message (e.g. JOB-022); words like
"the second one" are not understood. The first matching rule wins.

Milestone 4: rules for the four tracker tools were added at the top, after the tracker queries
(data/eval/routing_queries_m4.json) were written and before any router run on them.
The author knew those queries when writing the rules, so this baseline is not blind for them.
The rules do not change the result of any of the 20 original queries (checked in a sandbox).
"""
import re

from src.assistant.session import Session
from src.assistant.tools import NO_TOOL, validate_tool_call

RULES = [
    ("my applications", "list_applications"),
    ("pending", "list_applications"),
    ("status of", "list_applications"),
    ("deadline", "upcoming_reminders"),
    ("reminder", "upcoming_reminders"),
    ("add a note", "update_application"),
    ("i applied", "update_application"),
    ("mark ", "update_application"),
    ("tracker", "track_internship"),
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
    elif tool == "update_application":
        # a keyword router cannot work out what changed: it stores the message as a note
        args = {"note": message, **({"job_id": ids[0]} if ids else {})}
    elif ids:
        args = {"job_id": ids[0]}
    problems, resolved = validate_tool_call(tool, args, session)
    return tool, (None if problems else resolved)