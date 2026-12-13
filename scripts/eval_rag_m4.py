"""RAG test (Milestone 4.2): retrieval relevance, query-to-posting similarity and irrelevant queries.

Run: python -m scripts.eval_rag_m4        (36 embedding calls, no AI text generation, about a minute)

FROZEN BEFORE THE FIRST RUN (queries: data/eval/rag_queries_m4.json)
Queries: 24 relevant (12 domains x a role-style and a skills-style query), 6 off-topic, 6 out-of-domain
internships. Retrieval: src.rag.search.search_jobs(query, k=5), best chunk per posting, score = cosine
similarity.
Metrics:
  1. Precision@5 per relevant query, strict (postings whose domain label equals the query's domain)
     and lenient (domain in the query's 'accept' list), averaged; hit@1 (lenient). Ground truth is the
     domain label of the posting: a proxy, because domains overlap.
  2. Top-1 similarity per query: summary (min, median, max) per group; AUC = probability that a random
     relevant query has a higher top-1 similarity than a random off-topic / out-of-domain query.
  3. Threshold experiment: "accept the results only if the top-1 similarity is at least t".
     t is chosen on the 'cal' queries only. Candidates are the midpoints between neighbouring observed
     top-1 values; the score of a candidate is its balanced accuracy (mean of the share of relevant
     queries accepted and the share of off-topic + out-of-domain queries rejected); t is the middle of
     all candidates that reach the best score. It is then applied unchanged to the 'test' queries.
     (This rule replaced a first version, "smallest observed value with the best score", before any real
     run: a test with synthetic scores showed that it sits on the weakest relevant calibration query.)
Limits: 36 queries written by the developer, one embedding model, synthetic postings; the domain
label is a proxy; a threshold chosen on 18 queries is only an estimate. Results: data/eval/rag_results_m4.json.
Resume-safe: saved after every query; failed queries are retried on the next run; metrics only when
all queries are complete.
"""
import json
import statistics
import time
from pathlib import Path

from src.matching.retrieve import load_jobs
from src.rag.search import search_jobs

QUERIES_PATH = Path("data/eval/rag_queries_m4.json")
OUT_PATH = Path("data/eval/rag_results_m4.json")
K = 5
PACE_SECONDS = 1


def load_results() -> dict:
    return json.loads(OUT_PATH.read_text(encoding="utf-8")) if OUT_PATH.exists() else {}


def save_results(results: dict) -> None:
    OUT_PATH.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")


def run_queries(queries, jobs, results) -> None:
    errors_in_a_row = 0
    for i, q in enumerate(queries, 1):
        if results.get(q["id"], {}).get("status") == "ok":
            continue
        print(f"[{i}/{len(queries)}] {q['id']} {q['text']!r}", flush=True)
        try:
            hits = search_jobs(q["text"], k=K)
            results[q["id"]] = {"status": "ok", "hits": [
                {"job_id": h["job_id"], "score": h["score"], "domain": jobs[h["job_id"]]["domain"]} for h in hits]}
            errors_in_a_row = 0
        except Exception as e:  # noqa: BLE001  (embedding quota, network ...)
            results[q["id"]] = {"status": "error", "error": f"{type(e).__name__}: {str(e)[:200]}"}
            print(f"    ERROR {results[q['id']]['error']}")
            errors_in_a_row += 1
        save_results(results)
        if errors_in_a_row >= 3:
            print("Three errors in a row; stopping. Rerun later to resume.")
            return
        time.sleep(PACE_SECONDS)


def top1(results, qid) -> float:
    hits = results[qid]["hits"]
    return hits[0]["score"] if hits else 0.0


def auc(pos: list[float], neg: list[float]) -> float:
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def choose_threshold(rel: list[float], irr: list[float]) -> tuple[float, float]:
    """Middle of the candidate thresholds (midpoints between neighbouring values) with the best balanced accuracy."""
    values = sorted(set(rel + irr))
    candidates = [values[0] - 0.01] + [(a + b) / 2 for a, b in zip(values, values[1:])] + [values[-1] + 0.01]
    scored = []
    for t in candidates:
        tpr = sum(s >= t for s in rel) / len(rel)
        tnr = sum(s < t for s in irr) / len(irr)
        scored.append((t, (tpr + tnr) / 2))
    best = max(b for _, b in scored)
    tied = [t for t, b in scored if abs(b - best) < 1e-12]
    return statistics.median(tied), best


