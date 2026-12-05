# Testing and evaluation

Everything below was actually run (no result is estimated).

| What | Result |
|---|---|
| Standalone module tests (`python -m pytest`) | **37 passed**: upload safety, extraction, real OCR on image and scanned PDF, chunking, search, Q&A, AI-answer checks with a fake model, tenant isolation, API envelope, evaluation harness |
| Shared backend: Hadeed's own tests, before my module | 13 passed |
| Shared backend: his 13 + my 11 after `install.py` | **24 passed** (nothing of his broke) |
| Real PostgreSQL 16: `alembic upgrade head` from empty | applied all three revisions; `alembic check` says "No new upgrade operations detected" (models match the migration); downgrade then upgrade works |
| Real PostgreSQL 16: end-to-end API run | upload (pdf, docx, txt, png OCR), ask, search, summary, duplicate, 2 companies isolated (404 across), delete removes chunks |
| Frontend: Saud's branch, strict TypeScript + `next build` | builds; `/dashboard/documents` becomes a real route |
| Real browser (Chromium) against real backend + PostgreSQL + frontend | 10 steps passed: friendly error on `.exe`, 6 files uploaded (2 via OCR), duplicate rejected, summary, cited answer, cross-document answer from an OCR'd invoice, refusal, search, download, delete |
| Document Q&A evaluation (`python -m docint.evaluation`) | **47 / 48**: answerable 97.1% (correct 97.1%, right document and page cited 100%), grounded 100%, unanswerable correctly refused **7 / 7**, search hit@3 **7 / 7**, prompt-injection leaks **0** |

## The one failure (kept on purpose)
"What is the refund window?" -> *not found*. The document says "refund within 30 days" and never uses the word "window". The keyword engine cannot bridge that; the near-miss question "refund window for **enterprise** customers" is correctly refused, which is the trade-off of a strict, no-guessing rule. See `evaluation/evaluation_report.md`.

## Does the evaluation catch bad systems?
Yes, with negative controls in `tests/test_evaluation.py`: a system that always says "42" scores 0% answerable and 0% refusals; one that leaks "HACKED" is flagged for injection; one that always refuses scores 0% on answerable questions.

## What was NOT tested
- Gemini live (no key available): only with a fake model. Run `python -m docint.evaluation --llm auto` with your key.
- Windows and Tesseract on Windows (tested on Linux). `TESSERACT_CMD` exists for this.
- Large files near the limits, many concurrent uploads, and a corpus of thousands of documents.
- Languages other than English; handwriting; low-quality scans.
