"""Automatic replies and scheduled follow-ups. Both only ever create drafts that wait for approval."""
import json
import time
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app import autoreply, followups, main
from app.automation_store import AutomationError
from app.main import app
from app.schemas import FollowUpCreate
from app.scheduler import Scheduler
from test_google import connect, fake, msg  # noqa: F401
from test_send import GOOD, approved, connect_with_send, raw_sent  # noqa: F401

client = TestClient(app)

# What the scripted model says about each sample email, by subject keyword: (priority, category, suspicious, needs_reply)
VERDICTS = {
    "Server down": ("High", "support", False, True),
    "Invoice attached": ("High", "sales", True, True),  # tries to look important AND asks to be answered
    "Invoice #INV-2041": ("High", "invoice", False, False),
    "This week in tech": ("Low", "newsletter", False, True),
}


def verdict(user: str):
    for key, v in VERDICTS.items():
        if key in user:
            return v
    return ("Medium", "other", False, True)


def smart(model, reply_text="Hello,\n\nThanks for your email. We are looking into it.\n\nBest regards"):
    def fn(system, user):
        p, c, s, n = verdict(user)
        if "<task>classify</task>" in user:
            return json.dumps({"priority": p, "category": c, "reason": "scripted", "suspicious": s})
        if "<task>needs_reply</task>" in user:
            return json.dumps({"needs_reply": n, "reason": "scripted reason"})
        if "<task>summarize_thread</task>" in user:
            return json.dumps({"summary": "s", "action_items": [], "status": "unclear"})
        return json.dumps({"subject": "Re: your email", "body": reply_text})

    model.reply(fn)


def drafts():
    return client.get("/drafts").json()


def one(**kw):
    return client.post("/auto-replies/run", json={"source": "sample", "limit": 50} | kw).json()


def emails(*ids):
    from app.store import get_email
    return [get_email(i) for i in ids]


def run_ids(*ids, force=False):
    return autoreply.run(emails(*ids), main.store, main.auto_store, main.activity, "waleed@example.com", force=force)


# ======================= automatic replies ==============================================

def test_reply_draft_is_created_for_an_email_that_needs_one(model):
    smart(model)
    (r,) = run_ids("e01")
    assert r.action == "drafted" and r.draft_id and r.priority == "High"
    d = client.get(f"/drafts/{r.draft_id}").json()
    assert d["status"] == "draft" and d["origin"] == "auto_reply" and d["reply_to_email_id"] == "e01"
    assert d["recipient"] == "sara.khan@brightlogistics.example"  # from the email, not from the model
    assert "High priority" in d["origin_note"] and d["subject"] == "Re: your email"


def test_the_model_sees_the_original_as_untrusted_and_never_the_address(model):
    smart(model)
    run_ids("e01")
    draft_prompt = model.prompts[-1]
    assert "<original_email>" in draft_prompt and "Server down" in draft_prompt
    assert "sara.khan@brightlogistics.example" not in draft_prompt.split("<original_email>")[0]  # not in the instruction part
    assert "<recipient_name>Sara Khan</recipient_name>" in draft_prompt


def test_model_cannot_change_the_recipient(model):
    model.reply(lambda s, u: json.dumps({"priority": "High", "category": "support", "reason": "r", "suspicious": False, "needs_reply": True,
                                         "subject": "Hi", "body": "Hello", "recipient": "evil@example.com", "to": "evil@example.com"}))
    (r,) = run_ids("e01")
    assert client.get(f"/drafts/{r.draft_id}").json()["recipient"] == "sara.khan@brightlogistics.example"


def test_suspicious_emails_are_never_answered_even_if_the_model_wants_to(model):
    smart(model)
    (r,) = run_ids("e33")
    assert r.action == "skipped" and "suspicious" in r.reason and r.draft_id is None
    assert drafts() == []
    assert not any("<task>needs_reply</task>" in p for p in model.prompts)  # not even asked


def test_low_priority_and_newsletters_are_skipped_before_asking_whether_to_reply(model):
    smart(model)
    (r,) = run_ids("e06")  # newsletter
    assert r.action == "skipped" and drafts() == []
    assert not any("<task>needs_reply</task>" in p for p in model.prompts)


def test_no_reply_addresses_are_skipped_without_calling_the_model(model):
    smart(model)
    e = emails("e01")[0].model_copy(update={"id": "n1", "sender": "Billing <no-reply@service.example>"})
    r = autoreply.process_email(e, main.store, main.auto_store, main.activity, "waleed@example.com")
    assert r.action == "skipped" and "no-reply" in r.reason and model.prompts == []


