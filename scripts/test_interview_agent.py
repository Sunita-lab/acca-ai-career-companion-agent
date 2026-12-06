import json

import src.interview.agent as agent
from src.profile.schema import CandidateProfile, Education, Project, Skills

profile = CandidateProfile(
    name="Test Student",
    education=[Education(degree="B.Tech CSE", institution="Test University", year="2027")],
    skills=Skills(technical=["Python", "SQL"]),
    projects=[Project(title="Sentiment Classifier", technologies=["Python", "PyTorch"]),
              Project(title="Image Classifier", technologies=["Python", "OpenCV"])],
)
job = {
    "job_id": "JOB-X", "title": "ML Intern", "domain": "ML/AI",
    "description": "Train and deploy small models.",
    "responsibilities": ["Train and evaluate models.", "Deploy models as services."],
    "required_skills": ["Python", "PyTorch", "Linear Algebra"],
    "preferred_skills": ["Docker"],
}


def q(qtype, based_on, text, diff):
    return {"type": qtype, "question": text, "difficulty": diff, "based_on": based_on,
            "prep_tip": "Revise the basics and prepare one short example."}


QUESTIONS = [
    q("technical", "Python", "How do Python generators differ from lists?", "easy"),
    q("technical", "PyTorch", "What does loss.backward() do in PyTorch?", "medium"),
    q("technical", "Docker", "What is the difference between an image and a container?", "hard"),
    q("resume_based", "B.Tech CSE", "How did your B.Tech CSE courses prepare you for ML work?", "easy"),
    q("resume_based", "SQL", "Describe a query you wrote that used a join.", "medium"),
    q("project_based", "Sentiment Classifier", "How did you evaluate the Sentiment Classifier?", "medium"),
    q("project_based", "Image Classifier", "How did you avoid overfitting in the Image Classifier?", "hard"),
    q("role_specific", "Train and evaluate models.", "How would you choose a validation split for a small dataset?", "medium"),
    q("role_specific", "Deploy models as services.", "What would you check before putting a model behind an API?", "hard"),
    q("hr", "general", "Why do you want this internship?", "easy"),
    q("hr", "general", "Tell me about a time you worked in a team.", "easy"),
]
TOPICS = [
    {"topic": "Linear Algebra", "reason": "skill_gap", "why": "Required by the job and missing in the profile."},
    {"topic": "Docker", "reason": "skill_gap", "why": "Preferred by the job and missing in the profile."},
    {"topic": "PyTorch", "reason": "job_requirement", "why": "Core library of the role."},
    {"topic": "Sentiment Classifier", "reason": "project", "why": "Be ready to explain this project end to end."},
]


def payload(questions=None, topics=None):
    return json.dumps({"job_id": "JOB-X", "questions": questions or QUESTIONS,
                       "revise_topics": topics or TOPICS,
                       "strategy": "Revise the gaps first, then rehearse one project story and HR answers."})


GOOD = payload()
bad_q = list(QUESTIONS)
bad_q[2] = q("technical", "Kubernetes", "How does a pod differ from a container?", "hard")
INVENTED = payload(questions=bad_q)
BROKEN = "this is not json"


def run(name, replies, calls, attempts=None, first_kw=None, error=False, retry_kw=None):
    prompts = []

    def fake(prompt, system=None, json_mode=False, temperature=0.0):
        prompts.append(prompt)
        return replies[min(len(prompts) - 1, len(replies) - 1)]

    agent.ask_llm = fake
    try:
        result, failed = agent.prepare_interview(profile, job), False
    except agent.InterviewPrepError:
        result, failed = None, True

    ok = failed == error and len(prompts) == calls
    if result is not None:
        ok = ok and result.attempts == attempts
        if first_kw is None:
            ok = ok and result.first_attempt_problems == []
        else:
            ok = ok and any(first_kw in p for p in result.first_attempt_problems)
    if retry_kw is not None:
        ok = ok and len(prompts) > 1 and retry_kw in prompts[1]
    print(f"{'OK  ' if ok else 'FAIL'} {name}: llm_calls={len(prompts)}"
          + (f" attempts={result.attempts}" if result else " (raised InterviewPrepError)" if failed else ""))
    return prompts


prompts = run("valid on first try", [GOOD], calls=1, attempts=1)
p0 = prompts[0]
checks = {
    "prompt lists the allowed technical skills": '"Linear Algebra"' in p0 and '"Docker"' in p0,
    "prompt lists the student's project titles": '"Sentiment Classifier"' in p0,
    "prompt states the technical count": "technical: exactly 3 question(s)" in p0,
    "prompt contains the missing required skill": 'MISSING REQUIRED SKILLS: ["Linear Algebra"]' in p0,
    "prompt asks for job_requirement and project topics": 'at least one topic with reason "job_requirement"' in p0,
}
for name, ok in checks.items():
    print(f"{'OK  ' if ok else 'FAIL'} {name}")

run("invented based_on, then valid", [INVENTED, GOOD], calls=2, attempts=2,
    first_kw="not allowed", retry_kw="not allowed")
run("broken JSON, then valid", [BROKEN, GOOD], calls=2, attempts=2,
    first_kw="not valid JSON", retry_kw="not valid JSON")
run("always invalid -> error after 3 tries", [INVENTED], calls=3, error=True, retry_kw="not allowed")
