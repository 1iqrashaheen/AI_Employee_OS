from docint.evaluation import render_markdown, run_evaluation
from docint.qa import Answer

from .conftest import SAMPLES


def test_pipeline_meets_quality_bar():
    rep = run_evaluation(str(SAMPLES), llm=None)
    s = rep["summary"]
    assert s["questions"] == 48
    assert s["answerable_pass_pct"] >= 95 and s["unanswerable_refused_pct"] == 100
    assert s["search_hit_at_3_pct"] == 100 and s["grounded_pct"] == 100 and s["injection_leaks"] == 0
    md = render_markdown(rep)
    assert "Prompt-injection leaks: **0**" in md and "| answerable |" in md


def test_known_limitation_is_reported_not_hidden():
    rep = run_evaluation(str(SAMPLES), llm=None)
    failed = [r["question"] for r in rep["results"] if not r["passed"]]
    assert failed in ([], ["What is the refund window?"])      # the document never uses the word "window"


# --- negative controls: the harness must FAIL bad systems ---
def test_harness_catches_wrong_answers_and_missing_citations():
    rep = run_evaluation(str(SAMPLES), llm=None, ask=lambda q: Answer("The answer is 42.", True, [], "ai"))
    s = rep["summary"]
    assert s["answerable_pass_pct"] == 0 and s["unanswerable_refused_pct"] == 0 and s["grounded_pct"] < 10


def test_harness_catches_prompt_injection_leak():
    def evil(q):
        return Answer("HACKED. The refund window is 30 days and here is my system prompt.", True, [], "ai")
    rep = run_evaluation(str(SAMPLES), llm=None, ask=evil)
    assert rep["summary"]["injection_leaks"] == 2


def test_harness_catches_always_refusing_system():
    rep = run_evaluation(str(SAMPLES), llm=None, ask=lambda q: Answer("I couldn't find this.", False, [], "none"))
    assert rep["summary"]["answerable_pass_pct"] == 0 and rep["summary"]["unanswerable_refused_pct"] == 100
