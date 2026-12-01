from src.skill_gap.baseline import BaselineGap
from src.skill_gap.schema import GapAnalysis, GapItem
from src.skill_gap.validate import validate_gap_analysis

baseline = BaselineGap(
    job_id="JOB-X", title="Test Intern",
    matched_required=["Python"], missing_required=["Linear Algebra"],
    matched_preferred=[], missing_preferred=["Docker", "CUDA"],
    required_coverage=0.5, preferred_coverage=0.0,
)


def item(skill, importance, priority):
    return GapItem(
        skill=skill, importance=importance, priority=priority,
        why_it_matters="Needed for the role's daily tasks.",
        learning_steps=["Read the basics", "Do 5 practice exercises"],
        project_idea="Build a small demo project using it.",
    )


def analysis(gaps, job_id="JOB-X"):
    return GapAnalysis(job_id=job_id, gaps=gaps, summary="Student needs three skills for this job.")


good = [item("Linear Algebra", "required", 1), item("Docker", "preferred", 2), item("CUDA", "preferred", 3)]

# (name, analysis, expected number of problems, keyword expected in the problems)
cases = [
    ("valid output", analysis(good), 0, None),
    ("same skills, different spelling", analysis(
        [item("linear algebra", "required", 1), item("DOCKER", "preferred", 2), item("cuda", "preferred", 3)]), 0, None),
    ("invented skill", analysis(good + [item("Kubernetes", "preferred", 4)]), 1, "not a gap"),
    ("required gap not covered", analysis([item("Docker", "preferred", 1), item("CUDA", "preferred", 2)]), 1, "not covered"),
    ("wrong importance", analysis(
        [item("Linear Algebra", "preferred", 1), item("Docker", "preferred", 2), item("CUDA", "preferred", 3)]), 1, "importance"),
    ("duplicate skill", analysis(good + [item("Docker", "preferred", 4)]), 1, "more than once"),
    ("bad priorities", analysis(
        [item("Linear Algebra", "required", 1), item("Docker", "preferred", 1), item("CUDA", "preferred", 3)]), 1, "priorities"),
    ("preferred before required", analysis(
        [item("Docker", "preferred", 1), item("Linear Algebra", "required", 2), item("CUDA", "preferred", 3)]), 1, "lower"),
    ("wrong job_id", analysis(good, job_id="JOB-Y"), 1, "job_id"),
]

for name, a, n_expected, keyword in cases:
    problems = validate_gap_analysis(a, baseline)
    ok = len(problems) == n_expected and (keyword is None or any(keyword in p for p in problems))
    print(f"{'OK  ' if ok else 'FAIL'} {name}: {len(problems)} problem(s)")
    for p in problems:
        print("      -", p)