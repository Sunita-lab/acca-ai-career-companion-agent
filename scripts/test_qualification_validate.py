from src.profile.schema import (CandidateProfile, Education, Experience, Project, Skills)
from src.skill_gap.extras import experience_check
from src.skill_gap.qualification import (QualificationCheck, RequirementCheck,
                                         validate_qualification_check)

profile = CandidateProfile(
    name="Test Student",
    education=[Education(degree="B.Tech CSE", institution="Test University", year="2027")],
    skills=Skills(technical=["Python", "SQL"]),
    projects=[Project(title="Sales Dashboard", description="Built a dashboard for monthly sales",
                      technologies=["Tableau"])],
)
job = {"job_id": "JOB-X", "education_required": "B.Tech CS/IT or related",
       "qualifications": ["Familiarity with relational databases.", "Strong analytical mindset."]}

EDU = "B.Tech CS/IT or related"
Q1 = "Familiarity with relational databases."
Q2 = "Strong analytical mindset."


def chk(req, kind, verdict, evidence=None):
    return RequirementCheck(requirement=req, kind=kind, verdict=verdict, evidence=evidence,
                            note="Short explanation of the verdict.")


def result(checks, job_id="JOB-X"):
    return QualificationCheck(job_id=job_id, checks=checks)


good = [chk(EDU, "education", "met", "B.Tech CSE"),
        chk(Q1, "qualification", "met", "SQL"),
        chk(Q2, "qualification", "not_shown")]

# (name, result, expected number of problems, keyword expected in the problems)
cases = [
    ("valid output", result(good), 0, None),
    ("case and punctuation differences", result([
        chk(EDU.lower(), "education", "met", "b.tech cse"),
        chk("familiarity with relational databases", "qualification", "partly_shown", "sql"),
        chk(Q2, "qualification", "not_shown")]), 0, None),
    ("invented requirement", result(good + [chk("Knows Kubernetes well", "qualification", "not_shown")]),
     1, "not a requirement"),
    ("requirement not covered", result(good[:2]), 1, "not covered"),
    ("evidence not in profile", result([
        chk(EDU, "education", "met", "B.Tech CSE"),
        chk(Q1, "qualification", "met", "Completed an Oracle SQL course"),
        chk(Q2, "qualification", "not_shown")]), 1, "not text from the profile"),
    ("met without evidence", result([
        chk(EDU, "education", "met"),
        chk(Q1, "qualification", "met", "SQL"),
        chk(Q2, "qualification", "not_shown")]), 1, "needs evidence"),
    ("not_shown with evidence", result([
        chk(EDU, "education", "met", "B.Tech CSE"),
        chk(Q1, "qualification", "met", "SQL"),
        chk(Q2, "qualification", "not_shown", "Python")]), 1, "must be empty"),
    ("wrong kind", result([
        chk(EDU, "qualification", "met", "B.Tech CSE"),
        chk(Q1, "qualification", "met", "SQL"),
        chk(Q2, "qualification", "not_shown")]), 1, "kind must be"),
    ("duplicate requirement", result(good + [chk(EDU, "education", "met", "B.Tech CSE")]),
     1, "more than once"),
    ("wrong job_id", result(good, job_id="JOB-Y"), 1, "job_id"),
]

print("--- qualification validator")
for name, r, n_expected, keyword in cases:
    problems = validate_qualification_check(r, job, profile)
    ok = len(problems) == n_expected and (keyword is None or any(keyword in p for p in problems))
    print(f"{'OK  ' if ok else 'FAIL'} {name}: {len(problems)} problem(s)")
    for p in problems:
        print("      -", p)

print("\n--- experience_check branches (fake jobs, real data never reaches these)")
no_exp = profile
with_exp = profile.model_copy(update={"experience": [Experience(role="Intern", organization="Org X")]})
exp_cases = [
    ("1-2 years, no experience entries", no_exp, "1-2 years", "gap"),
    ("1-2 years, has an entry", with_exp, "1-2 years", "needs_review"),
    ("Fresher", no_exp, "Fresher", "no_requirement"),
    ("text without a number", no_exp, "Experienced candidates", "unknown_requirement"),
]
for name, prof, text, expected in exp_cases:
    got = experience_check(prof, {"experience_required": text}).status
    print(f"{'OK  ' if got == expected else 'FAIL'} {name}: expected={expected} got={got}")