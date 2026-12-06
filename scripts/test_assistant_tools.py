from types import SimpleNamespace

import src.assistant.tools as tools
from src.assistant.session import Session
from src.profile.schema import CandidateProfile, Education, Project, Skills
from src.skill_gap.baseline import baseline_gap
from src.skill_gap.schema import GapAnalysis, GapItem

profile = CandidateProfile(
    name="Test Student",
    education=[Education(degree="B.Tech CSE", institution="Test University", year="2027")],
    skills=Skills(technical=["Python", "PyTorch"]),
    projects=[Project(title="Sentiment Classifier", technologies=["Python", "PyTorch"])],
)


def mk(job_id, title, req, pref=()):
    return {"job_id": job_id, "title": title, "company": "Acme", "location": "Remote", "domain": "ML/AI",
            "duration": "3 months", "stipend": "INR 10000/month", "description": "Do useful work.",
            "responsibilities": ["Train models."], "required_skills": list(req), "preferred_skills": list(pref),
            "qualifications": ["Enrolled in B.Tech."], "experience_required": "Fresher",
            "education_required": "B.Tech CS/IT"}


JOBS = {"JOB-001": mk("JOB-001", "ML Intern", ["Python", "PyTorch"]),
        "JOB-002": mk("JOB-002", "MLOps Intern", ["Python", "Docker"]),
        "JOB-003": mk("JOB-003", "Java Intern", ["Java", "Spring"])}


def new_session():
    return Session(profile=profile, jobs=JOBS)


# ---- fakes for the heavy functions (no API calls) ----
tools.retrieve_for_profile = lambda p, k=10: [
    {**JOBS["JOB-003"], "retrieval_score": 0.9}, {**JOBS["JOB-002"], "retrieval_score": 0.8},
    {**JOBS["JOB-001"], "retrieval_score": 0.7}][:k]
tools.search_jobs = lambda q, k=10, where=None: [{"job_id": "JOB-002", "score": 0.5}, {"job_id": "JOB-001", "score": 0.4}][:k]
tools.score_job = lambda p, j, max_retries=3: SimpleNamespace(model_dump=lambda: {
    "job_id": j["job_id"], "score": 80, "matched_skills": ["Python"], "missing_skills": ["Docker"],
    "reasoning": "Good match on core skills."})


def fake_gap(p, j, max_retries=3):
    gap = GapItem(skill="Docker", importance="required", priority=1, why_it_matters="Needed to ship models.",
                  learning_steps=["Read the docs", "Containerise one app"], project_idea="Containerise the Sentiment Classifier.")
    return SimpleNamespace(analysis=GapAnalysis(job_id=j["job_id"], gaps=[gap], summary="One required skill is missing."),
                           baseline=baseline_gap(p, j), attempts=1)


tools.analyze_gap = fake_gap
tools.prepare_interview = lambda p, j, max_retries=3: SimpleNamespace(prep=SimpleNamespace(model_dump=lambda: {
    "job_id": j["job_id"], "questions": [{"type": "hr", "question": "Why this internship?"}],
    "revise_topics": [{"topic": "Docker", "reason": "skill_gap", "why": "Missing."}], "strategy": "Revise first."}))
tools.tailor_application = lambda p, j, max_retries=3: SimpleNamespace(
    resume_text="RESUME TEXT " * 20, app=SimpleNamespace(cover_letter="word " * 150), attempts=1)

results = []


def check(name, ok):
    results.append(ok)
    print(f"{'OK  ' if ok else 'FAIL'} {name}")


