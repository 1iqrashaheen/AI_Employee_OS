# AI Executive Assistant

The assistant uses Gemini to interpret typed and recorded instructions. It keeps the current conversation in memory and can plan multiple actions, prepare drafts, and use the team's APIs for workspace records, task updates, quotations, and company knowledge.

## Run the assistant

Use Python 3.11 or newer.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
```

Set `GEMINI_API_KEY` in `.env`, then run `python main.py`. Type `history` to view the current session or `exit` to leave.

### Run a multi-step request

With Task Manager configured, enter `First prepare a task called Send the proposal by 2026-12-04T17:00:00+05:00, then draft a follow-up to Jordan about the proposal.`

1. Review the ordered plan and type `next` to review the first step.
2. Check the task preview and type `approve` to create it. If a customer lookup is ambiguous, select the customer first.
3. Type `next` to see the follow-up draft. The draft is text you can review or copy.

Type `cancel` to discard the current draft and remaining steps. A new instruction replaces the unfinished plan. Completed actions stay in the service. If task creation fails, the assistant stops the remaining workflow. Use `history` to see requests and results from the current session. A restart begins a fresh conversation.

### Use a recorded voice command

At the terminal prompt, enter `voice /path/to/command.wav`. Use a short WAV, MP3, M4A, FLAC, or OGG file up to 8 MiB. The selected recording is sent to Gemini for transcription. Read the transcript and enter `y` to use it as an instruction. Type approval and workflow commands at the main prompt.

### Ask about company documents

1. Start [Arham's Document Intelligence service](https://github.com/1iqrashaheen/AI_Employee_OS/tree/arham/document-intelligence/document-intelligence). For a standalone demo, run it on a free loopback port such as 8004. Upload a sample PDF, Word, or text file through its Swagger `POST /api/v1/documents` endpoint.
2. Start the assistant with `KNOWLEDGE_API_URL=http://127.0.0.1:8004/api/v1 python main.py`.
3. Enter `ask company Where will the new office open?` after uploading Arham's `quarterly_report.pdf`, or ask the same question in natural language and refer to the company's documents. The assistant shows the answer and source title and page when available.

In signed-in CLI and API sessions, questions go to the authenticated shared backend using that workspace's token. The shared deployment needs Arham's authenticated `/api/v1/documents/ask` route and uploaded workspace documents. Standalone Document Intelligence is for local development and uses a single local document collection.

## Create tasks

1. Start the team's [Task Manager module](https://github.com/1iqrashaheen/AI_Employee_OS/tree/aamna/task-manager/task-manager). For its local mode, set `TASK_MANAGER_API_URL=http://127.0.0.1:8001/api/v1` in the assistant's `.env`. For the shared backend, set its API base URL and supply your access token in `TASK_MANAGER_TOKEN`.
2. Ask the assistant to prepare a task. For example, enter `Prepare a task to send the proposal by 2026-12-04T17:00:00+05:00`. Include an explicit time and offset for approval. If you start with a relative deadline like “Friday,” the assistant asks for the exact deadline before it can create the task.
3. Review the draft and type `approve` to submit it, or `cancel` to discard it. Any new request replaces the draft awaiting approval. A successful submission shows the Task Manager ID.

When the API URL is blank, the assistant works in draft-only mode. If a submission's outcome is uncertain, check the Task Manager list before preparing the same task again.

### Test the hosted workspace

