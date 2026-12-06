import json

import src.resume.agent as agent
from src.profile.schema import CandidateProfile, Education, Experience, Project, Skills
from src.resume.render import render_resume
from src.resume.schema import TailoredApplication

profile = CandidateProfile(
    name="Test Student", email="test@example.com",
    education=[Education(degree="B.Tech CSE", institution="Test University", year="2027")],
    skills=Skills(technical=["Python", "SQL"]),
    projects=[Project(title="Sentiment Classifier", technologies=["Python", "PyTorch", "NLP"]),
              Project(title="Image Classifier", technologies=["Python", "OpenCV"])],
)
job = {
    "job_id": "JOB-X", "title": "Machine Learning Intern", "company": "Acme Labs", "domain": "ML/AI",
    "description": "Train and deploy small models.",
    "responsibilities": ["Train and evaluate models."],
    "required_skills": ["Python", "PyTorch", "Linear Algebra"], "preferred_skills": ["Docker"],
}

FILLER = ("I take feedback seriously and I keep improving my work every week, because I like "
          "to understand why a result looks the way it does before I move on to the next task. ")
LETTER = ("Dear Hiring Team at Acme Labs, I am writing to apply for the Machine Learning Intern role. "
          "During my B.Tech CSE studies at Test University I built a Sentiment Classifier using Python, "
          "PyTorch and NLP, and the work taught me how to prepare data, train a model and check its "
          "results carefully. I enjoy turning a small idea into a working system and I learn quickly "
          "when I meet something new. I would value the chance to contribute to your team and to learn "
          "from experienced engineers through real project work. " + FILLER * 2 + "Sincerely, Test Student")


def payload(**over):
    d = {
        "job_id": "JOB-X",
        "summary": "B.Tech CSE student with hands-on Python and PyTorch experience from a Sentiment Classifier project.",
        "skills": ["Python", "PyTorch", "NLP", "SQL", "OpenCV"],
        "projects": [
            {"title": "Sentiment Classifier", "bullets": ["Built a Sentiment Classifier using Python, PyTorch and NLP."]},
            {"title": "Image Classifier", "bullets": ["Developed an Image Classifier in Python with OpenCV."]}],
        "section_order": ["summary", "skills", "projects", "education"],
        "keywords_used": ["Python", "PyTorch"],
        "cover_letter": LETTER,
        "letter_projects": ["Sentiment Classifier"],
    }
    d.update(over)
    return json.dumps(d)


GOOD = payload()
INVENTED = payload(skills=["Python", "PyTorch", "NLP", "SQL", "OpenCV", "Kubernetes"])
BROKEN = "this is not json"


def run(name, replies, calls, attempts=None, first_kw=None, error=False, retry_kw=None):
    prompts = []

    def fake(prompt, system=None, json_mode=False, temperature=0.0):
        prompts.append(prompt)
        return replies[min(len(prompts) - 1, len(replies) - 1)]

    agent.ask_llm = fake
    try:
        result, failed = agent.tailor_application(profile, job), False
    except agent.ApplicationError:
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
          + (f" attempts={result.attempts}" if result else " (raised ApplicationError)" if failed else ""))
    return prompts, result


prompts, result = run("valid on first try", [GOOD], calls=1, attempts=1)
p0 = prompts[0]
checks = {
    "prompt lists skills the student has": 'JOB SKILLS THE STUDENT HAS: ["Python", "PyTorch"]' in p0,
    "prompt lists skills the student lacks": '["Linear Algebra", "Docker"]' in p0,
    "prompt contains the company name": "Dear Hiring Team at Acme Labs," in p0,
    "prompt lists the sections": '["education", "projects", "skills", "summary"]' in p0,
}
for name, ok in checks.items():
    print(f"{'OK  ' if ok else 'FAIL'} {name}")

run("skill not in profile, then valid", [INVENTED, GOOD], calls=2, attempts=2,
    first_kw="not in the student's profile", retry_kw="not in the student's profile")
run("broken JSON, then valid", [BROKEN, GOOD], calls=2, attempts=2,
    first_kw="not valid JSON", retry_kw="not valid JSON")
run("always invalid -> error after 3 tries", [INVENTED], calls=3, error=True,
    retry_kw="not in the student's profile")

print("\n--- render_resume")
text = render_resume(profile, TailoredApplication(**json.loads(GOOD)))
print(text)
rich = profile.model_copy(update={
    "experience": [Experience(role="Intern", organization="Org X", duration="2 months")],
    "certifications": ["AWS Cloud Practitioner"]})
order = ["education", "experience", "certifications", "summary", "skills", "projects"]
text2 = render_resume(rich, TailoredApplication(**json.loads(payload(section_order=order))))
checks2 = {
    "contact line is copied from the profile": "test@example.com" in text,
    "education is copied from the profile": "B.Tech CSE, Test University (2027)" in text,
    "sections follow section_order": text.index("SUMMARY") < text.index("SKILLS") < text.index("PROJECTS") < text.index("EDUCATION"),
    "experience is copied from the profile": "Intern, Org X (2 months)" in text2,
    "certification is copied from the profile": "AWS Cloud Practitioner" in text2,
    "a different order is respected": text2.index("EDUCATION") < text2.index("SUMMARY"),
}
for name, ok in checks2.items():
    print(f"{'OK  ' if ok else 'FAIL'} {name}")