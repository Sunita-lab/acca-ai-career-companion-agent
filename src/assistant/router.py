"""Router of the Career Assistant: one LLM call decides which tool to use (or none).

The decision is validated in code (the tool exists, the job ids exist, the arguments are
sane) and retried with the problems fed back. It runs once per step of the agent loop:
'none' means no tool is needed (or enough tool results are already there).
"""
import json
from dataclasses import dataclass

from src.assistant.session import Session
from src.assistant.tools import NO_TOOL, TOOL_SPECS, validate_tool_call
from src.llm import ask_llm

SYSTEM = (
    "You are the router of a career assistant for engineering students looking for internships. "
    "You choose which tool answers the student's latest message. Return only valid JSON."
)

PROMPT = """TOOLS:
{tools}

MEMORY:
{memory}

TOOL RESULTS ALREADY OBTAINED IN THIS TURN:
{results}

STUDENT'S LATEST MESSAGE:
{message}

Rules:
- Choose exactly one tool, or "none".
- Use "none" for greetings, thanks, general advice that needs no data, when the student's request needs a specific job but none is selected or can be worked out from the memory (the next step will ask the student which job they mean), and when the tool results above already contain what is needed to answer.
- References: "the Nth one", "the second", "first two" mean items of the last list in MEMORY; "this job", "it", "that internship" mean the selected job; a job id such as JOB-123 in the message is used as written. Always write job ids in "args" (job_id or job_ids).
- Use a tool only when its data is needed. Do not call a tool whose result is already in the tool results above.
- "reason": one short sentence.

Return JSON exactly in this shape:
{{"tool": "<tool name or none>", "args": {{...}}, "reason": "<one sentence>"}}"""


class RouterError(RuntimeError):
    """Raised when the router output is still invalid after all retries."""

    def __init__(self, message: str, problems: list[str]):
        super().__init__(message)
        self.problems = problems


@dataclass
class RouteDecision:
    tool: str
    args: dict
    reason: str
    attempts: int                      # number of LLM calls
    first_attempt_problems: list[str]  # violations before any retry (used in evaluation)


def _tools_text() -> str:
    lines = [f"- {name}: {spec}" for name, spec in TOOL_SPECS.items()]
    lines.append(f"- {NO_TOOL}: no tool needed")
    return "\n".join(lines)


def _results_text(tool_results: list[dict] | None) -> str:
    if not tool_results:
        return "none"
    return json.dumps(tool_results, ensure_ascii=False)[:3000]


def route(message: str, session: Session, tool_results: list[dict] | None = None,
          max_retries: int = 3) -> RouteDecision:
    prompt = PROMPT.format(tools=_tools_text(), memory=session.memory_text(),
                           results=_results_text(tool_results), message=message)
    problems: list[str] = []
    first_problems: list[str] | None = None

    for attempt in range(1, max_retries + 1):
        full_prompt = prompt
        if problems:
            full_prompt += (
                "\n\nYour previous answer had these problems:\n- "
                + "\n- ".join(problems)
                + "\nFix all of them and return valid JSON only."
            )
        raw = ask_llm(full_prompt, system=SYSTEM, json_mode=True, temperature=0.0)
        data, args = {}, {}
        try:
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("the answer must be a JSON object")
            tool = data.get("tool")
            if not isinstance(tool, str):
                problems = ["'tool' must be a string"]
            else:
                problems, args = validate_tool_call(tool, data.get("args") or {}, session)
        except (ValueError, TypeError) as e:
            problems = [f"output is not valid JSON for the required shape: {str(e)[:200]}"]
        if first_problems is None:
            first_problems = list(problems)
        if not problems:
            return RouteDecision(tool, args, str(data.get("reason", ""))[:200], attempts=attempt,
                                 first_attempt_problems=first_problems)

    raise RouterError(f"No valid routing decision after {max_retries} attempts: {problems}", problems)