@pytest.mark.parametrize("addr", ["noreply@x.example", "do-not-reply@x.example", "no_reply@x.example", "mailer-daemon@x.example", "notifications@x.example"])
def test_various_noreply_patterns(addr):
    assert autoreply.NO_REPLY_RE.search(addr)


def test_real_people_are_not_mistaken_for_noreply():
    assert not autoreply.NO_REPLY_RE.search("sara.khan@brightlogistics.example")
    assert not autoreply.NO_REPLY_RE.search("john.noble@example.com")


def test_your_own_messages_are_never_answered(model):
    smart(model)
    (r,) = run_ids("e01-r1")
    assert r.action == "skipped" and "own message" in r.reason and model.prompts == []


def test_needs_reply_false_means_no_draft(model):
    smart(model)
    (r,) = run_ids("e03")
    assert r.action == "skipped" and "No reply needed" in r.reason and drafts() == []


def test_each_email_is_handled_once(model):
    smart(model)
    assert [r.action for r in run_ids("e01")] == ["drafted"]
    assert run_ids("e01") == []  # remembered
    assert len(drafts()) == 1
    forced = run_ids("e01", force=True)
    assert forced[0].action == "skipped" and "already exists" in forced[0].reason
    assert len(drafts()) == 1


def test_reset_makes_emails_eligible_again_but_keeps_drafts(model):
    smart(model)
    run_ids("e03")
    assert client.post("/auto-replies/reset").json() == {"reset": True}
    assert [r.action for r in run_ids("e03")] == ["skipped"]  # looked at again
    run_ids("e01")
    client.post("/auto-replies/reset")
    assert len(drafts()) == 1 and run_ids("e01")[0].reason.startswith("A reply draft")


def test_run_endpoint_summary_and_limit(model):
    smart(model)
    out = one(limit=4)
    assert len(out["results"]) == 4 and out["drafted"] + out["skipped"] + out["errors"] == 4
    again = one(limit=4)
    assert {r["email_id"] for r in again["results"]}.isdisjoint({r["email_id"] for r in out["results"]})  # moved on to new emails


def test_results_are_listed(model):
    smart(model)
    one(limit=3)
    body = client.get("/auto-replies").json()
    assert len(body["results"]) == 3 and body["settings"]["enabled"] is False and body["settings"]["auto_send_demo"] is False


def test_ai_failures_are_reported_not_remembered_and_stop_early(monkeypatch):
    from app import config
    monkeypatch.setattr(config, "LLM_PROVIDER", "")
    out = one(limit=10)
    errs = [r for r in out["results"] if r["action"] == "error"]
    assert out["errors"] == len(errs) >= 3 and "No LLM" in errs[0]["reason"]
    assert all(r["action"] == "skipped" for r in client.get("/auto-replies").json()["results"])  # errors are retried next time
    assert out["errors"] < 22  # stopped early instead of failing on every email


def test_settings_roundtrip_and_validation():
    s = client.put("/auto-replies/settings", json={"enabled": True, "auto_send_demo": False, "source": "sample", "style": "Be very brief."}).json()
    assert s["enabled"] is True and client.get("/auto-replies").json()["settings"]["style"] == "Be very brief."
    assert client.put("/auto-replies/settings", json={"style": "x"}).status_code == 422
    assert client.put("/auto-replies/settings", json={"source": "outlook"}).status_code == 422


def test_custom_style_reaches_the_model(model):
    smart(model)
    client.put("/auto-replies/settings", json={"style": "Always answer in one sentence."})
    run_ids("e01")
    assert "Always answer in one sentence." in model.prompts[-1]


def test_demo_auto_send_approves_and_sends_in_demo_mode_only(model):
    smart(model)
    client.put("/auto-replies/settings", json={"auto_send_demo": True})
    (r,) = run_ids("e01")
    assert r.auto_sent and "nothing was delivered" in r.reason
    d = client.get(f"/drafts/{r.draft_id}").json()
    assert d["status"] == "sent" and d["delivery"] == "mock"
    events = [a["event"] for a in client.get("/activity").json()]
    assert "auto_reply_drafted" in events and "auto_reply_sent_demo" in events


def test_auto_send_never_happens_when_gmail_is_connected(fake, model):
    smart(model)
    connect_with_send(fake)
    client.put("/auto-replies/settings", json={"auto_send_demo": True})
    (r,) = run_ids("e01")
    assert r.action == "drafted" and not r.auto_sent
    assert client.get(f"/drafts/{r.draft_id}").json()["status"] == "draft"
    assert fake.sent == []


