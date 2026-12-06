# AI Employee OS

## 1. Run the project locally

Install **Git**, **Python 3.12 or newer**, **Node.js 22 with npm**, and **Docker Desktop with Docker Compose**. Open Docker Desktop before starting the database. For scanned PDFs and images, install Tesseract. Text-based documents work without it.

### macOS (Terminal)

Clone the repository, create one Python environment for the project, and install the backend and module dependencies.

```bash
git clone --branch main --single-branch https://github.com/1iqrashaheen/AI_Employee_OS.git
cd AI_Employee_OS
python3 -m venv .venv
.venv/bin/python -m pip install -r ai-employee-os-backend/requirements.txt \
  -r ai-executive-assistant/requirements-web.txt -r task-manager/requirements.txt \
  -r document-intelligence/requirements.txt -r "Invoice Generator/backend/requirements.txt" \
  -r meeting-assistant/requirements.txt -r email-assistant/backend/requirements.txt \
  -r whatsapp-assistant/requirements.txt -r ai-reporting-analytics/requirements.txt

cd ai-employee-os-backend
[ -f .env ] || cp .env.example .env
../.venv/bin/python -c "import secrets; print(secrets.token_urlsafe(32))"
nano .env
```

In `.env`, choose a URL-safe local database password (letters and numbers are fine). Replace `your_password_here` in both `POSTGRES_PASSWORD` and `DATABASE_URL` with that same password. Paste the generated value into `SECRET_KEY` and set `CORS_ORIGINS=["http://127.0.0.1:3000"]`. Save and close the file.

From the same terminal, start PostgreSQL, apply the migrations that create the database tables, and start the backend.

```bash
docker compose up -d --wait db
../.venv/bin/python -m alembic upgrade head
../.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open a second terminal in the repository root and start the frontend.

```bash
cd frontend
[ -f .env.local ] || cp .env.example .env.local
npm install
npm run dev -- --hostname 127.0.0.1 --port 3000
```

### Windows (PowerShell)

Clone the repository, create the Python environment, and install the same dependencies. The commands call the environment's Python directly, so PowerShell script activation is optional.

```powershell
git clone --branch main --single-branch https://github.com/1iqrashaheen/AI_Employee_OS.git
cd AI_Employee_OS
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r ai-employee-os-backend/requirements.txt `
  -r ai-executive-assistant/requirements-web.txt -r task-manager/requirements.txt `
  -r document-intelligence/requirements.txt -r "Invoice Generator/backend/requirements.txt" `
  -r meeting-assistant/requirements.txt -r email-assistant/backend/requirements.txt `
  -r whatsapp-assistant/requirements.txt -r ai-reporting-analytics/requirements.txt

cd ai-employee-os-backend
if (!(Test-Path .env)) { Copy-Item .env.example .env }
..\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
notepad .env
```

In `.env`, choose a URL-safe local database password and use it in both `POSTGRES_PASSWORD` and `DATABASE_URL`. Paste the generated value into `SECRET_KEY` and set `CORS_ORIGINS=["http://127.0.0.1:3000"]`. Save and close Notepad.

```powershell
docker compose up -d --wait db
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open a second PowerShell terminal in the repository root and start the frontend.

```powershell
cd frontend
if (!(Test-Path .env.local)) { Copy-Item .env.example .env.local }
npm.cmd install
npm.cmd run dev -- --hostname 127.0.0.1 --port 3000
```

### Start the additional modules on either operating system

The shared backend serves **login, CRM, basic Tasks, Quotations, and Automation activity**. Start the extra services below for the full local demo. Open a terminal in the repository root for each service, save the Python path, then change to the module folder before running its command. Leave each service terminal open.

For example, start Task Manager using one of these blocks.

**macOS**

```bash
AIEOS_PY="$PWD/.venv/bin/python"
cd task-manager
export TASK_BACKEND_URL=http://127.0.0.1:8000/api/v1
"$AIEOS_PY" -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

**Windows**

```powershell
$AieosPy = (Resolve-Path '.venv\Scripts\python.exe').Path
cd task-manager
$env:TASK_BACKEND_URL = 'http://127.0.0.1:8000/api/v1'
& $AieosPy -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

Use `"$AIEOS_PY"` on macOS or `& $AieosPy` in PowerShell in place of `python` in the remaining commands. To set an environment variable in that service's terminal, use `export NAME="value"` on macOS or `$env:NAME = 'value'` in PowerShell. The frontend's `.env.local` already points to the ports shown below.

