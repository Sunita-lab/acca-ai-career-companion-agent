"""Skill-name matching used by the Skill Gap baseline.

Same idea as scripts/eval_skills.py (kept untouched so the M2 numbers stay
reproducible), plus one fix: C, C++ and C# no longer collapse into one key.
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


def has_skill(skill: str, pool: list[str], lenient: bool = True) -> bool:
    return any(same_skill(skill, s, lenient) for s in pool)