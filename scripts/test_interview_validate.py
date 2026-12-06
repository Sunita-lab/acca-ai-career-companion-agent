from src.interview.schema import InterviewPrep, InterviewQuestion, RevisionTopic
from src.interview.validate import expected_counts, validate_interview_prep
from src.profile.schema import CandidateProfile, Education, Project, Skills
from src.skill_gap.baseline import BaselineGap

profile = CandidateProfile(
    name="Test Student",
    education=[Education(degree="B.Tech CSE", institution="Test University", year="2027")],
    skills=Skills(technical=["Python", "SQL"]),
    projects=[Project(title="Sentiment Classifier", technologies=["Python", "PyTorch"]),
              Project(title="Image Classifier", technologies=["Python", "OpenCV"])],
)
job = {
    "job_id": "JOB-X", "title": "ML Intern",
    "responsibilities": ["Train and evaluate models.", "Deploy models as services."],
    "required_skills": ["Python", "PyTorch", "Linear Algebra"],
    "preferred_skills": ["Docker"],
}
baseline = BaselineGap(
    job_id="JOB-X", title="ML Intern",
    matched_required=["Python", "PyTorch"], missing_required=["Linear Algebra"],
    matched_preferred=[], missing_preferred=["Docker"],
    required_coverage=0.67, preferred_coverage=0.0)


def q(qtype, based_on, text, diff="medium"):
    return InterviewQuestion(type=qtype, question=text, difficulty=diff, based_on=based_on,
                             prep_tip="Revise the basics and prepare one short example.")


def build():
    return [
        q("technical", "Python", "How do Python generators differ from lists?", "easy"),
        q("technical", "PyTorch", "What does loss.backward() do in PyTorch?"),
        q("technical", "Docker", "What is the difference between an image and a container?", "hard"),
        q("resume_based", "B.Tech CSE", "How did your B.Tech CSE courses prepare you for ML work?", "easy"),
        q("resume_based", "SQL", "Describe a query you wrote that used a join."),
        q("project_based", "Sentiment Classifier", "How did you evaluate the Sentiment Classifier?"),
        q("project_based", "Image Classifier", "How did you avoid overfitting in the Image Classifier?", "hard"),
        q("role_specific", "Train and evaluate models.", "How would you choose a validation split for a small dataset?"),
        q("role_specific", "Deploy models as services.", "What would you check before putting a model behind an API?"),
        q("hr", "general", "Why do you want this internship?", "easy"),
        q("hr", "general", "Tell me about a time you worked in a team.", "easy"),
    ]


TOPICS = [
    RevisionTopic(topic="Linear Algebra", reason="skill_gap", why="Required by the job and missing in the profile."),
    RevisionTopic(topic="Docker", reason="skill_gap", why="Preferred by the job and missing in the profile."),
    RevisionTopic(topic="PyTorch", reason="job_requirement", why="Core library of the role."),
    RevisionTopic(topic="Sentiment Classifier", reason="project", why="Be ready to explain this project end to end."),
]
STRATEGY = "Revise the gaps first, then rehearse one project story and a few HR answers."


def prep(questions=None, topics=None, job_id="JOB-X"):
    return InterviewPrep(job_id=job_id, questions=questions if questions is not None else build(),
                         revise_topics=topics if topics is not None else TOPICS, strategy=STRATEGY)


def replace(i, new):
    qs = build()
    qs[i] = new
    return qs


# (name, prep, expected number of problems, keyword expected in the problems)
cases = [
    ("valid output", prep(), 0, None),
    ("skill spelled differently", prep(replace(0, q("technical", "python", "How do Python generators differ from lists?", "easy"))), 0, None),
    ("missing question type", prep(build()[:-1]), 1, "'hr'"),
    ("extra technical question", prep(build() + [q("technical", "Linear Algebra", "What is an eigenvector used for?")]), 1, "'technical'"),
    ("invented skill in based_on", prep(replace(2, q("technical", "Kubernetes", "How does a pod differ from a container?", "hard"))), 1, "not allowed"),
    ("project not in profile", prep(replace(5, q("project_based", "Chat Bot", "How did you build the Chat Bot?"))), 1, "not allowed"),
    ("hr not general", prep(replace(9, q("hr", "Python", "Why do you like Python so much?", "easy"))), 1, "not allowed"),
    ("duplicate question", prep(replace(10, q("hr", "general", "Why do you want this internship?", "easy"))), 1, "duplicate"),
    ("same based_on twice (technical)", prep(replace(1, q("technical", "Python", "How would you profile slow Python code?"))), 1, "different based_on"),
    ("single difficulty", prep([q(x.type, x.based_on, x.question, "medium") for x in build()]), 1, "difficulty"),
    ("topic not allowed", prep(topics=TOPICS[:2] + [RevisionTopic(topic="Kubernetes", reason="job_requirement", why="Sounds useful for the role.")] + TOPICS[3:]), 1, "not allowed"),
    ("missing required not a topic", prep(topics=[
        RevisionTopic(topic="Docker", reason="skill_gap", why="Preferred by the job and missing."),
        RevisionTopic(topic="PyTorch", reason="job_requirement", why="Core library of the role."),
        RevisionTopic(topic="Python", reason="job_requirement", why="Main language of the role."),
        TOPICS[3]]), 1, "must be a revise topic"),
    ("too few topics", prep(topics=TOPICS[:2]), 3, "revise_topics must have"),
    ("no job_requirement topic", prep(topics=[TOPICS[0], TOPICS[1], TOPICS[3]]), 1, "'job_requirement'"),
    ("no project topic", prep(topics=TOPICS[:3]), 1, "reason 'project'"),
    ("wrong job_id", prep(job_id="JOB-Y"), 1, "job_id"),
]

print("--- interview validator")
for name, p, n_expected, keyword in cases:
    problems = validate_interview_prep(p, profile, job, baseline)
    ok = len(problems) == n_expected and (keyword is None or any(keyword in x for x in problems))
    print(f"{'OK  ' if ok else 'FAIL'} {name}: {len(problems)} problem(s)")
    for x in problems:
        print("      -", x)

print("\n--- expected_counts edge cases")
no_projects = profile.model_copy(update={"projects": []})
few_skills = {**job, "required_skills": ["Python"], "preferred_skills": [], "responsibilities": ["Train and evaluate models."]}
edge = [
    ("normal", profile, job, {"technical": 3, "resume_based": 2, "project_based": 2, "role_specific": 2, "hr": 2}),
    ("no projects", no_projects, job, {"technical": 3, "resume_based": 2, "project_based": 0, "role_specific": 2, "hr": 2}),
    ("job with 1 skill and 1 responsibility", profile, few_skills, {"technical": 1, "resume_based": 2, "project_based": 2, "role_specific": 1, "hr": 2}),
]
for name, pr, jb, expected in edge:
    got = expected_counts(pr, jb)
    print(f"{'OK  ' if got == expected else 'FAIL'} {name}: {got}")
