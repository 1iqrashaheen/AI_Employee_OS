from typing import Literal, Optional
from urllib.parse import urlencode

from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

from contextlib import asynccontextmanager

from . import autoreply, config, followups, gmail, google_auth, llm, sender, threads
from .activity import ActivityLog
from .analysis import EmptyEmailError, classify_email, summarize_email
from .automation_store import AutomationError, AutomationStore
from .drafting import draft_email
from .drafts import DraftError, DraftStore
from .google_auth import GoogleError
from .scheduler import Scheduler
from .schemas import (
    AnalyzeRequest,
    AutoReplySettings,
    ClassifyResult,
    DraftContent,
    DraftCreate,
    DraftRecord,
    DraftRequest,
    DraftResponse,
    Email,
    FollowUp,
    FollowUpCreate,
    SummaryResult,
    ThreadRequest,
    ThreadSummary,
)
from .store import get_email, get_thread, load_emails, owner_address

@asynccontextmanager
async def lifespan(_: FastAPI):
    """Starts the background job (due follow-ups, automatic reply drafts) while the server runs."""
    scheduler = Scheduler(lambda: background_job(), config.SCHEDULER_INTERVAL_SECONDS)
    scheduler.start()
    yield
    scheduler.stop()


app = FastAPI(title="AI Email Assistant", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[config.FRONTEND_ORIGIN],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def reject_foreign_origins(request: Request, call_next):
    """Another website must not be able to trigger approve/send/disconnect through the user's browser."""
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin and origin != config.FRONTEND_ORIGIN.rstrip("/"):
        return JSONResponse(status_code=403, content={"detail": "Requests from this origin are not allowed."})
    return await call_next(request)


@app.exception_handler(GoogleError)
async def google_error_handler(_: Request, exc: GoogleError):
    """Gmail and Google sign-in problems become a clear message the screen can show."""
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc), "code": exc.code})


@app.get("/health")
def health():
    connected = google_auth.status()["connected"]
    return {
        "status": "ok",
        "mode": "gmail" if connected else "sample",
        "google_configured": google_auth.is_configured(),
        "google_connected": connected,
        "llm_configured": llm.is_configured(),
        "send_mode": sender.send_mode(),  # mock (demo) | needs_permission (connected, read-only) | real
    }


@app.post("/draft", response_model=DraftResponse)
def create_draft(req: DraftRequest):
    """Turn a short instruction into a draft. Never sends anything."""
    original = None
    if req.reply_to_email_id:
        original = get_email(req.reply_to_email_id)
        if original is None:
            raise HTTPException(status_code=404, detail="Email to reply to was not found")
    try:
        return draft_email(req, original)
    except llm.LLMError as e:
        raise HTTPException(status_code=503, detail=str(e))


def _resolve(req: AnalyzeRequest) -> AnalyzeRequest:
    """If an email_id is given, load that stored email; otherwise use the pasted text."""
    if req.email_id:
        email = get_email(req.email_id)
        if email is None:
            raise HTTPException(status_code=404, detail="Email not found")
        return AnalyzeRequest(subject=email.subject, body=email.body, sender=email.sender)
    return req


def _run(fn, req: AnalyzeRequest):
    try:
        return fn(_resolve(req))
    except EmptyEmailError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except llm.LLMError as e:
        raise HTTPException(status_code=503, detail=str(e))


@app.post("/summarize", response_model=SummaryResult)
def summarize(req: AnalyzeRequest):
    """Short summary plus action items. Read-only: changes nothing."""
    return _run(summarize_email, req)


def _thread_for(req: ThreadRequest):
    thread_id = req.thread_id
    if not thread_id:
        if not req.email_id:
            raise HTTPException(status_code=422, detail="Give an email_id or a thread_id.")
        email = get_email(req.email_id)
        if email is None:
            raise HTTPException(status_code=404, detail="Email not found")
        thread_id = email.thread_id
    msgs = get_thread(thread_id)
    if not msgs:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return thread_id, msgs


@app.post("/summarize/thread", response_model=ThreadSummary)
def summarize_conversation(req: ThreadRequest):
    """Summary of a whole conversation: how it developed, what is still open, who has to act next. Read-only."""
    thread_id, msgs = _thread_for(req)
    try:
        return threads.summarize_thread(thread_id, msgs, owner_address())
    except EmptyEmailError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except llm.LLMError as e:
        raise HTTPException(status_code=503, detail=str(e))


@app.post("/classify", response_model=ClassifyResult)
def classify(req: AnalyzeRequest):
    """Priority (High/Medium/Low), category, reason, and a suspicious flag. Read-only."""
    return _run(classify_email, req)


