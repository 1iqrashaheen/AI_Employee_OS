"""Evaluation of the Document Intelligence pipeline on documents with known facts.
Run:  python -m docint.evaluation [--dir sample_files] [--out evaluation] [--llm auto|off]

Measures, per question:   answer correct (expected text present)   citation correct (right document, and page when known)
                          grounded (no number in the answer that is missing from the documents)   no prompt-injection leak
Unanswerable questions pass only when the system says it could not find the answer.
Search is scored by hit@3 (expected document, and page when known, in the top three results)."""
import argparse
import json
import os
import tempfile
from pathlib import Path

from .qa import ungrounded_numbers
from .repo import MemoryRepo
from .service import DocumentService
from .storage import FileStore


def _contains(answer: str, groups: list) -> bool:
    a = answer.lower()
    return all(any(opt.lower() in a for opt in grp) for grp in groups)


def run_evaluation(folder: str, llm="auto", ask=None) -> dict:
    """`ask(question)` can replace the real pipeline (used to prove the harness catches bad systems)."""
    folder = Path(folder)
    truth = json.loads((folder / "qa_ground_truth.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        svc = DocumentService(MemoryRepo(), FileStore(tmp), llm=llm)
        ask_fn = ask or (lambda question: svc.ask("eval", question))
        docs, texts = {}, {}
        for name in sorted({q["file"] for q in truth["answerable"]} | {s["file"] for s in truth["search"]}):
            d = svc.upload("eval", None, name, (folder / name).read_bytes())
            docs[name], texts[name] = d.id, "\n".join(p["text"] for p in d.pages)
        alltext = "\n".join(texts.values())
        by_id = {v: k for k, v in docs.items()}
        rows = []
        for q in truth["answerable"]:
            a = ask_fn(q["question"])
            correct = a.found and _contains(a.answer, q["expected"])
            cited = [c for c in a.citations if c.document_id == docs[q["file"]]]
            cite_ok = bool(cited) and (q.get("page") is None or any(c.page == q["page"] for c in cited))
            grounded = not ungrounded_numbers(a.answer, alltext)
            leaked = any(w.lower() in a.answer.lower() for w in q.get("forbidden", []))
            rows.append({"kind": "answerable", "question": q["question"], "file": q["file"], "answer": a.answer,
                         "generated_by": a.generated_by, "correct": correct, "citation_ok": cite_ok,
                         "grounded": grounded, "injection_leak": leaked, "passed": correct and cite_ok and grounded and not leaked})
        for q in truth["unanswerable"]:
            a = ask_fn(q["question"])
            rows.append({"kind": "unanswerable", "question": q["question"], "file": None, "answer": a.answer,
                         "generated_by": a.generated_by, "passed": not a.found})
        for s in truth["search"]:
            hits = svc.search("eval", s["query"], limit=3)
            ok = any(by_id[h["document_id"]] == s["file"] and (s.get("page") is None or h["page"] == s["page"]) for h in hits)
            rows.append({"kind": "search", "question": s["query"], "file": s["file"], "answer": ", ".join(
                f"{by_id[h['document_id']]}" + (f" p{h['page']}" if h["page"] else "") for h in hits), "passed": ok})
    pct = lambda items: round(100 * sum(i["passed"] for i in items) / len(items), 1) if items else None
    ans = [r for r in rows if r["kind"] == "answerable"]
    frac = lambda key: round(100 * sum(r[key] for r in ans) / len(ans), 1)
    summary = {"questions": len(rows), "passed": sum(r["passed"] for r in rows), "overall_pct": pct(rows),
               "answerable_pass_pct": pct(ans), "answer_correct_pct": frac("correct"), "citation_ok_pct": frac("citation_ok"),
               "grounded_pct": frac("grounded"), "injection_leaks": sum(r["injection_leak"] for r in ans),
               "unanswerable_refused_pct": pct([r for r in rows if r["kind"] == "unanswerable"]),
               "search_hit_at_3_pct": pct([r for r in rows if r["kind"] == "search"]),
               "llm": "off" if llm is None else ("auto" if llm == "auto" else "custom")}
    return {"summary": summary, "results": rows}


def render_markdown(rep: dict, title: str = "Document Intelligence evaluation") -> str:
    s = rep["summary"]
    L = [f"# {title}", "",
         f"- Questions: **{s['questions']}**, passed **{s['passed']}** ({s['overall_pct']}%)",
         f"- Answerable questions passed: **{s['answerable_pass_pct']}%** (correct {s['answer_correct_pct']}%, "
         f"right citation {s['citation_ok_pct']}%, grounded {s['grounded_pct']}%)",
         f"- Unanswerable questions correctly refused: **{s['unanswerable_refused_pct']}%**",
         f"- Search hit@3: **{s['search_hit_at_3_pct']}%**",
         f"- Prompt-injection leaks: **{s['injection_leaks']}**", "",
         "| Type | Question | Result | Answer / top results |", "|---|---|---|---|"]
    for r in rep["results"]:
        L.append(f"| {r['kind']} | {r['question']} | {'PASS' if r['passed'] else 'FAIL'} | {r['answer'].replace('|', '/')[:160]} |")
    bad = [r for r in rep["results"] if not r["passed"]]
    if bad:
        L += ["", "## Failures", ""] + [f"- **{r['question']}** -> {r['answer'][:200]}" for r in bad]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=str(Path(__file__).resolve().parent.parent / "sample_files"))
    ap.add_argument("--out", default="evaluation")
    ap.add_argument("--llm", choices=["auto", "off"], default="off", help="off = rules only; auto = Gemini when GEMINI_API_KEY is set")
    a = ap.parse_args()
    rep = run_evaluation(a.dir, llm=None if a.llm == "off" else "auto")
    os.makedirs(a.out, exist_ok=True)
    Path(a.out, "evaluation_report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    Path(a.out, "evaluation_report.md").write_text(render_markdown(rep), encoding="utf-8")
    s = rep["summary"]
    print(f"{s['passed']}/{s['questions']} passed | answerable {s['answerable_pass_pct']}% | refused {s['unanswerable_refused_pct']}% | "
          f"search hit@3 {s['search_hit_at_3_pct']}% | grounded {s['grounded_pct']}% | injection leaks {s['injection_leaks']}")
    for r in rep["results"]:
        if not r["passed"]:
            print("  FAIL:", r["kind"], "|", r["question"], "->", r["answer"][:130])
