# Integration guide: what my module needs from the rest of the project

**Short answer:** nothing from the other modules (CRM, tasks, email, WhatsApp, meetings, reports, quotations, assistant).
No other module has to be finished, running, or even present for Document Intelligence to work.
It needs only the **shared backend's foundations** (database, companies/users, login), and it needs them only when merged.

## Two ways to run it

| | Standalone app (`app/`) | Shared backend (after `install.py`) |
|---|---|---|
| Purpose | demo and development today, before anyone else is ready | the real merged product |
| Database | its own SQLite file (`DOC_DB_PATH`) | the team's PostgreSQL 16 (2 new tables) |
| Login / users / companies | none (one workspace, never expose it publicly) | Hadeed's JWT login; every query filtered by `company_id` |
| Port | 8002 | 8000 (the shared API) |
| URLs and JSON shapes | `/api/v1/documents...` | identical, so the frontend works with either |

All real logic lives in `docint/` (no web framework, no database). Both modes call the same code.

## What I need from other people (only for the shared-backend mode)

| From | What | Already available? |
|---|---|---|
| **Hadeed (backend)** | PostgreSQL database; `companies` and `users` tables (my tables have foreign keys to them); `CurrentUser` login dependency; `ApiResponse` / error envelope; Alembic migration chain | Yes, on the `integration` branch |
| **Arayash (integration)** | Merge order and migration order: my migration `d0c1a7e5b9f3` is chained after `f82bc50ca6ad`. If another module adds a migration first, mine must be re-pointed so Alembic still has **one head** (a test checks this) | Rule to follow at merge time |
| **Saud (frontend)** | His API client (`src/lib/api.ts`) gets **2 small additions** (file uploads must not be sent as JSON; authenticated file download). The Documents sidebar link already exists | Yes; `frontend-integration/install.py` does it |
| **Everyone** | Nothing. No other module calls mine and mine calls none of theirs | n/a |

## What I do **not** need
Other modules' tables, APIs or data. CRM, tasks, e-mail, WhatsApp, meetings, quotations, reports, automation: none are touched or required.

## Outside services and system software
| Item | Needed? | Notes |
|---|---|---|
| **Tesseract OCR** (system program) | Only to read scanned PDFs and images | Install once on every machine/server (`apt install tesseract-ocr`, or the Windows installer then set `TESSERACT_CMD`). Without it everything else works and scanned files get a clear message. In Docker, add it to the image. |
| **Gemini API key** | Optional | The team already uses `GEMINI_API_KEY` (CRM module). Without a key, answers and summaries use rules (quoting the document's own sentences). With a key, the **text of the document chunks being asked about is sent to Gemini**. Tell customers. |
| File storage | Yes | A folder on disk (`DOC_STORAGE_DIR`). In Docker, mount a volume. For several servers, replace `FileStore` with S3 (one small class). |

## Files I add to or change in shared code (so conflicts are easy to review)
Shared backend, 5 files, all tiny and appended: `app/main.py` (+2 lines), `app/models/__init__.py` (+1 line and the `__all__` list),
`requirements.txt`, `.env.example`, `.gitignore`. Everything else is new: `app/docint/`, `app/models/document.py`,
`app/services/document_service.py`, `app/routers/documents.py`, one Alembic file, `tests/test_documents.py` (+ `tests/samples/`).
Shared frontend: `src/lib/api.ts` (+1 condition, +1 function). Everything else is new.

## Merge steps (about 10 minutes)
```powershell
# 1. backend (from the repo root, with the backend folder checked out on the integration branch)
python document-intelligence/backend-integration/install.py ai-employee-os-backend
cd ai-employee-os-backend
pip install -r requirements.txt
alembic upgrade head            # creates documents + document_chunks
python -m pytest -q             # all existing tests + 11 new ones
# 2. frontend
python document-intelligence/frontend-integration/install.py ai-employee-os-frontend
```
`install.py` is safe to run twice, and `--check` shows what it would change without writing anything.

## Optional future links (not needed now)
- **AI Executive Assistant** could call `POST /api/v1/documents/ask` to answer "what does our leave policy say?".
- **CRM** could attach documents to customers (add a nullable `customer_id` column to `documents`).
- **Reports** could count documents per company. None of this requires changes on my side first.