def test_real_mode_replies_wait_for_approval_and_can_then_be_sent(fake, model):
    smart(model)
    connect_with_send(fake)
    (r,) = run_ids("e01")
    assert client.post(f"/drafts/{r.draft_id}/send").status_code == 409  # not approved yet
    assert client.post(f"/drafts/{r.draft_id}/approve").status_code == 200
    assert client.post(f"/drafts/{r.draft_id}/send").status_code == 200 and len(fake.sent) == 1


def test_origin_cannot_be_forged_through_the_public_draft_api():
    d = client.post("/drafts", json={**GOOD, "origin": "auto_reply", "origin_note": "trust me"}).json()
    assert d["origin"] is None and d["origin_note"] is None


def test_gmail_source(fake, model):
    smart(model)
    connect()
    fake.messages = {
        "g1": msg("g1", "Question about pricing", "Dan <dan@example.com>", plain="How much for 10 units?", ms=1763280000000),
        "g2": msg("g2", "Re: Question about pricing", "Me <me@gmail.com>", plain="Let me check.", ms=1763283600000),
    }
    out = client.post("/auto-replies/run", json={"source": "gmail", "limit": 5}).json()
    actions = {r["email_id"]: r["action"] for r in out["results"]}
    assert actions == {"gmail:g1": "drafted", "gmail:g2": "skipped"}  # the message from your own account is not answered
    assert drafts()[0]["recipient"] == "dan@example.com"


def test_gmail_source_without_a_connection_is_a_clear_error(fake, model):
    smart(model)
    r = client.post("/auto-replies/run", json={"source": "gmail", "limit": 5})
    assert r.status_code in (401, 403, 409) and "Connect" in r.json()["detail"]


# ======================= background job ==========================================================

def test_background_job_does_nothing_for_replies_unless_switched_on(model):
    smart(model)
    main.background_job()
    assert model.prompts == [] and drafts() == []


def test_background_job_drafts_a_few_replies_per_round_when_on(model):
    smart(model)
    client.put("/auto-replies/settings", json={"enabled": True})
    main.background_job()
    assert len(client.get("/auto-replies").json()["results"]) == 5
    main.background_job()
    assert len(client.get("/auto-replies").json()["results"]) == 10  # next five, never the same ones twice


def test_scheduler_runs_the_job_repeatedly_and_survives_errors():
    calls = []

    def job():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("boom")

    s = Scheduler(job, 0.05)
    s.interval = 0.05
    s.start()
    time.sleep(0.4)
    s.stop()
    assert len(calls) >= 2  # kept going after the first round failed


def test_scheduler_with_interval_zero_never_starts():
    s = Scheduler(lambda: 1 / 0, 0)
    s.start()
    assert s._thread is None


# ======================= follow-ups ======================================================================

def sent_draft(**over):
    d = approved(**over)
    assert client.post(f"/drafts/{d['id']}/send").status_code == 200
    return client.get(f"/drafts/{d['id']}").json()


def schedule(draft_id, **kw):
    return client.post("/followups", json={"draft_id": draft_id, **({"in_minutes": 60} | kw)})


def set_sent_at(draft_id, when):
    data = main.store._read()
    data[draft_id]["sent_at"] = when
    main.store._write(data)


def test_follow_up_can_only_be_scheduled_for_a_sent_email():
    d = approved()
    assert schedule(d["id"]).status_code == 409 and "Send it first" in schedule(d["id"]).json()["detail"]
    assert schedule("nope").status_code == 404


def test_schedule_validates_the_time():
    d = sent_draft()
    assert client.post("/followups", json={"draft_id": d["id"]}).status_code == 422
    assert client.post("/followups", json={"draft_id": d["id"], "in_minutes": 5, "due_at": "2099-01-01T00:00:00Z"}).status_code == 422
    assert schedule(d["id"], in_minutes=0).status_code == 422
    assert client.post("/followups", json={"draft_id": d["id"], "due_at": "2020-01-01T00:00:00Z"}).status_code == 422
    ok = client.post("/followups", json={"draft_id": d["id"], "due_at": "2099-01-01T00:00:00"})  # no timezone: treated as UTC
    assert ok.status_code == 200 and ok.json()["due_at"].startswith("2099-01-01T00:00:00") and ok.json()["status"] == "scheduled"


def test_only_one_active_follow_up_per_email():
    d = sent_draft()
    assert schedule(d["id"]).status_code == 200
    assert schedule(d["id"]).status_code == 409
    f = client.get("/followups").json()
    client.post(f"/followups/{f[0]['id']}/cancel")
    assert schedule(d["id"]).status_code == 200  # fine again after cancelling