Sign in through the hosted [Swagger login](https://ai-employee-os-hrtf.onrender.com/docs#/Authentication/login_api_v1_auth_login_post) and copy the value of `data.access_token`. Run this from the project folder on macOS:

```sh
SSL_CERT_FILE="$(.venv/bin/python -m certifi)" \
TASK_MANAGER_API_URL=https://ai-employee-os-hrtf.onrender.com/api/v1 \
  .venv/bin/python main.py --prompt-task-token
```

Paste the token at the hidden prompt. The assistant checks it and displays the workspace before accepting a draft. Task rejections show the HTTP status and the backend's error code, when available.

### Search customers and link tasks

Use the authenticated shared backend and ask `Find customer Alex` to see matches. To create a linked task, ask `Prepare a task to follow up with customer Alex by 2026-12-28T17:00:00+05:00`. If multiple customers match, type `select customer 2` or the number next to the correct result. Review the selected customer and type `approve` to save the task. The assistant uses the signed-in workspace's customer ID from the API.

Ask `Show the timeline for customer Alex` to view their recent tasks and records. If more than one customer matches, choose the customer by number. Viewing the timeline is read-only.

### List and complete tasks

Type `list tasks` to see the first ten tasks returned by the configured Task Manager. Type `complete task <task ID>` to preview a task by its ID. Type `approve` to mark it done or `cancel` to leave its status unchanged.

### Generate a quotation PDF

Start [Arayash's Quotation Generator](https://github.com/1iqrashaheen/AI_Employee_OS/tree/quotation-generator/quotation) separately on port 8002. From the assistant project folder, run:

```sh
QUOTATION_API_URL=http://127.0.0.1:8002 \
QUOTATION_COMPANY_NAME="Example Company" \
  .venv/bin/python main.py
```

Ask `Prepare a quotation for Alex for 25 laptops at 800 USD each with a 5% discount`. Check the customer, items, and total, then type `approve` to save the returned PDF under `quotations/`. If the assistant is also configured with a shared API URL and user token, it uses the CRM to resolve the customer and asks you to choose when multiple records match. Otherwise, use sample customer details you type for the local test.

For a shared quotation deployment, use its HTTPS base URL and configure its own `QUOTATION_API_TOKEN`. The Task Manager token is scoped to the shared workspace API. The current quotation integration saves a local PDF. Shared quotation records, email delivery, and CRM activity logging are separate steps.

### View reminders and progress

Run [Aamna's Task Manager](https://github.com/1iqrashaheen/AI_Employee_OS/tree/aamna/task-manager/task-manager) on port 8001 and set `TASK_REMINDERS_API_URL=http://127.0.0.1:8001/api/v1` when starting the assistant. Type `task reminders` for due and overdue tasks or `task progress` for completion counts. A standalone Task Manager shows its local records. To see hosted workspace tasks, use a trusted service configured in shared-backend mode and set its authorized token via `TASK_REMINDERS_TOKEN`. These commands display current results on demand.

### View a workspace sales report

In hosted workspace mode, type `sales report`. The assistant reads invoice records from Hadeed's API with your user token. It applies [Fazeela's invoice rules](https://github.com/1iqrashaheen/AI_Employee_OS/tree/fazeela-reporting/ai-reporting-analytics): draft and cancelled invoices are excluded and paid and completed invoices count as paid. It reports invoiced, paid, and unpaid totals separately per currency. This is an all-time invoice summary. Any invoice stored only in a separate module will appear once that module publishes it to the shared workspace.

### Run the API for Saud's dashboard

```sh
python -m pip install -r requirements-web.txt
SSL_CERT_FILE="$(python -m certifi)" \
ASSISTANT_SHARED_API_URL=https://ai-employee-os-hrtf.onrender.com/api/v1 \
ASSISTANT_CORS_ORIGINS=http://localhost:3000 \
  python -m uvicorn web_api:app --host 127.0.0.1 --port 8003
```

Set `GEMINI_API_KEY` on the assistant service. In a deployed setup, use the dashboard's exact HTTPS origin. Send requests with the same signed-in user's `Authorization: Bearer <access_token>` header used by Saud's API client.

- Start a conversation with `POST /api/v1/assistant/chat` and `{"message":"sales report"}`.
- A successful reply includes `data.session_id`, `data.revision`, `data.reply`, `data.approval_pending`, `data.customer_selection_pending`, and `data.workflow_steps_remaining`. Send the returned session ID and revision with each follow-up, including `next`, `approve`, `cancel`, or `select customer 2`.
- Use `GET /api/v1/assistant/chat/{session_id}` to recover the latest reply and revision if an approval response was lost. If the revision is stale, display the current draft before asking the user again.

Saud can keep the dashboard's existing API URL for login, customers, and tasks. Route assistant calls to this service through a server-side proxy or use its separate URL with the same user access token. The API uses one process with in-memory conversations for integration testing. Sessions expire after an hour of inactivity and reset on restart. The terminal supports audio files and locally configured quotation PDF and reminders services.

### Dependencies for the full project example

The assistant can resolve a customer, prepare a quotation PDF, and create an approved task through the existing services. The complete quotation-to-meeting example in the project brief also requires authorized email delivery and reply tracking, calendar booking, conditional reminder scheduling, and shared CRM activity logging. Those steps depend on the platform integration.

Install `requirements-web.txt`, then run the full test suite with `python -m unittest discover -s tests`.