store = DraftStore(config.DRAFTS_FILE)
activity = ActivityLog(config.ACTIVITY_FILE)


def _call(fn, *args):
    try:
        return fn(*args)
    except DraftError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))


@app.get("/drafts", response_model=list[DraftRecord])
def list_drafts():
    return _call(lambda: store.list())


@app.post("/drafts", response_model=DraftRecord)
def save_draft(payload: DraftCreate):
    """Save a draft (for example the one /draft just generated). Does not send anything."""
    if payload.reply_to_email_id and get_email(payload.reply_to_email_id) is None:
        raise HTTPException(status_code=404, detail="Email to reply to was not found")
    return _call(lambda: store.create(payload))


@app.get("/drafts/{draft_id}", response_model=DraftRecord)
def read_draft(draft_id: str):
    return _call(lambda: store.get(draft_id))


@app.put("/drafts/{draft_id}", response_model=DraftRecord)
def edit_draft(draft_id: str, payload: DraftContent):
    """Edit a draft. Editing an approved draft revokes its approval."""
    return _call(lambda: store.update(draft_id, payload))


@app.post("/drafts/{draft_id}/approve", response_model=DraftRecord)
def approve_draft(draft_id: str):
    """The explicit human approval step. Needs a valid recipient, subject and body."""
    rec = _call(lambda: store.approve(draft_id))
    activity.record("approved", rec)
    return rec


@app.post("/drafts/{draft_id}/revoke-approval", response_model=DraftRecord)
def revoke_draft_approval(draft_id: str):
    rec = _call(lambda: store.revoke(draft_id))
    activity.record("approval_revoked", rec)
    return rec


@app.post("/drafts/{draft_id}/send", response_model=DraftRecord)
def send_draft(draft_id: str):
    """Send an approved draft. Refuses anything that is not approved. Demo when no Gmail is connected."""
    return _call(lambda: sender.send(store, activity, draft_id))


@app.get("/activity")
def read_activity(limit: int = Query(50, ge=1, le=200)):
    """What the app did with your email account (approvals, sends, connections). Never includes email bodies."""
    return activity.recent(limit)


@app.get("/auth/status")
def auth_status():
    """Is Google set up, and is an account connected? Never includes any token."""
    return google_auth.status()


@app.post("/auth/google/login")
def google_login(send: bool = False):
    """Start connecting Gmail (read-only). With ?send=true it also asks for the permission to send email."""
    return {"url": google_auth.start_login(allow_send=send)}


@app.get("/auth/google/callback")
def google_callback(code: Optional[str] = None, state: Optional[str] = None, error: Optional[str] = None):
    """Google sends the user back here. We finish the login, then return them to the app."""
    back = config.FRONTEND_ORIGIN.rstrip("/") + "/"
    if error:  # for example access_denied: the user pressed Cancel
        return RedirectResponse(back + "?" + urlencode({"google": "denied"}))
    try:
        if not code or not state:
            raise GoogleError("Google did not send back a sign-in code. Please try connecting again.", 400, "bad_callback")
        _, wanted_send = google_auth.finish_login(code, state)
    except GoogleError as e:
        return RedirectResponse(back + "?" + urlencode({"google": "error", "reason": str(e)}))
    gmail.clear_cache()
    activity.record("send_permission_granted" if wanted_send else "gmail_connected", account=google_auth.status()["email"])
    return RedirectResponse(back + "?" + urlencode({"google": "send_enabled" if wanted_send else "connected"}))


@app.post("/auth/google/disconnect")
def google_disconnect():
    """Forget the Google account (and revoke the permission at Google)."""
    who = google_auth.status()["email"]
    revoked = google_auth.disconnect()
    gmail.clear_cache()
    activity.record("gmail_disconnected", account=who)
    return {"disconnected": True, "revoked_at_google": revoked}


@app.get("/emails", response_model=list[Email], response_model_by_alias=True, response_model_exclude={"__all__": {"expected"}})
def list_emails(source: Literal["sample", "gmail"] = "sample", limit: int = Query(20, ge=1, le=gmail.MAX_LIMIT)):
    """Sample emails by default. source=gmail returns the newest real inbox emails (needs a connection)."""
    if source == "gmail":
        return gmail.list_inbox(limit)
    return load_emails()


@app.get("/emails/{email_id}/thread", response_model=list[Email], response_model_by_alias=True, response_model_exclude={"__all__": {"expected"}})
def read_conversation(email_id: str):
    """All messages in the same conversation as this email, oldest first."""
    return _thread_for(ThreadRequest(email_id=email_id))[1]


