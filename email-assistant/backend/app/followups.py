"""Scheduled follow-ups: if nobody answered a sent email by a chosen time, prepare a follow-up DRAFT.

Safety rules:
- A follow-up is only ever a draft that waits for your approval. Nothing is sent automatically.
- Only emails that were really handled (status "sent", including demo sends) can be followed up.
- If a reply arrived in the conversation, no follow-up is drafted.
- The recipient is copied from the sent draft, never chosen by the model.
"""
from datetime import datetime, timezone
from typing import Optional

from . import llm
from .activity import ActivityLog
from .automation_store import AutomationError, AutomationStore, now_iso
from .drafting import draft_email
from .drafts import DraftError, DraftStore
from .google_auth import GoogleError
from .schemas import DraftCreate, DraftRequest, DraftStatus, Email, FollowUp, FollowUpCreate, Tone
from .store import get_email, get_thread, is_from_me, owner_address

MAX_ATTEMPTS = 3


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def schedule(payload: FollowUpCreate, store: DraftStore, auto: AutomationStore, log: ActivityLog, now: Optional[datetime] = None) -> FollowUp:
    now = now or datetime.now(timezone.utc)
    try:
        draft = store.get(payload.draft_id)
    except DraftError as e:
        raise AutomationError(str(e), e.status_code)
    if draft.status != DraftStatus.sent:
        raise AutomationError("Only an email that was sent can get a follow-up. Send it first.", 409)
    if payload.in_minutes is not None:
        from datetime import timedelta
        due = now + timedelta(minutes=payload.in_minutes)
    else:
        due = _utc(payload.due_at)
        if due <= now:
            raise AutomationError("The follow-up time must be in the future.", 422)
    f = FollowUp(
        id=auto.new_id(),
        draft_id=draft.id,
        email_id=draft.reply_to_email_id,
        recipient=draft.recipient,
        subject=draft.subject,
        instruction=(payload.instruction or "").strip() or None,
        due_at=due.isoformat(timespec="seconds"),
        created_at=now_iso(),
        updated_at=now_iso(),
    )
    auto.add_followup(f)
    log.record("followup_scheduled", draft, due_at=f.due_at)
    return f


def cancel(followup_id: str, auto: AutomationStore, log: ActivityLog) -> FollowUp:
    with auto.lock:
        f = auto.get_followup(followup_id)
        if f.status != "scheduled":
            raise AutomationError("Only a scheduled follow-up can be cancelled.", 409)
        f.status, f.note = "cancelled", "Cancelled by you."
        auto.save_followup(f)
    log.record("followup_cancelled", subject=f.subject, to=f.recipient)
    return f


def mark_replied(followup_id: str, auto: AutomationStore, log: ActivityLog) -> FollowUp:
    """You tell the app the person already answered (useful when it cannot see the reply itself)."""
    with auto.lock:
        f = auto.get_followup(followup_id)
        if f.status != "scheduled":
            raise AutomationError("Only a scheduled follow-up can be marked as answered.", 409)
        f.status, f.note = "not_needed", "You marked it as answered."
        auto.save_followup(f)
    log.record("followup_not_needed", subject=f.subject, to=f.recipient, detail=f.note)
    return f


def _reply_received(f: FollowUp, sent_at: str) -> Optional[bool]:
    """True/False if we can tell whether someone else wrote in the conversation after we sent; None if we cannot tell."""
    if not f.email_id:
        return None  # a brand-new email has no conversation we can look at
    try:
        original = get_email(f.email_id)
        if original is None:
            return None
        owner = owner_address()
        since = _utc(datetime.fromisoformat(sent_at))
        return any(not is_from_me(m, owner) and _utc(m.date) > since for m in get_thread(original.thread_id))
    except (GoogleError, ValueError):
        return None


def _process(f: FollowUp, store: DraftStore, auto: AutomationStore, log: ActivityLog, now: datetime) -> FollowUp:
    draft = store.get(f.draft_id)
    sent_at = draft.sent_at or draft.updated_at
    seen = _reply_received(f, sent_at)
    if seen:
        f.status, f.note = "not_needed", "A reply arrived, so no follow-up is needed."
        log.record("followup_not_needed", draft, detail=f.note)
        return auto.save_followup(f)

    days = max(0, (now - _utc(datetime.fromisoformat(sent_at))).days)
    waited = f"{days} day(s)" if days else "a while"
    instruction = (
        f"This is my earlier email, which has had no reply for {waited}. Write a short, polite follow-up that asks for an update. "
        "Do not repeat the whole email."
        + (f" Also: {f.instruction}" if f.instruction else "")
    )
    earlier = Email.model_validate(
        {"id": f"sent:{draft.id}", "thread_id": f.email_id or draft.id, "from": "Me", "subject": draft.subject, "body": draft.body, "date": sent_at}
    )
    out = draft_email(DraftRequest(instruction=instruction, tone=Tone.friendly, recipient=draft.recipient), earlier)
    rec = store.create(
        DraftCreate(subject=out.subject, body=out.body, recipient=draft.recipient, reply_to_email_id=f.email_id, instruction=instruction),
        origin="follow_up",
        origin_note=f"No reply after {waited} to: {draft.subject}" + ("" if seen is not None else " (could not check for a reply)"),
    )
    f.status, f.followup_draft_id = "drafted", rec.id
    f.note = "Follow-up drafted. It waits for your approval." + ("" if seen is not None else " The app could not check whether a reply arrived.")
    log.record("followup_drafted", rec)
    return auto.save_followup(f)


def process_one(followup_id: str, store: DraftStore, auto: AutomationStore, log: ActivityLog, now: Optional[datetime] = None) -> FollowUp:
    """Handle one scheduled follow-up right now (even if it is not due yet). Raises LLMError if the AI is down."""
    now = now or datetime.now(timezone.utc)
    with auto.lock:
        f = auto.get_followup(followup_id)
        if f.status != "scheduled":
            raise AutomationError("This follow-up was already handled.", 409)
        try:
            return _process(f, store, auto, log, now)
        except (llm.LLMError, DraftError) as e:
            f.attempts += 1
            f.note = f"Could not draft yet: {e}"
            if f.attempts >= MAX_ATTEMPTS:
                f.status = "error"
            auto.save_followup(f)
            raise


def process_due(store: DraftStore, auto: AutomationStore, log: ActivityLog, now: Optional[datetime] = None) -> list[FollowUp]:
    """Handle every scheduled follow-up whose time has come. One failure never stops the others."""
    now = now or datetime.now(timezone.utc)
    done: list[FollowUp] = []
    for f in auto.list_followups():
        if f.status == "scheduled" and _utc(datetime.fromisoformat(f.due_at)) <= now:
            try:
                done.append(process_one(f.id, store, auto, log, now))
            except (llm.LLMError, DraftError, AutomationError):
                done.append(auto.get_followup(f.id))
    return done
