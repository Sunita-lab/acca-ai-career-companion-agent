from src.profile.schema import CandidateProfile, Education, Project, Skills
from src.resume.schema import ResumeProject, TailoredApplication
from src.resume.validate import expected_sections, validate_application

profile = CandidateProfile(
    name="Test Student",
    education=[Education(degree="B.Tech CSE", institution="Test University", year="2027")],
    skills=Skills(technical=["Python", "SQL"]),
    projects=[Project(title="Sentiment Classifier", technologies=["Python", "PyTorch", "NLP"]),
              Project(title="Image Classifier", technologies=["Python", "OpenCV"])],
)
job = {
    "job_id": "JOB-X", "title": "Machine Learning Intern", "company": "Acme Labs",
    "required_skills": ["Python", "PyTorch", "Linear Algebra"], "preferred_skills": ["Docker"],
}

FILLER = ("I take feedback seriously and I keep improving my work every week, because I like "
          "to understand why a result looks the way it does before I move on to the next task. ")


def letter(extra=0, company="Acme Labs", name="Test Student", project="Sentiment Classifier", more=""):
    text = (f"Dear Hiring Team at {company}, I am writing to apply for the Machine Learning Intern role. "
            f"During my B.Tech CSE studies at Test University I built a {project} using Python, PyTorch "
            "and NLP, and the work taught me how to prepare data, train a model and check its results "
            "carefully. I enjoy turning a small idea into a working system and I learn quickly when I "
            "meet something new. I would value the chance to contribute to your team and to learn from "
            "experienced engineers through real project work. " + more)
    return text + FILLER * extra + f"Sincerely, {name}"


def app(**kw):
    base = dict(
        job_id="JOB-X",
        summary="B.Tech CSE student with hands-on Python and PyTorch experience from a Sentiment Classifier project.",
        skills=["Python", "PyTorch", "NLP", "SQL", "OpenCV"],
        projects=[ResumeProject(title="Sentiment Classifier", bullets=["Built a Sentiment Classifier using Python, PyTorch and NLP."]),
                  ResumeProject(title="Image Classifier", bullets=["Developed an Image Classifier in Python with OpenCV."])],
        section_order=["summary", "skills", "projects", "education"],
        keywords_used=["Python", "PyTorch"],
        cover_letter=letter(extra=2),
        letter_projects=["Sentiment Classifier"],
    )
    base.update(kw)
    return TailoredApplication(**base)


def proj(first_bullet, title="Sentiment Classifier"):
    return [ResumeProject(title=title, bullets=[first_bullet]),
            ResumeProject(title="Image Classifier", bullets=["Developed an Image Classifier in Python with OpenCV."])]


short_letter = ("Dear Hiring Team at Acme Labs, I built a Sentiment Classifier and I would like to join your "
                "team as an intern to learn and to contribute to real projects with careful, steady work. "
                "I enjoy studying how models behave on new data and I explain my results clearly to others. "
                "Please consider my application for this internship. Sincerely, Test Student")

# (name, application, expected number of problems, keyword expected in the problems)
cases = [
    ("valid output", app(), 0, None),
    ("skills spelled differently", app(skills=["python", "pytorch", "nlp", "sql", "opencv"]), 0, None),
    ("skill not in profile", app(skills=["Python", "PyTorch", "NLP", "SQL", "OpenCV", "Kubernetes"]), 1, "not in the student's profile"),
    ("job skills not first", app(skills=["NLP", "Python", "PyTorch", "SQL", "OpenCV"]), 1, "match the job first"),
    ("duplicate skill", app(skills=["Python", "PyTorch", "Python", "NLP", "SQL", "OpenCV"]), 1, "more than once"),
    ("project not in profile", app(projects=proj("Built a chatbot with Python.", title="Chat Bot")), 1, "not in the student's profile"),
    ("no projects", app(projects=[]), 1, "at least one project"),
    ("invented number", app(projects=proj("Built a Sentiment Classifier using Python and PyTorch, improving accuracy by 20%.")), 1, "numbers"),
    ("summary names a skill the student lacks", app(summary="B.Tech CSE student with hands-on Python and Docker experience from a Sentiment Classifier project."), 1, "'Docker'"),
    ("bullet names another project's technology", app(projects=proj("Built a Sentiment Classifier using Python and OpenCV.")), 1, "not a technology of that project"),
    ("keyword the student lacks", app(keywords_used=["Python", "PyTorch", "Docker"]), 1, "not in the student's profile"),
    ("keyword not a job skill", app(keywords_used=["Python", "PyTorch", "Excel"]), 1, "not a skill of this job"),
    ("too few keywords", app(keywords_used=["Python"]), 1, "at least 2"),
    ("wrong section order set", app(section_order=["summary", "skills", "projects", "education", "experience"]), 1, "section_order"),
    ("letter without company", app(cover_letter=letter(extra=2, company="your company")), 1, "name the company"),
    ("letter not signed", app(cover_letter=letter(extra=2, name="A. Student")), 1, "signed"),
    ("letter too short", app(cover_letter=short_letter), 1, "words"),
    ("letter project not in profile", app(letter_projects=["Chat Bot"]), 1, "not in the student's profile"),
    ("letter claims a missing skill", app(cover_letter=letter(extra=2, more="I am strong in Linear Algebra. ")), 1, "'Linear Algebra'"),
    ("wrong job_id", app(job_id="JOB-Y"), 1, "job_id"),
]

print("--- resume and cover letter validator")
for name, a, n_expected, keyword in cases:
    problems = validate_application(a, profile, job)
    ok = len(problems) == n_expected and (keyword is None or any(keyword in p for p in problems))
    print(f"{'OK  ' if ok else 'FAIL'} {name}: {len(problems)} problem(s)")
    for p in problems:
        print("      -", p)

print("\n--- expected_sections")
with_all = profile.model_copy(update={"certifications": ["AWS Cloud Practitioner"]})
no_proj = profile.model_copy(update={"projects": []})
for name, pr, exp in [("normal", profile, {"summary", "skills", "projects", "education"}),
                      ("with certification", with_all, {"summary", "skills", "projects", "education", "certifications"}),
                      ("no projects", no_proj, {"summary", "skills", "education"})]:
    got = expected_sections(pr)
    print(f"{'OK  ' if got == exp else 'FAIL'} {name}: {sorted(got)}")