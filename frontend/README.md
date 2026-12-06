# AI Employee OS – Frontend & Dashboard

**Owner:** Saud Masood (Task #3 – Frontend and Dashboard)

A responsive Next.js + React + TypeScript + Tailwind CSS frontend foundation for the AI Employee OS internship project.

## 1. Requirements

- Node.js 20.9 or newer
- npm
- Hadeed's FastAPI backend running locally for live authentication/API checks

## 2. Setup

```bash
npm install
cp .env.example .env.local
npm run dev
```

Open http://localhost:3000.

Set `NEXT_PUBLIC_API_BASE_URL` in `.env.local` to the backend API base URL. The default is `http://127.0.0.1:8000/api/v1` as specified in the supplied API documentation.

### Vercel deployment from the integrated repository

Set the project's **Root Directory** to `frontend` and its framework to **Next.js**. The repository root has no `package.json`. Set `NEXT_PUBLIC_API_BASE_URL` to the hosted backend API base ending in `/api/v1`, then build the selected branch again.

## 3. Implemented backend integration

The frontend integrates the endpoints fully described in the supplied `API_DOCUMENTATION.md`:

- `GET /health`
- `POST /auth/register`
- `POST /auth/login`
- `POST /auth/refresh`
- `GET /auth/me`
- `POST /auth/change-password`

Authentication follows the backend guide: access token held in memory, refresh token persisted in local storage, bearer authorization for protected requests, one retry after `TOKEN_EXPIRED`, and handling of structured API errors. The frontend does not log tokens.

**Logout note:** the supplied document lists `POST /auth/logout` in its table of contents and changelog but does not provide its request/response contract in the endpoint section. The UI attempts the endpoint and always clears the local session. Confirm the final route contract with Hadeed before relying on server-side token revocation.

## 4. Frontend pages

- `/login` – login form
- `/register` – company and first-admin registration
- `/dashboard` – responsive dashboard, account/company snapshot, backend health status, module navigation
- `/dashboard/assistant`
- `/dashboard/crm`
- `/dashboard/email`
- `/dashboard/whatsapp`
- `/dashboard/tasks`
- `/dashboard/invoices`
- `/dashboard/quotations`
- `/dashboard/meetings`
- `/dashboard/documents`
- `/dashboard/reports`
- `/dashboard/automation`

The module pages provide a consistent navigation and UI foundation. Customer, task, invoice, CRM, email, WhatsApp and other module-specific data APIs are not present in the supplied backend document, so those pages clearly show integration-pending states rather than inventing endpoints or pretending to save live records.

## 5. Backend requirements

The backend documentation states that CORS currently allows `http://localhost:3000` and `http://localhost:5173`. Run the frontend on port 3000 unless Hadeed updates CORS.

## 6. Build

```bash
npm run build
```

## 7. GitHub

Create/use your assigned feature branch. Do not push directly to `main`. Commit the complete frontend and share the branch with Arayash for final integration.

## 8. Known integration dependencies

1. Hadeed to publish the Customers, Tasks and Records CRUD endpoints and their request/response schemas.
2. Confirm the exact logout and password-reset/company-profile endpoint contracts if these are to be surfaced in the UI.
3. Each AI module owner to provide their module's service/API contract before live module functionality can be connected.

## Run the complete dashboard locally

Start the shared backend and database using `ai-employee-os-backend/README.md`. Use a disposable workspace. Copy the frontend `.env.example` to `.env.local` and keep the frontend and standalone Python processes on loopback. Run `npm run dev -- --hostname 127.0.0.1` from `frontend/`. Add `http://127.0.0.1:3000` to the shared backend's allowed origins.

Start the Python services below in separate terminals. Use each module's requirements and setup instructions. Run commands from the listed folder.

| Module folder | Local command | Setting on that module |
| --- | --- | --- |
| `ai-executive-assistant` | `python -m uvicorn web_api:app --host 127.0.0.1 --port 8003` | `ASSISTANT_SHARED_API_URL=http://127.0.0.1:8000/api/v1` and `GEMINI_API_KEY` |
| `task-manager` | `python -m uvicorn app.main:app --host 127.0.0.1 --port 8001` | `TASK_BACKEND_URL=http://127.0.0.1:8000/api/v1` |
| `document-intelligence` | `python -m uvicorn app.main:app --host 127.0.0.1 --port 8004` | Use a test storage directory and install Tesseract for OCR |
| `Invoice Generator/backend` | `python -m uvicorn app.main:app --host 127.0.0.1 --port 8005` | Use a test database and PDF directory |
| `meeting-assistant` | `python -m uvicorn main:app --host 127.0.0.1 --port 8006` | `GEMINI_API_KEY` |
| `email-assistant/backend` | `python -m uvicorn app.main:app --host 127.0.0.1 --port 8007` | `LLM_PROVIDER`, `LLM_API_KEY`, and a supported `LLM_MODEL` |
| `whatsapp-assistant` | `python -m uvicorn main:app --host 127.0.0.1 --port 8008` | Optional `GEMINI_API_KEY` for AI responses in the order sandbox |
| `ai-reporting-analytics` | `python -m flask --app app run --host 127.0.0.1 --port 8009` | `BACKEND_URL=http://127.0.0.1:8000` |

Quotations and basic tasks use the shared backend. The reporting screen uses the signed-in workspace. For meetings, use **Import action items into Tasks** to write to that workspace. Automation displays recorded automation tasks. The payment simulator does not supply an endpoint for launching live workflows.

Standalone email, WhatsApp, meetings, invoices, and documents are restricted to local testing because these APIs do not enforce shared workspace access. Keep `ENABLE_LOCAL_MODULES` disabled on hosted environments. Provider keys belong in their own backend settings.