print("--- validate_tool_call")
s = new_session()
check("unknown tool is rejected", bool(tools.validate_tool_call("book_flight", {}, s)[0]))
check("'none' is always valid", tools.validate_tool_call("none", {}, s) == ([], {}))
check("job tool without job_id and no selection is rejected", bool(tools.validate_tool_call("skill_gap", {}, s)[0]))
s2 = new_session(); s2.selected_job_id = "JOB-002"
check("job tool falls back to the selected job", tools.validate_tool_call("skill_gap", {}, s2) == ([], {"job_id": "JOB-002"}))
check("unknown job_id is rejected", bool(tools.validate_tool_call("skill_gap", {"job_id": "JOB-999"}, s)[0]))
check("job_id is normalised", tools.validate_tool_call("job_details", {"job_id": " job-001 "}, s)[1] == {"job_id": "JOB-001"})
check("compare with one job is rejected", bool(tools.validate_tool_call("compare_jobs", {"job_ids": ["JOB-001"]}, s)[0]))
check("compare with four jobs is rejected", bool(tools.validate_tool_call("compare_jobs", {"job_ids": ["JOB-001", "JOB-002", "JOB-003", "JOB-001"]}, s)[0]))
check("compare with the same job twice is rejected", bool(tools.validate_tool_call("compare_jobs", {"job_ids": ["JOB-001", "JOB-001"]}, s)[0]))
check("compare with two valid jobs is accepted", tools.validate_tool_call("compare_jobs", {"job_ids": ["JOB-001", "job-002"]}, s) == ([], {"job_ids": ["JOB-001", "JOB-002"]}))
check("search with empty query is rejected", bool(tools.validate_tool_call("search_internships", {"query": "  "}, s)[0]))
check("k above the limit is rejected", bool(tools.validate_tool_call("recommend_internships", {"k": 50}, s)[0]))
check("k given as text is accepted", tools.validate_tool_call("recommend_internships", {"k": "3"}, s) == ([], {"k": 3}))
check("recommend uses the default k", tools.validate_tool_call("recommend_internships", {}, s) == ([], {"k": 5}))

print("\n--- run_tool and memory")
s = new_session()
r = tools.run_tool("recommend_internships", {"k": 3}, s)
ids = [x["job_id"] for x in r["data"]["internships"]]
check("recommend ranks by required-skill coverage (code, no AI)", ids == ["JOB-001", "JOB-002", "JOB-003"])
check("recommend stores the list in memory", s.last_job_ids == ids)
r = tools.run_tool("search_internships", {"query": "docker", "k": 2}, s)
check("search stores the list in memory", s.last_job_ids == ["JOB-002", "JOB-001"])
r = tools.run_tool("compare_jobs", {"job_ids": ["JOB-001", "JOB-002"]}, s)
rows = r["data"]["comparison"]
check("compare gives coverage and missing skills", rows[0]["required_coverage"] == 1.0 and rows[1]["missing_required"] == ["Docker"])
r = tools.run_tool("skill_gap", {"job_id": "JOB-002"}, s)
check("skill_gap selects the job in memory", s.selected_job_id == "JOB-002")
check("skill_gap result has gaps and code-only extras", r["data"]["gaps"][0]["skill"] == "Docker" and r["data"]["experience"] == "no_requirement")
r = tools.run_tool("explain_match", {"job_id": "JOB-001"}, s)
check("explain_match returns the score", r["data"]["match"]["score"] == 80 and s.selected_job_id == "JOB-001")
r = tools.run_tool("job_details", {"job_id": "JOB-003"}, s)
check("job_details returns posting fields", r["data"]["responsibilities"] == ["Train models."])
t = tools.run_tool("tailor_application", {"job_id": "JOB-001"}, s)
c = tools.compact_for_llm(t)
check("tailor output is compacted for the LLM", "resume_text" not in c["data"] and c["data"]["cover_letter_words"] == 150)
check("the full resume is kept in the tool result", t["data"]["resume_text"].startswith("RESUME TEXT"))
i = tools.compact_for_llm(tools.run_tool("interview_prep", {"job_id": "JOB-001"}, s))
check("interview output is compacted for the LLM", i["data"]["n_questions"] == 1 and "questions" not in i["data"])

print("\n--- Session.memory_text")
s = new_session()
tools.run_tool("recommend_internships", {"k": 2}, s)
tools.run_tool("job_details", {"job_id": "JOB-002"}, s)
s.add_turn("user", "Which internships suit me?")
m = s.memory_text()
check("memory names the selected job", "Selected job: JOB-002 (MLOps Intern at Acme)" in m)
check("memory numbers the last list", "1. JOB-001" in m and "2. JOB-002" in m)
check("memory includes the recent conversation", "user: Which internships suit me?" in m)
for n in range(20):
    s.add_turn("user", f"message {n}")
check("history is capped", len(s.history) == 12)
print(f"\n{sum(results)}/{len(results)} checks OK")