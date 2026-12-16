"""Skill-name matching used by the Skill Gap baseline.

Same idea as scripts/eval_skills.py (kept untouched so the M2 numbers stay
reproducible), plus one fix: C, C++ and C# no longer collapse into one key.
Milestone 4 changed has_skill (see the comment above it); same_skill is unchanged.
"""
import re

_SPECIAL = (("c++", "cpp"), ("c#", "csharp"))


def _prep(s: str) -> str:
    s = re.sub(r"\(.*?\)", " ", s.lower())
    for old, new in _SPECIAL:
        s = s.replace(old, new)
    return s


def strict_key(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", _prep(s))


def tokens(s: str) -> frozenset:
    return frozenset(re.findall(r"[a-z0-9]+", _prep(s)))


def same_skill(a: str, b: str, lenient: bool = True) -> bool:
    ka = strict_key(a)
    if ka and ka == strict_key(b):
        return True
    if not lenient:
        return False
    ta, tb = tokens(a), tokens(b)
    return bool(ta) and bool(tb) and (ta <= tb or tb <= ta)


# Milestone 4: has_skill(job_skill, student_skills) is no longer symmetric. The old rule ("all words of one name
# are inside the other, in either direction") counted a student with "PyTorch" as having "PyTorch Geometric".
# Now the words of the JOB skill must be inside one student skill, with these exceptions that were found by
# reading the changed decisions of 5 profiles x 171 postings (scripts/eval_lenient_fix.py):
#   - level and filler words (basic, basics, fundamentals, knowledge, microsoft) and "js" are ignored,
#   - "X or Y": one alternative is enough,
#   - "A/B", "A and B", "A & B": every part must be covered, each by any student skill.
# Known mistakes of this rule: "Python Scripting" is not covered by "Python", and "C/C++" (usually "either")
# is not covered by "C++". same_skill keeps the old symmetric rule (used by the M2 evaluation and its tests).
_QUALIFIERS = frozenset({"js", "basic", "basics", "fundamentals", "knowledge", "microsoft"})


def _words(skill: str) -> frozenset:
    return tokens(skill) - _QUALIFIERS


def _job_words_inside(skill: str, pool: list[str]) -> bool:
    words = _words(skill)
    return bool(words) and any(strict_key(skill) == strict_key(s) or words <= _words(s) for s in pool)


def has_skill(skill: str, pool: list[str], lenient: bool = True) -> bool:
    """Does the student (pool) have this JOB skill? The first argument is always the job skill."""
    if not lenient:
        return any(same_skill(skill, s, False) for s in pool)
    if _job_words_inside(skill, pool):
        return True
    alternatives = re.split(r"\s+or\s+", skill, flags=re.IGNORECASE)
    for alt in alternatives:
        parts = [p.strip() for p in re.split(r"\s*/\s*|\s+and\s+|\s*&\s*", alt, flags=re.IGNORECASE) if p.strip()]
        if (len(parts) > 1 or len(alternatives) > 1) and all(_job_words_inside(p, pool) for p in parts):
            return True
    return False