| Service | Folder from repository root | Local start command | Settings |
| --- | --- | --- | --- |
| Task Manager | `task-manager` | `python -m uvicorn app.main:app --host 127.0.0.1 --port 8001` | `TASK_BACKEND_URL=http://127.0.0.1:8000/api/v1` |
| Executive Assistant | `ai-executive-assistant` | `python -m uvicorn web_api:app --host 127.0.0.1 --port 8003` | Copy the module's `.env.example` to `.env`. Fill in `GEMINI_API_KEY` and set `ASSISTANT_SHARED_API_URL=http://127.0.0.1:8000/api/v1`. |
| Document Intelligence | `document-intelligence` | `python -m uvicorn app.main:app --host 127.0.0.1 --port 8004` | See the [OCR setup](document-intelligence/README.md) for Tesseract. |
| Invoice Generator | `Invoice Generator/backend` | `python -m uvicorn app.main:app --host 127.0.0.1 --port 8005` | Uses a local SQLite database. Quote the folder name when changing directories. |
| Meeting Assistant | `meeting-assistant` | `python -m uvicorn main:app --host 127.0.0.1 --port 8006` | Copy the module's `.env.example` to `.env` and fill in `GEMINI_API_KEY`. |
| Email Assistant | `email-assistant/backend` | `python -m uvicorn app.main:app --host 127.0.0.1 --port 8007` | Create `email-assistant/.env` from its template. For Gemini, set `LLM_PROVIDER=gemini`, `LLM_API_KEY`, and `LLM_MODEL` to a model supported by your key. The local integration was tested with `gemini-3.5-flash-lite`. |
| WhatsApp Assistant | `whatsapp-assistant` | `python -m uvicorn main:app --host 127.0.0.1 --port 8008` | `GEMINI_API_KEY` is optional for AI replies in the order sandbox. |
| Reporting | `ai-reporting-analytics` | `python -m flask --app app run --host 127.0.0.1 --port 8009` | `BACKEND_URL=http://127.0.0.1:8000`. The dashboard uses the signed-in workspace. |

Keep real API keys in local module environments and use a test workspace for the standalone services. To check setup, open the [shared API health endpoint](http://127.0.0.1:8000/api/v1/health) and confirm that the database is connected. Then open the [dashboard](http://127.0.0.1:3000), create a workspace, and sign in. For a quick demo check, create a CRM customer, assign a linked task, and reload to verify that the records persist.

## 2. Team members and contributions

| Member | Module | Contribution |
| --- | --- | --- |
| **Hadeed Ul Hassan** | Shared Backend, Authentication, and Database | Built the FastAPI and PostgreSQL foundation, including workspace accounts, login and tokens, database migrations, and shared customer, task, and record endpoints. |
| **Saud Masood** | Frontend and Dashboard | Built the Next.js dashboard, navigation, registration and login screens, and frontend API client. |
| **Ayesha Hussain** | AI CRM | Built customer and lead workflows, activity history, and AI customer summaries and insights. |
| **Iqra Shaheen** | AI Executive Assistant | Built conversational instructions, context and multi-step workflows, task approval, and the Assistant chat API. |
| **Waleed** | AI Email Assistant | Built email drafting, summarization, classification, and draft review and approval. |
| **Bilal** | AI WhatsApp Assistant | Built the customer support and order sandbox, including product questions and order confirmation, updates, and cancellation. |
| **Aamna** | AI Task Manager | Built task assignment, priorities, deadlines, reminders, progress tracking, and meeting action-item import. |
| **Ahsan Rafique** | AI Invoice Generator | Built invoice creation, payment recording, overdue reminders, and PDF and QR exports. |
| **Arayash Noor** | AI Quotation Generator and Integration | Built quotation calculations and PDF generation, added authenticated quotation endpoints, and brought the module branches together. |
| **Fatima Tariq** | AI Meeting Assistant | Built audio transcription and transcript summaries with decisions, action items, owners, and deadlines. |
| **Muhammad Arham** | AI Document Intelligence | Built file upload, text extraction and OCR, document search, summaries, and question answering with citations. |
| **Fazeela Manzoor** | AI Reporting and Analytics | Built revenue and customer reports, forecasts, and explanations using shared customer and invoice records. |
| **Abdul Samad** | Workflow Automation | Built a payment-event simulator that exercises customer follow-up and task creation, with execution logs. |

## 3. What the project can do

AI Employee OS is an internship prototype that brings office workflows into one signed-in dashboard. Teams can manage customers and tasks, draft and review emails, chat with the Executive Assistant, create quotation and invoice PDFs, summarize meetings, turn action items into tasks, search documents, and review workspace revenue. The demo also includes a WhatsApp order sandbox and an automation activity view. The live invoice-payment trigger remains separate from the dashboard.
