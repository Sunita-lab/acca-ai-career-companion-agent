"""Offline test: the job title in the cover letter must not count as a skill claim.

Run: python -m scripts.test_resume_title_fix
Found after a real failure: student 7 on JOB-001 ("Junior Computer Vision Intern") and
JOB-002 ("NLP Research Intern") failed validation 3 times because the cover letter named
the position. No LLM call.
"""
from src.profile.schema import CandidateProfile
from src.resume.schema import TailoredApplication
from src.resume.validate import validate_application

results = []


def check(name, condition):
    results.append((name, bool(condition)))
    print(("PASS" if condition else "FAIL"), "-", name)


PROFILE = CandidateProfile.model_validate({
    "name": "Test Student", "email": "t@example.com", "phone": "0",
    "education": [{"degree": "B.Tech CSE", "institution": "Test University", "year": "2026", "score": "8.0"}],
    "skills": {"technical": ["Python", "Flask"], "soft": []},
    "projects": [{"title": "Sales Dashboard", "description": "Dashboard for sales data.",
                  "technologies": ["Python", "Flask"]}],
    "experience": [], "certifications": [],
})
JOB = {"job_id": "JOB-X", "title": "NLP Research Intern", "company": "LexiCore AI",
       "required_skills": ["Python", "NLP"], "preferred_skills": []}


def letter(body: str) -> str:
    filler = " ".join(["I enjoy building practical software and learning new tools every week."] * 12)
    return f"Dear Hiring Team at LexiCore AI, {body} My Sales Dashboard project shows my work. {filler} Sincerely, Test Student"


def make(cover: str, summary: str = "B.Tech CSE student with Python and Flask skills.") -> TailoredApplication:
    return TailoredApplication(
        job_id="JOB-X", summary=summary, skills=["Python", "Flask"],
        projects=[{"title": "Sales Dashboard", "bullets": ["Built a Flask dashboard in Python for sales data."]}],
        section_order=["summary", "skills", "projects", "education"],
        keywords_used=["Python"], cover_letter=cover, letter_projects=["Sales Dashboard"])


def nlp_problems(app):
    return [p for p in validate_application(app, PROFILE, JOB) if "mentions 'NLP'" in p]


check("naming the position by its exact title is not a skill claim",
      nlp_problems(make(letter("I am applying for the NLP Research Intern position."))) == [])
check("title in another letter case is also accepted",
      nlp_problems(make(letter("I am applying for the nlp research intern position."))) == [])
check("claiming the skill elsewhere is still flagged",
      len(nlp_problems(make(letter("I am applying for the NLP Research Intern position. I love NLP.")))) == 1)
check("claiming the skill in the summary is still flagged",
      len(nlp_problems(make(letter("I am applying for the position."),
                            summary="Student with Python, Flask and NLP skills."))) == 1)
check("words of the title used loosely are still flagged",
      len(nlp_problems(make(letter("I am applying for the research intern role in NLP.")))) == 1)
check("a full valid letter naming the title gives no problems at all",
      validate_application(make(letter("I am applying for the NLP Research Intern position.")),
                           PROFILE, JOB) == [])

passed = sum(ok for _, ok in results)
print(f"\n{passed}/{len(results)} passed")