# AI Meeting Assistant

Module of the **AI Employee OS** internship project.
Owner: **Fatima Tariq**

The Meeting Assistant takes a meeting transcript (text) or a short audio recording and returns:

- a short **summary**
- the **key decisions**
- the **action items**, each with an owner and a deadline

Relative deadlines such as "by Friday" or "next Monday" are converted into real dates (`YYYY-MM-DD`) using the meeting date.

It uses the Google **Gemini API** for both speech-to-text and summarization. No model is trained from scratch.

---

## Features

| Feature | Status |
|---|---|
| Summarize a pasted or uploaded (.txt) transcript | Done |
| Extract key decisions | Done |
| Extract action items with owner and deadline | Done |
| Convert relative deadlines to real dates | Done |
| Audio upload with speech-to-text, then summary | Done (short recordings) |
| REST API (FastAPI) | Done |
| Simple web page (Streamlit) | Done |
| Automatic retry when the AI service is busy | Done |
| Optional participant names to help match tasks to the right person | Done |
| Long recordings (up to 100 MB) through the Gemini Files API | Done |
| Meeting history saved locally (`data/meetings.json`) and shown in a History tab | Done |
| Speaker identification | Not implemented (see Limitations) |
| Save a meeting and its action items to the shared team backend (records and tasks API) | Implemented (needs backend login settings in `.env`) |

---

## Tech stack

- Python 3.9+
- Gemini API (`google-genai`)
- FastAPI + Uvicorn (API)
- Streamlit (test UI)
- Pydantic (output validation)
- python-dotenv (API key)

---

## Project structure

```
meeting-assistant/
├── .env                 (your private key, NOT pushed to GitHub)
├── .env.example         (template for .env)
├── .gitignore
├── requirements.txt
├── summarize.py         (transcript -> summary, decisions, action items)
├── transcribe.py        (audio -> transcript text)
├── storage.py           (saves meeting history to a local JSON file)
├── backend_client.py    (saves meetings and tasks to the shared team backend)
├── main.py              (FastAPI endpoints)
├── ui.py                (Streamlit page)
├── test_run.py          (quick command-line test)
├── list_models.py       (optional: list models available for your key)
├── samples/             (sample transcripts for testing)
└── README.md
```

---

## Setup

### 1. Get a Gemini API key

1. Open https://aistudio.google.com and sign in with a Google account.
2. Click **Get API key**, then **Create API key**, and copy the key.

### 2. Install

```bash
git clone <repository-url>
cd meeting-assistant
git checkout <your-branch-name>

python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Mac / Linux

pip install -r requirements.txt
```

If the download times out on a slow connection:

```bash
pip install --default-timeout=300 --retries 15 -r requirements.txt
```

### 3. Add your API key

Copy `.env.example` to a new file named `.env` and fill it in:

```
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
```

The "Save to backend" button also needs these four lines in `.env` (see `.env.example`): `BACKEND_URL`, `BACKEND_EMAIL`, `BACKEND_PASSWORD` and `BACKEND_CUSTOMER_ID`. Use your own backend account, and the id of a customer that meeting records can be attached to (the backend requires a customer for every record). Never push these values to GitHub. If the backend's login path is different from `/api/v1/auth/login`, set `BACKEND_LOGIN_PATH` as well.

Never push `.env` to GitHub. It is already listed in `.gitignore`.

**About the model name:** Gemini model names change over time. If you get a `404 NOT_FOUND` error, run `python list_models.py`, pick a current `flash` or `flash-lite` model, and put its name in `GEMINI_MODEL`. No code change is needed. If you get `503 UNAVAILABLE` (service busy), the code retries automatically; if it keeps failing, try another model.

---

## How to run

Use two terminals, both inside the project folder with the virtual environment activated.

**Terminal 1: API**

```bash
python -m uvicorn main:app --reload
```

The API runs at http://127.0.0.1:8000 and interactive API docs are at http://127.0.0.1:8000/docs.

**Terminal 2: Web page**

```bash
python -m streamlit run ui.py
```

The page has two tabs: **Text transcript** (paste text or upload a .txt file) and **Audio recording** (upload an audio file).

**Quick command-line test (no API or UI needed):**

```bash
python test_run.py
```

---

## API

### `GET /`

Health check. Returns `{"status": "ok", "module": "meeting-assistant"}`.

### `POST /meetings/summarize`

Summarize a text transcript.

Request body (JSON):

```json
{
  "transcript": "Ali: Sara, please send the quotation by Friday. ...",
  "meeting_date": "2026-11-18",
  "participants": "Ali, Sara, Usman"
}
```

`meeting_date` is optional (format `YYYY-MM-DD`). If it is missing, today's date is used. `participants` is optional; giving the names helps the AI match tasks to the right person.

Response:

```json
{
  "summary": "The team discussed the new client ABC Traders ...",
  "key_decisions": [
    "The maximum discount will be 5 percent.",
    "Delivery will be within 2 weeks."
  ],
  "action_items": [
    {
      "task": "Prepare and send the quotation",
      "owner": "Sara",
      "deadline": "2026-11-20"
    },
    {
      "task": "Follow up with the client by phone",
      "owner": "Usman",
      "deadline": "2026-11-23"
    }
  ]
}
```

`owner` and `deadline` are `null` when they are not mentioned in the meeting.

### `POST /meetings/summarize-audio`

Transcribe an audio file and summarize it. Sent as `multipart/form-data` with the fields `file` (the audio), `meeting_date` (optional) and `participants` (optional).

Supported formats: mp3, wav, m4a, aac, ogg, flac, mp4. Maximum size: 100 MB. Files over 10 MB are uploaded through the Gemini Files API.

Response:

```json
{
  "transcript": "Good morning everyone ...",
  "result": {
    "summary": "...",
    "key_decisions": ["..."],
    "action_items": [{ "task": "...", "owner": "...", "deadline": "..." }]
  }
}
```

### `GET /meetings`

Returns the meetings summarized so far (newest first). They are saved in `data/meetings.json` on the computer that runs the API. This file is not pushed to GitHub.

### `POST /meetings/save-to-backend`

Saves a summarized meeting to the shared team backend. It logs in with the account from `.env`, creates a record of type `meeting_summary` (`POST /api/v1/records`) holding the summary, decisions and action items, and optionally creates one task per action item (`POST /api/v1/tasks`).

Request body (JSON):

```json
{
  "meeting_date": "2026-11-18",
  "result": { "summary": "...", "key_decisions": ["..."], "action_items": [{ "task": "...", "owner": "...", "deadline": "..." }] },
  "create_tasks": true
}
```

Response: `{"record_id": "...", "tasks_created": 2, "task_errors": []}`. Each task gets the action item as its title, the due date from the deadline, and the owner's name written in the description (the backend assigns tasks by user id, so the name is not matched to a user automatically).

### Errors

| Code | Meaning |
|---|---|
| 400 | Empty transcript or file, wrong date format, unsupported or too large audio |
| 502 | The AI service failed or was busy (the message contains details) |

---

## Integration notes for other modules

- **Task Manager (Aamna):** each action item is sent to the shared `/api/v1/tasks` endpoint: `task` becomes the title, `deadline` the due date, and the owner's name goes into the description (owners may be `null`, so tasks can be created without one).
- **Backend (Hadeed):** the module uses the shared backend API (not the database directly): login, then `POST /api/v1/records` with type `meeting_summary`. The meeting data is stored in the record's `data` field.
- **Frontend (Saud):** the page can call `POST /meetings/summarize` and `POST /meetings/summarize-audio` directly. The response format is fixed.

---

## Testing

Sample transcripts are in the `samples/` folder.

| Test | Input | Expected | Result |
|---|---|---|---|
| Project meeting | `sample1_project_meeting.txt` | 4 action items with correct dates | Pass |
| No owners or deadlines | `sample2_no_owners_deadlines.txt` | Owner and deadline are empty (`null`) | Pass: owner and deadline were left empty, nothing was invented |
| No action items | `sample3_no_action_items.txt` | Empty action item list | Pending |
| Sales meeting upload | `sample4_sales_meeting_upload_test.txt` | Correct owners and dates | Pass: all 3 action items had the correct owner and date |
| Audio recording | Short recorded meeting (about 1 minute) | Correct transcript, decisions, owners and dates | Partial: transcript, decisions and dates correct; one owner wrong because the same person read all the speaker parts |

Screenshots of these tests are included as testing evidence.

---

## Limitations

- **No reliable speaker identification.** If speakers are not clearly addressed by name, the AI may attribute a task to the wrong person. This showed up in the audio test, where one person read every part.
- **Recording size limit.** Recordings are limited to 100 MB. Very long recordings can take several minutes to process.
- **Decisions and action items can get mixed up.** When nothing was clearly decided in a meeting, the AI may list tasks under "key decisions". The prompt tries to prevent this, but it can still happen.
- **AI output can contain mistakes.** Summaries, owners, and deadlines should be reviewed by a person before being used.
- **Depends on an external service.** Gemini can be slow or busy, and the free tier has usage limits. The code retries a few times automatically.
- **Language.** Works best with English. Mixed or other languages may give less accurate results.
- **Backend saving is manual.** The local history is a separate JSON file. Saving to the shared backend happens only when the "Save to backend" button is used, and it needs a backend account and a customer id in `.env`.
- **Owners are not linked to backend users.** The backend assigns tasks by user id, so the owner's name is written in the task description instead of setting the assignee.

## Future improvements

- Speaker identification (listed in the original project description, not implemented here)
- Matching owner names to backend users so tasks are assigned automatically
