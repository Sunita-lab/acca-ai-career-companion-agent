"""Code-level checks for LLM skill gap output, using the rule-based baseline as truth."""
from src.skill_gap.baseline import BaselineGap
from src.skill_gap.normalize import strict_key
from src.skill_gap.schema import GapAnalysis


def validate_gap_analysis(analysis: GapAnalysis, baseline: BaselineGap) -> list[str]:
    """Return a list of violations (empty list = valid)."""
    problems: list[str] = []

    if analysis.job_id != baseline.job_id:
        problems.append(f"job_id must be {baseline.job_id}, got {analysis.job_id}")

    expected: dict[str, str] = {strict_key(s): "required" for s in baseline.missing_required}
    for s in baseline.missing_preferred:
        expected.setdefault(strict_key(s), "preferred")

    seen: set[str] = set()
    for g in analysis.gaps:
        k = strict_key(g.skill)
        if k in seen:
            problems.append(f"'{g.skill}' is listed more than once")
        seen.add(k)
        if k not in expected:
            problems.append(
                f"'{g.skill}' is not a gap for this job; use only skills from the missing lists"
            )
        elif g.importance != expected[k]:
            problems.append(f"'{g.skill}' importance must be '{expected[k]}', got '{g.importance}'")

    for s in baseline.missing_required + baseline.missing_preferred:
        if strict_key(s) not in seen:
            problems.append(f"missing skill '{s}' is not covered in gaps")

    n = len(analysis.gaps)
    if sorted(g.priority for g in analysis.gaps) != list(range(1, n + 1)):
        problems.append(f"priorities must be exactly 1..{n}, each used once")

    req_p = [g.priority for g in analysis.gaps if g.importance == "required"]
    pref_p = [g.priority for g in analysis.gaps if g.importance == "preferred"]
    if req_p and pref_p and max(req_p) > min(pref_p):
        problems.append("all required gaps must have a better (lower) priority than preferred gaps")

    return problems