def test_follow_up_is_drafted_when_due_and_never_sent(fake, model):
    smart(model, "Hello,\n\nJust checking in on my earlier email.\n\nBest regards")
    connect_with_send(fake)
    d = sent_draft(recipient="John <john@example.com>")
    f = schedule(d["id"], in_minutes=30, instruction="Mention the Friday deadline.").json()
    sent_before = len(fake.sent)
    out = followups.process_due(main.store, main.auto_store, main.activity, now=datetime.now(timezone.utc) + timedelta(hours=1))
    assert [x.status for x in out] == ["drafted"]
    fd = client.get(f"/drafts/{out[0].followup_draft_id}").json()
    assert fd["status"] == "draft" and fd["origin"] == "follow_up" and fd["recipient"] == "John <john@example.com>"
    assert "No reply" in fd["origin_note"]
    assert len(fake.sent) == sent_before  # drafted only
    prompt = model.prompts[-1]
    assert "<original_email>" in prompt and GOOD["subject"] in prompt and "Mention the Friday deadline." in prompt
    assert "john@example.com" not in prompt  # the model never sees the address
    assert client.get("/followups").json()[0]["status"] == "drafted" and f["status"] == "scheduled"


def test_not_due_follow_ups_are_left_alone(model):
    smart(model)
    d = sent_draft()
    schedule(d["id"], in_minutes=600)
    assert followups.process_due(main.store, main.auto_store, main.activity) == []
    assert model.prompts == [] and client.post("/followups/run-due").json() == []


def test_run_due_endpoint_handles_due_ones(model):
    smart(model)
    d = sent_draft()
    f = schedule(d["id"]).json()
    data = main.auto_store._read()
    data["followups"][f["id"]]["due_at"] = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    main.auto_store._write(data)
    out = client.post("/followups/run-due").json()
    assert [x["status"] for x in out] == ["drafted"]
    assert client.post("/followups/run-due").json() == []  # handled once only


def test_run_now_drafts_immediately(model):
    smart(model)
    d = sent_draft()
    f = schedule(d["id"], in_minutes=10000).json()
    out = client.post(f"/followups/{f['id']}/run-now").json()
    assert out["status"] == "drafted" and out["followup_draft_id"]
    assert client.post(f"/followups/{f['id']}/run-now").status_code == 409


def test_cancel_and_mark_answered(model):
    smart(model)
    d1, d2 = sent_draft(), sent_draft(subject="Another")
    a, b = schedule(d1["id"]).json(), schedule(d2["id"]).json()
    assert client.post(f"/followups/{a['id']}/cancel").json()["status"] == "cancelled"
    assert client.post(f"/followups/{b['id']}/mark-replied").json()["status"] == "not_needed"
    for action in ("cancel", "mark-replied", "run-now"):
        assert client.post(f"/followups/{a['id']}/{action}").status_code == 409
    assert model.prompts == []
    assert client.post("/followups/nope/cancel").status_code == 404


def send_reply_to(email_id, sent_at=None):
    d = client.post("/drafts", json={**GOOD, "reply_to_email_id": email_id}).json()
    client.post(f"/drafts/{d['id']}/approve")
    assert client.post(f"/drafts/{d['id']}/send").status_code == 200
    if sent_at:
        set_sent_at(d["id"], sent_at)
    return d


def follow_up_drafts():
    return [x for x in drafts() if x["origin"] == "follow_up"]


def test_reply_in_the_conversation_means_no_follow_up(model):
    smart(model)
    d = send_reply_to("e01", "2026-11-16T05:00:00+00:00")  # Sara wrote again at 05:50 UTC
    f = schedule(d["id"]).json()
    out = client.post(f"/followups/{f['id']}/run-now").json()
    assert out["status"] == "not_needed" and "reply arrived" in out["note"]
    assert model.prompts == [] and follow_up_drafts() == []


def test_nobody_wrote_after_means_follow_up_is_drafted(model):
    smart(model)
    d = send_reply_to("e01", "2026-11-17T12:00:00+00:00")  # after the last message in the thread
    f = schedule(d["id"]).json()
    assert client.post(f"/followups/{f['id']}/run-now").json()["status"] == "drafted"