def dist(values: list[float]) -> str:
    return f"min {min(values):.3f} | median {statistics.median(values):.3f} | max {max(values):.3f}"


def summarise(queries, results) -> None:
    incomplete = [q["id"] for q in queries if results.get(q["id"], {}).get("status") != "ok"]
    if incomplete:
        print(f"\nINCOMPLETE: {len(incomplete)} queries not finished: {incomplete}. Metrics NOT computed.")
        return
    rel = [q for q in queries if q["group"] == "relevant"]
    off = [q for q in queries if q["group"] == "off_topic"]
    ood = [q for q in queries if q["group"] == "out_of_domain"]

    def p_at_k(q, accept):
        hits = results[q["id"]]["hits"]
        return sum(h["domain"] in accept for h in hits) / len(hits) if hits else 0.0

    strict = [p_at_k(q, [q["domain"]]) for q in rel]
    lenient = [p_at_k(q, q["accept"]) for q in rel]
    hit1 = [results[q["id"]]["hits"][0]["domain"] in q["accept"] for q in rel]
    print(f"\n=== RAG results ({len(queries)} queries, k={K}) ===")
    print(f"Relevant queries ({len(rel)}): Precision@5 strict {sum(strict) / len(rel):.2f} | "
          f"lenient {sum(lenient) / len(rel):.2f} | hit@1 lenient {sum(hit1)}/{len(rel)}")
    for style in ("role", "skills"):
        idx = [i for i, q in enumerate(rel) if q["style"] == style]
        print(f"  {style:<7} queries: strict {sum(strict[i] for i in idx) / len(idx):.2f} | "
              f"lenient {sum(lenient[i] for i in idx) / len(idx):.2f}")
    print("  per domain (strict / lenient Precision@5, mean of its 2 queries):")
    for dom in dict.fromkeys(q["domain"] for q in rel):
        idx = [i for i, q in enumerate(rel) if q["domain"] == dom]
        print(f"    {dom:<26} {sum(strict[i] for i in idx) / len(idx):.2f} / {sum(lenient[i] for i in idx) / len(idx):.2f}")

    s_rel = [top1(results, q["id"]) for q in rel]
    s_off = [top1(results, q["id"]) for q in off]
    s_ood = [top1(results, q["id"]) for q in ood]
    print("\nTop-1 similarity (cosine):")
    print(f"  relevant      {dist(s_rel)}")
    print(f"  off-topic     {dist(s_off)}")
    print(f"  out-of-domain {dist(s_ood)}")
    print(f"  AUC relevant vs off-topic {auc(s_rel, s_off):.2f} | relevant vs out-of-domain {auc(s_rel, s_ood):.2f} "
          f"(1.00 = fully separable, 0.50 = no better than chance)")

    cal_rel = [top1(results, q["id"]) for q in rel if q["split"] == "cal"]
    cal_irr = [top1(results, q["id"]) for q in off + ood if q["split"] == "cal"]
    t, bal = choose_threshold(cal_rel, cal_irr)
    test = lambda grp: [top1(results, q["id"]) for q in grp if q["split"] == "test"]
    t_rel, t_off, t_ood = test(rel), test(off), test(ood)
    print(f"\nThreshold experiment: t = {t:.3f} chosen on {len(cal_rel)} relevant + {len(cal_irr)} irrelevant 'cal' "
          f"queries (balanced accuracy {bal:.2f} there)")
    print(f"  on the 'test' queries: relevant accepted {sum(s >= t for s in t_rel)}/{len(t_rel)} | "
          f"off-topic rejected {sum(s < t for s in t_off)}/{len(t_off)} | "
          f"out-of-domain rejected {sum(s < t for s in t_ood)}/{len(t_ood)}")
    print("  Without any threshold the system returns 5 postings for every query, "
          f"including all {len(off) + len(ood)} irrelevant ones.")
    for q in off + ood:
        h = results[q["id"]]["hits"][0]
        print(f"    {q['id']} {q['text'][:44]:<44} top-1 {h['score']:.3f} ({h['domain']})")
    print(f"\nSaved: {OUT_PATH}")


def main() -> None:
    queries = json.loads(QUERIES_PATH.read_text(encoding="utf-8"))["queries"]
    jobs = load_jobs()
    results = load_results()
    run_queries(queries, jobs, results)
    summarise(queries, results)


if __name__ == "__main__":
    main()