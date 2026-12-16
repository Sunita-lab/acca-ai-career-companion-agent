"""Offline tests of the Milestone 4 rule normalize.has_skill(job_skill, student_skills) (no API calls).

Run: python -m scripts.test_has_skill_m4
Cases come from the decisions that scripts/eval_lenient_fix.py showed as changed. 'Known limitation' lines
document mistakes that the rule still makes; they are tests of the current behaviour, not of what is right.
"""
from src.skill_gap.normalize import has_skill, same_skill

results = []


def check(name, ok):
    results.append(bool(ok))
    print(f"{'OK  ' if ok else 'FAIL'} {name}")


print("--- the original bug: a more specific job skill")
check("PyTorch Geometric is NOT covered by PyTorch", not has_skill("PyTorch Geometric", ["PyTorch"]))
check("React Native is NOT covered by React", not has_skill("React Native", ["React"]))
check("CSS Modules is NOT covered by CSS", not has_skill("CSS Modules", ["CSS"]))
check("a more specific student skill covers the general job skill", has_skill("PyTorch", ["PyTorch Geometric"]))
check("same name is covered", has_skill("Python", ["python"]) and has_skill("scikit-learn", ["Scikit-Learn"]))

print("\n--- filler and level words")
check("React.js is covered by React, Node by Node.js", has_skill("React.js", ["React"]) and has_skill("Node", ["Node.js"]))
check("Basic Python / Python Basics / Python basics are covered by Python",
      all(has_skill(s, ["Python"]) for s in ("Basic Python", "Python Basics", "Python basics")))
check("Basic SQL, Docker basics, Basic Statistics are covered",
      has_skill("Basic SQL", ["SQL"]) and has_skill("Docker basics", ["Docker"]) and has_skill("Basic Statistics", ["Statistics"]))
check("Basic React knowledge is covered by React", has_skill("Basic React knowledge", ["React"]))
check("Microsoft Excel is covered by Excel", has_skill("Microsoft Excel", ["Excel"]))
check("Advanced Excel is NOT covered by Excel (advanced is not a filler word)", not has_skill("Advanced Excel", ["Excel"]))
check("a skill made only of filler words is never covered", not has_skill("Basics", ["Basics", "Python"]))

print("\n--- alternatives and compound names")
check("'Go or Python' is covered by Python", has_skill("Go or Python", ["Python"]))
check("'Java or Python' is covered by Java, and by Python", has_skill("Java or Python", ["Java"]) and has_skill("Java or Python", ["Python"]))
check("'Go or Rust' is not covered by Python", not has_skill("Go or Rust", ["Python"]))
check("'Adobe XD or Figma basics' is covered by Figma", has_skill("Adobe XD or Figma basics", ["Figma"]))
check("HTML5/CSS3 is covered when the student has both", has_skill("HTML5/CSS3", ["HTML5", "CSS3"]))
check("HTML/CSS is covered by HTML and CSS listed separately", has_skill("HTML/CSS", ["HTML", "CSS"]))
check("HTML/CSS is NOT covered by CSS alone", not has_skill("HTML/CSS", ["CSS"]))
check("HTML/CSS is covered by one skill that contains both words", has_skill("HTML/CSS", ["HTML/CSS"]))
check("UI/UX is covered by UI/UX Design", has_skill("UI/UX", ["UI/UX Design"]))

print("\n--- known limitations (current behaviour)")
check("Known limitation: Python Scripting is not covered by Python", not has_skill("Python Scripting", ["Python"]))
check("Known limitation: C/C++ is not covered by C++ alone", not has_skill("C/C++", ["C++"]))
check("C, C++ and C# are still different", not has_skill("C", ["C++"]) and not has_skill("C#", ["C"]) and has_skill("C++", ["C++"]))

print("\n--- other behaviour")
check("empty pool covers nothing", not has_skill("Python", []))
check("lenient=False means same name only", has_skill("Python", ["python"], False) and not has_skill("Basic Python", ["Python"], False))
check("same_skill keeps the old symmetric rule (used by the M2 evaluation)",
      same_skill("PyTorch", "PyTorch Geometric") and same_skill("PyTorch Geometric", "PyTorch"))
print(f"\n{sum(results)}/{len(results)} checks OK")