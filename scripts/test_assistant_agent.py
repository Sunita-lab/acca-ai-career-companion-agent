import json

import src.assistant.agent as agent
import src.assistant.router as router
from src.assistant.agent import respond
from src.assistant.session import Session
from src.llm import LLMError
from src.profile.schema import CandidateProfile, Education, Project, Skills

profile = CandidateProfile(
    name="Test Student",
    education=[Education(degree="B.Tech CSE", institution="Test University", year="2027")],
    skills=Skills(technical=["Python", "PyTorch"]),
    projects=[Project(title="Sentiment Classifier", technologies=["Python", "PyTorch"])],
)


def mk(job_id, title):
    return {"job_id": job_id, "title": title, "company": "Acme", "location": "Remote", "domain": "ML/AI",
            "duration": "3 months", "stipend": "INR 10000/month", "description": "Do useful work.",
            "responsibilities": ["Train models."], "required_skills": ["Python"], "preferred_skills": [],
            "qualifications": [], "experience_required": "Fresher", "education_required": "B.Tech"}


JOBS = {"JOB-001": mk("JOB-001", "ML Intern"), "JOB-002": mk("JOB-002", "MLOps Intern")}
calls = {"tools": []}


def fake_run_tool(name, args, session):
    calls["tools"].append(name)
    if name == "boom":
        raise ValueError("tool exploded")
    if "job_id" in args:
        session.selected_job_id = args["job_id"]
    return {"tool": name, "data": {"job": {"job_id": args.get("job_id", "JOB-001"), "title": "ML Intern"}}}


agent.run_tool = fake_run_tool


def reply(tool, args=None):
    return json.dumps({"tool": tool, "args": args or {}, "reason": "Because the student asked."})


def scenario(name, router_replies, answer_replies, message="hello", sess=None, router_exc=None):
    sess = sess or Session(profile=profile, jobs=JOBS)
    calls["tools"].clear()
    state = {"r": 0, "a": 0, "answer_prompts": []}

    def fake(prompt, system=None, json_mode=False, temperature=0.0):
        if "router of a career assistant" in (system or ""):
            if router_exc is not None:
                raise router_exc
            r = router_replies[min(state["r"], len(router_replies) - 1)]
            state["r"] += 1
            return r
        state["answer_prompts"].append(prompt)
        a = answer_replies[min(state["a"], len(answer_replies) - 1)]
        state["a"] += 1
        return a

    router.ask_llm = fake
    agent.ask_llm = fake
    return sess, respond(message, sess), state


results = []


def check(name, ok):
    results.append(ok)
    print(f"{'OK  ' if ok else 'FAIL'} {name}")


sess, t, st = scenario("no tool", [reply("none")], ["Hello! I can recommend or search internships for you."], "Thanks, that helps")
check("no tool needed: answer without tool calls", t.tool_calls == [] and "Hello" in t.answer and t.problems == [])
check("both turns are stored in memory", [h["role"] for h in sess.history] == ["user", "assistant"])

sess, t, st = scenario("one tool", [reply("job_details", {"job_id": "JOB-001"}), reply("none")],
                       ["JOB-001 is the ML Intern role at Acme and it needs Python."], "Tell me about JOB-001")
check("one tool then done: router called twice, tool once", calls["tools"] == ["job_details"] and st["r"] == 2)
check("tool result is returned for the UI", t.results[0]["tool"] == "job_details" and t.tool_calls[0]["args"] == {"job_id": "JOB-001"})
check("selected job is stored in memory", sess.selected_job_id == "JOB-001")
check("tool log records the decisions", [e["tool"] for e in sess.tool_log] == ["job_details", "none"])
check("answer prompt contains the tool results", "TOOL RESULTS OF THIS TURN" in st["answer_prompts"][0] and "ML Intern" in st["answer_prompts"][0])

sess, t, st = scenario("invented id", [reply("none")], ["Try JOB-999, it looks great.", "Try JOB-001 instead, it looks great."],
                       "Tell me about JOB-001")
check("answer with an unknown job id is retried", len(st["answer_prompts"]) == 2 and "JOB-999" in st["answer_prompts"][1] and "JOB-999" not in t.answer)

sess, t, st = scenario("always invalid answer", [reply("none")], ["Go for JOB-999 right away, it is perfect."], "hello")
check("answer that stays invalid falls back safely", "could not write a reliable answer" in t.answer and t.problems and len(st["answer_prompts"]) == 3)

sess, t, st = scenario("router failure", [reply("book_flight")], ["unused"], "hello")
check("router failure gives a friendly message", "rephrase" in t.answer and t.tool_calls == [])

sess, t, st = scenario("rate limit", [reply("none")], ["unused"], "hello", router_exc=LLMError("busy", "rate_limit"))
check("LLM rate limit gives a friendly message", "rate-limited" in t.answer)

sess, t, st = scenario("step limit", [reply("job_details", {"job_id": "JOB-001"}), reply("job_details", {"job_id": "JOB-002"}),
                                      reply("compare_jobs", {"job_ids": ["JOB-001", "JOB-002"]}), reply("skill_gap", {"job_id": "JOB-001"})],
                       ["JOB-001 and JOB-002 were checked."], "Tell me everything")
check("loop stops after 3 steps", len(calls["tools"]) == 3 and st["r"] == 3)

sess, t, st = scenario("repeated call", [reply("job_details", {"job_id": "JOB-001"}), reply("job_details", {"job_id": "JOB-001"})],
                       ["JOB-001 is the ML Intern role."], "Tell me about JOB-001")
check("the same tool call twice is not repeated", calls["tools"] == ["job_details"])

agent.run_tool = lambda name, args, session: fake_run_tool("boom", args, session)
sess, t, st = scenario("tool failure", [reply("job_details", {"job_id": "JOB-001"})], ["unused"], "Tell me about JOB-001")
check("tool failure keeps the chat alive", "Something went wrong" in t.answer and "ValueError" in t.answer)
print(f"\n{sum(results)}/{len(results)} checks OK")