@app.get("/emails/{email_id}", response_model=Email, response_model_by_alias=True, response_model_exclude={"expected"})
def read_email(email_id: str):
    email = get_email(email_id)
    if email is None:
        raise HTTPException(status_code=404, detail="Email not found")
    return email


# ---- automatic replies and scheduled follow-ups -------------------------------------------------
# Both only ever create DRAFTS. Nothing is sent without the approval step (the one exception is the
# demo-mode "auto_send_demo" switch, which delivers nothing).
auto_store = AutomationStore(config.AUTOMATION_FILE)


def _automation(fn, *args):
    try:
        return fn(*args)
    except AutomationError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))


class AutoRunRequest(BaseModel):
    source: Literal["sample", "gmail"] = "sample"
    limit: int = Field(default=10, ge=1, le=autoreply.MAX_PER_RUN)
    force: bool = False  # look at emails again even if they were handled before


def _inbox_for(source: str, limit: int) -> list[Email]:
    if source == "gmail":
        return gmail.list_inbox(limit)
    return sorted(load_emails(), key=lambda e: e.date, reverse=True)


def _owner_for(source: str):
    return google_auth.status()["email"] if source == "gmail" else config.SAMPLE_OWNER_EMAIL


def run_auto_replies(source: str, limit: int, force: bool = False):
    emails = _inbox_for(source, limit if source == "gmail" else autoreply.MAX_PER_RUN * 10)
    if not force:
        emails = [e for e in emails if auto_store.get_result(e.id) is None]
    return autoreply.run(emails[:limit], store, auto_store, activity, _owner_for(source), force=force)


def background_job() -> None:
    followups.process_due(store, auto_store, activity)
    settings = auto_store.get_settings()
    if settings.enabled and (settings.source == "sample" or google_auth.status()["can_read"]):
        run_auto_replies(settings.source, 5)


@app.get("/auto-replies")
def read_auto_replies():
    """Current settings and what the app decided for each email it looked at."""
    return {"settings": _automation(auto_store.get_settings), "results": _automation(auto_store.list_results, 100)}


@app.put("/auto-replies/settings", response_model=AutoReplySettings)
def change_auto_reply_settings(settings: AutoReplySettings):
    return _automation(auto_store.save_settings, settings)


@app.post("/auto-replies/run")
def run_auto_reply_now(req: AutoRunRequest):
    """Look at the newest emails, and draft a reply for each one that needs it. The drafts wait for your approval."""
    try:
        results = _automation(run_auto_replies, req.source, req.limit, req.force)
    except llm.LLMError as e:
        raise HTTPException(status_code=503, detail=str(e))
    return {
        "results": results,
        "drafted": sum(r.action == "drafted" for r in results),
        "skipped": sum(r.action == "skipped" for r in results),
        "errors": sum(r.action == "error" for r in results),
    }


@app.post("/auto-replies/reset")
def reset_auto_replies():
    """Forget what was decided, so the emails are looked at again next time. Existing drafts are kept."""
    _automation(auto_store.clear_results)
    return {"reset": True}


@app.get("/followups", response_model=list[FollowUp])
def list_followups():
    return _automation(auto_store.list_followups)


@app.post("/followups", response_model=FollowUp)
def schedule_followup(payload: FollowUpCreate):
    """If nobody answers this sent email by the chosen time, a follow-up draft is prepared for you."""
    return _automation(followups.schedule, payload, store, auto_store, activity)


@app.post("/followups/run-due", response_model=list[FollowUp])
def run_due_followups():
    """Handle everything that is due right now (the background job does this every minute)."""
    try:
        return followups.process_due(store, auto_store, activity)
    except AutomationError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))


@app.post("/followups/{followup_id}/cancel", response_model=FollowUp)
def cancel_followup(followup_id: str):
    return _automation(followups.cancel, followup_id, auto_store, activity)


@app.post("/followups/{followup_id}/mark-replied", response_model=FollowUp)
def followup_was_answered(followup_id: str):
    return _automation(followups.mark_replied, followup_id, auto_store, activity)


@app.post("/followups/{followup_id}/run-now", response_model=FollowUp)
def run_followup_now(followup_id: str):
    """Draft this follow-up right now instead of waiting for its time (useful for demos)."""
    try:
        return _automation(followups.process_one, followup_id, store, auto_store, activity)
    except (llm.LLMError, DraftError) as e:
        raise HTTPException(status_code=503 if isinstance(e, llm.LLMError) else e.status_code, detail=str(e))
