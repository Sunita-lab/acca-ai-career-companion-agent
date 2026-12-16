"""Parse the synthetic resumes 06 to 10 into profiles for the held-out set of scripts/eval_lenient_fix.py.

Run: python -m scripts.build_heldout_profiles        (5 Gemini calls, about 2 minutes)

Writes data/eval/heldout_profiles.json ({"resume_06": {...profile...}, ...}). Resume-safe: resumes that are
already in the file are skipped. The held-out set is used only to look at a rule that was designed on the 5
frozen profiles; profiles whose name equals a frozen profile are left out by eval_lenient_fix.py.
"""
import json
import time
from pathlib import Path

from src.llm import LLMError
from src.resume_parser.extract_text import extract_text_from_pdf
from src.resume_parser.parse_resume import parse_resume

OUT_PATH = Path("data/eval/heldout_profiles.json")
RESUMES = [f"resume_{n:02d}" for n in range(6, 11)]
PACE_SECONDS = 15


def main() -> None:
    done = json.loads(OUT_PATH.read_text(encoding="utf-8")) if OUT_PATH.exists() else {}
    for name in RESUMES:
        if name in done:
            print(f"{name}: already parsed, skipping")
            continue
        print(f"{name}: parsing ...", flush=True)
        try:
            text = extract_text_from_pdf(Path("data/resumes") / f"{name}.pdf")
            done[name] = parse_resume(text).model_dump()
        except LLMError as e:
            print(f"  AI error ({e.category}); stopping. Rerun the same command later to resume.")
            break
        except Exception as e:  # noqa: BLE001
            print(f"  failed: {type(e).__name__}: {str(e)[:200]}")
            continue
        OUT_PATH.write_text(json.dumps(done, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"  ok: {done[name]['name']}, {len(done[name]['skills']['technical'])} technical skills")
        time.sleep(PACE_SECONDS)
    print(f"\nSaved {len(done)} profiles in {OUT_PATH}")


if __name__ == "__main__":
    main()