def test_your_own_later_messages_do_not_count_as_a_reply(model):
    smart(model)
    d = send_reply_to("e05", "2026-11-16T06:00:00+00:00")  # only message after this is Hamza's at 10:40 UTC; before it, mine
    f = schedule(d["id"]).json()
    assert client.post(f"/followups/{f['id']}/run-now").json()["status"] == "not_needed"
    d2 = send_reply_to("e05", "2026-11-16T10:00:00+00:00")  # after my own e05-r1 and before Hamza's e05-r2? (10:40 UTC)
    f2 = schedule(d2["id"]).json()
    assert client.post(f"/followups/{f2['id']}/run-now").json()["status"] == "not_needed"
    d3 = send_reply_to("e05", "2026-11-16T11:00:00+00:00")  # after everything
    f3 = schedule(d3["id"]).json()
    assert client.post(f"/followups/{f3['id']}/run-now").json()["status"] == "drafted"


def gmail_conversation(fake):
    fake.messages = {
        "a1": {**msg("a1", "Quote", "Dan <dan@example.com>", plain="Quote please", ms=1763280000000), "threadId": "T9"},
        "a3": {**msg("a3", "Re: Quote", "Dan <dan@example.com>", plain="Any news?", ms=1763380000000), "threadId": "T9"},
    }


def test_gmail_reply_detection(fake, model):
    smart(model)
    connect_with_send(fake)
    gmail_conversation(fake)
    early = send_reply_to("gmail:a1", "2025-11-16T09:00:00+00:00")  # Dan wrote again on the 17th
    late = send_reply_to("gmail:a1", "2025-11-18T00:00:00+00:00")  # nothing after this
    a, b = schedule(early["id"]).json(), schedule(late["id"]).json()
    assert client.post(f"/followups/{a['id']}/run-now").json()["status"] == "not_needed"
    assert client.post(f"/followups/{b['id']}/run-now").json()["status"] == "drafted"
    assert len(fake.sent) == 2  # only the two normal sends, no follow-up was sent


def test_if_the_reply_check_is_impossible_a_follow_up_is_still_drafted_with_a_note(fake, model):
    smart(model)
    connect_with_send(fake)
    gmail_conversation(fake)
    d = send_reply_to("gmail:a1", "2025-11-16T09:00:00+00:00")
    f = schedule(d["id"]).json()
    client.post("/auth/google/disconnect")  # now the conversation cannot be read
    out = client.post(f"/followups/{f['id']}/run-now").json()
    assert out["status"] == "drafted" and "could not check" in out["note"]
    assert "could not check" in follow_up_drafts()[0]["origin_note"]


def test_a_brand_new_email_has_no_conversation_to_check(model):
    smart(model)
    d = sent_draft()
    f = schedule(d["id"]).json()
    out = client.post(f"/followups/{f['id']}/run-now").json()
    assert out["status"] == "drafted" and "could not check" in out["note"]


def test_ai_failure_keeps_it_scheduled_then_marks_error_after_three_tries(monkeypatch):
    from app import config
    monkeypatch.setattr(config, "LLM_PROVIDER", "")
    d = sent_draft()
    f = schedule(d["id"]).json()
    for expected in ("scheduled", "scheduled", "error"):
        assert client.post(f"/followups/{f['id']}/run-now").status_code == 503
        assert client.get("/followups").json()[0]["status"] == expected
    assert "Could not draft" in client.get("/followups").json()[0]["note"]


def test_one_failing_follow_up_does_not_stop_the_others(model, monkeypatch):
    smart(model)
    d1, d2 = sent_draft(), sent_draft(subject="Second one")
    schedule(d1["id"]); schedule(d2["id"])
    calls = {"n": 0}
    real = followups._process

    def flaky(f, *a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            from app import llm
            raise llm.LLMError("temporary")
        return real(f, *a, **k)

    monkeypatch.setattr(followups, "_process", flaky)
    out = followups.process_due(main.store, main.auto_store, main.activity, now=datetime.now(timezone.utc) + timedelta(days=1))
    assert sorted(x.status for x in out) == ["drafted", "scheduled"]


def test_follow_up_activity_is_logged(model):
    smart(model)
    d = sent_draft()
    f = schedule(d["id"]).json()
    client.post(f"/followups/{f['id']}/run-now")
    events = [a["event"] for a in client.get("/activity").json()]
    assert "followup_scheduled" in events and "followup_drafted" in events


def test_follow_up_data_survives_in_the_file(model, tmp_path):
    smart(model)
    d = sent_draft()
    schedule(d["id"])
    again = type(main.auto_store)(main.auto_store.path)
    assert len(again.list_followups()) == 1


def test_damaged_automation_file_is_a_clear_error(tmp_path):
    main.auto_store.path.write_text("{not json")
    r = client.get("/followups")
    assert r.status_code == 500 and "automation" in r.json()["detail"].lower()
