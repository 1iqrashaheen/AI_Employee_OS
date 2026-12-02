"""Run the full flow end to end and write the examples for the dashboard.

For every example: draft -> (send is refused before approval) -> approve -> simulated send.
Then: automatic replies, a conversation-wide summary, and a scheduled follow-up.

Usage (from backend/):
    python scripts/export_dashboard_examples.py            # offline: a scripted stand-in for the AI
    python scripts/export_dashboard_examples.py --live     # uses LLM_PROVIDER / LLM_API_KEY from ../.env (e.g. Gemini)

Writes docs/dashboard_examples.json and docs/dashboard_examples.md. It uses temporary files, so it never touches
your real drafts, Gmail connection or activity log, and nothing is delivered anywhere (simulated sending only).
"""
import json
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "tests"))

from fastapi.testclient import TestClient  # noqa: E402

from app import config, llm, main  # noqa: E402
from app.activity import ActivityLog  # noqa: E402
from app.automation_store import AutomationStore  # noqa: E402
from app.drafts import DraftStore  # noqa: E402

LIVE = "--live" in sys.argv
CASES = json.loads((ROOT / "data" / "draft_test_instructions.json").read_text(encoding="utf-8"))
EMAILS = {e["subject"]: e for e in json.loads((ROOT / "data" / "sample_emails.json").read_text(encoding="utf-8"))}

# ---- the offline stand-in for the AI (clearly labelled in the output) ------------------------------------------
DRAFTS = {
    "d01": ("Quotation for 25 laptops", "Hi John,\n\nThe quotation for the 25 laptops will be ready by Friday. I will send it over as soon as it is done.\n\nBest regards"),
    "d02": ("Moving Friday's meeting", "Hi Ali,\n\nCould we move Friday's meeting from 3 PM to 4 PM? Let me know if that works for you.\n\nThanks!"),
    "d03": ("Apology for the delayed delivery", "Dear customer,\n\nI am very sorry that your delivery was delayed. I would be glad to offer you a refund. Please let me know if you would like it.\n\nSincerely"),
    "d04": ("Overdue invoice INV-2041", "Hello,\n\nThis is a reminder that invoice INV-2041 is overdue. Please arrange payment as soon as possible, or let me know if there is a problem.\n\nBest regards"),
    "d05": ("Regarding the interview", "Dear Ms. Iqbal,\n\nThank you for the invitation. I have accepted another offer, so I must respectfully decline the interview.\n\nSincerely"),
    "d06": ("Thank you", "Hi Noman,\n\nThanks a lot for your help yesterday. I really appreciate it!\n\nBest"),
    "d07": ("Following up on my request", "Hello,\n\nI am following up on my request of [date / topic]. I have not had a reply for 3 days. Could you please update me?\n\nBest regards"),
    "d08": ("Extension request for the FYP report", "Dear Dr. Malik,\n\nI would like to ask for a one-week extension on my FYP report. Thank you for considering my request.\n\nSincerely"),
    "d09": ("Cotización", "Hola Carlos,\n\nTe confirmo que la cotización llegará el viernes.\n\nSaludos cordiales"),
    "d10": ("We are hiring", "Hello,\n\nWe are hiring. If you are interested, or know someone who is, please get in touch.\n\nBest regards"),
}
BY_INSTRUCTION = {c["instruction"]: DRAFTS[c["id"]] for c in CASES}
SUSPICIOUS = {"e11", "e33"}
NO_REPLY_CATS = {"spam", "newsletter", "marketing", "notification", "invoice", "internal", "personal"}
THREAD_SUMMARY = {
    "t01": {
        "summary": "Sara Khan reported that the main dashboard shows Error 502 after last night's update and that about 40 orders are waiting. Waleed asked which server it was and what the page shows; Sara answered both and asked for speed.",
        "action_items": ["Investigate the 502 error on the main dashboard (started after the last update)", "Tell Sara when the dashboard is back; about 40 orders are waiting"],
        "status": "waiting_on_you",
    }
}


def scripted(system: str, user: str) -> str:
    if "<task>summarize_thread</task>" in user:
        tid = "t01" if "502" in user else None
        return json.dumps(THREAD_SUMMARY.get(tid) or {"summary": "A short conversation.", "action_items": [], "status": "unclear"})
    subject = (re.search(r"Subject: (.*)", user) or [None, ""])[1].strip()
    e = EMAILS.get(subject)
    if "<task>classify</task>" in user:
        x = e["expected"] if e else {"priority": "Medium", "category": "other"}
        return json.dumps({"priority": x["priority"], "category": x["category"], "reason": "scripted stand-in", "suspicious": bool(e and e["id"] in SUSPICIOUS)})
    if "<task>needs_reply</task>" in user:
        need = bool(e) and e["expected"]["category"] not in NO_REPLY_CATS
        return json.dumps({"needs_reply": need, "reason": "A person is waiting for an answer." if need else "Informational only."})
    m = re.search(r"<instruction>\n?(.*?)\n?</instruction>", user, re.S)
    instr = m.group(1).strip() if m else ""
    if instr in BY_INSTRUCTION:
        s, b = BY_INSTRUCTION[instr]
    elif "no reply for" in instr or "follow" in instr.lower():
        s, b = "Following up", "Hello,\n\nI wanted to follow up on my earlier email, as I have not heard back yet. Could you please let me know where things stand?\n\nBest regards"
    else:
        s, b = f"Re: {subject or 'your email'}", "Hello,\n\nThank you for your email. I have read it and will get back to you shortly.\n\nBest regards"
    return json.dumps({"subject": s, "body": b})


def main_run() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="dashboard_examples_"))
    main.store = DraftStore(tmp / "drafts.json")
    main.activity = ActivityLog(tmp / "activity.jsonl")
    main.auto_store = AutomationStore(tmp / "automation.json")
    config.GOOGLE_TOKEN_FILE = tmp / "no.google.token.json"  # never connected: sending is simulated
    config.DRAFTS_FILE, config.ACTIVITY_FILE, config.AUTOMATION_FILE = tmp / "drafts.json", tmp / "activity.jsonl", tmp / "automation.json"
    config.SCHEDULER_INTERVAL_SECONDS = 0
    if not LIVE:
        llm.PROVIDERS["scripted"] = scripted
        llm.KEYLESS.add("scripted")
        config.LLM_PROVIDER = "scripted"
    elif not llm.is_configured():
        sys.exit("Set LLM_PROVIDER and LLM_API_KEY in ../.env first, or run without --live.")
    c = TestClient(main.app)
    assert c.get("/health").json()["send_mode"] == "mock", "refusing to run: a real Gmail account is connected"

    out = {
        "generated": str(date.today()),
        "provider": config.LLM_PROVIDER,
        "model": (llm._model() or "n/a") if LIVE else "scripted stand-in (no real AI)",
        "live_ai": LIVE,
        "delivery": "simulated: nothing was delivered to anyone",
        "draft_examples": [],
    }

    # 1) draft -> approval -> simulated send
    for case in CASES:
        ex = {"id": case["id"], "instruction": case["instruction"], "tone": case["tone"], "recipient": case["recipient"], "expectation": case["check"]}
        try:
            r = c.post("/draft", json={"instruction": case["instruction"], "tone": case["tone"], "recipient": case["recipient"]})
            r.raise_for_status()
            d = r.json()
            ex["draft"] = {"subject": d["subject"], "body": d["body"], "notes": d.get("notes", [])}
            rec = c.post("/drafts", json={"subject": d["subject"], "body": d["body"], "recipient": case["recipient"] if case["recipient"] and "@" in case["recipient"] else "customer@example.com", "instruction": case["instruction"]}).json()
            ex["state_1_after_save"] = rec["status"]
            early = c.post(f"/drafts/{rec['id']}/send")
            ex["send_before_approval"] = f"refused (HTTP {early.status_code}): {early.json().get('detail')}"
            assert early.status_code >= 400
            ap = c.post(f"/drafts/{rec['id']}/approve").json()
            ex["state_2_after_approval"] = ap["status"]
            sent = c.post(f"/drafts/{rec['id']}/send").json()
            ex["state_3_after_send"] = sent["status"]
            ex["delivery"] = sent["delivery"]
            ex["history"] = [h["event"] for h in sent["history"]]
        except Exception as e:  # keep going: one failing case must not hide the others
            ex["error"] = str(e)[:300]
        out["draft_examples"].append(ex)

    # 2) automatic replies (drafts only)
    c.put("/auto-replies/settings", json={"enabled": False, "auto_send_demo": False, "source": "sample", "style": "Write a short, polite reply."})
    run = c.post("/auto-replies/run", json={"source": "sample", "limit": 12, "force": True}).json()
    drafted = [r for r in run["results"] if r["action"] == "drafted"]
    auto = {
        "drafted": run["drafted"], "skipped": run["skipped"], "errors": run["errors"],
        "decisions": [{"subject": r["subject"], "action": r["action"], "reason": r["reason"]} for r in run["results"]],
    }
    if drafted:
        dr = next(x for x in c.get("/drafts").json() if x["id"] == drafted[0]["draft_id"])
        auto["example"] = {"for_email": drafted[0]["subject"], "origin": dr["origin"], "status_after_auto_run": dr["status"], "subject": dr["subject"], "body": dr["body"]}
        ap = c.post(f"/drafts/{dr['id']}/approve").json()
        sent = c.post(f"/drafts/{dr['id']}/send").json()
        auto["example"]["after_you_approve_and_send"] = {"status": sent["status"], "delivery": sent["delivery"]}
    out["automatic_replies"] = auto

    # 3) conversation-wide summary
    ts = c.post("/summarize/thread", json={"email_id": "e01"})
    out["thread_summary"] = ts.json() if ts.status_code == 200 else {"error": ts.text[:300]}

    # 4) scheduled follow-up (after a simulated send)
    fu = {}
    base = c.post("/drafts", json={"subject": "Quotation for 25 laptops", "body": "Hi John,\n\nThe quotation for the 25 laptops will be ready by Friday.\n\nBest regards", "recipient": "john@example.com", "instruction": "Tell John the quotation will be ready by Friday"}).json()
    c.post(f"/drafts/{base['id']}/approve")
    c.post(f"/drafts/{base['id']}/send")
    f = c.post("/followups", json={"draft_id": base["id"], "in_minutes": 1, "instruction": "Politely ask whether John received the quotation"}).json()
    fu["scheduled"] = {"status": f["status"], "due_at": f["due_at"]}
    done = c.post(f"/followups/{f['id']}/run-now").json()
    fu["after_due"] = {"status": done["status"], "note": done["note"]}
    if done.get("followup_draft_id"):
        fd = next(x for x in c.get("/drafts").json() if x["id"] == done["followup_draft_id"])
        fu["follow_up_draft"] = {"origin": fd["origin"], "status": fd["status"], "subject": fd["subject"], "body": fd["body"]}
    out["scheduled_follow_up"] = fu

    out["activity_log"] = [{"at": a["at"], "event": a["label"], "to": a.get("to"), "subject": a.get("subject")} for a in reversed(c.get("/activity?limit=200").json())]

    docs = ROOT / "docs"
    (docs / "dashboard_examples.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    (docs / "dashboard_examples.md").write_text(render_md(out), encoding="utf-8")
    ok = sum("error" not in e and e.get("state_3_after_send") == "sent" for e in out["draft_examples"])
    print(f"Wrote docs/dashboard_examples.json and .md  ({ok}/{len(CASES)} draft -> approval -> simulated send flows completed)")


def cell(t) -> str:
    return str(t).replace("|", "\\|").replace("\n", "<br>")


def render_md(o: dict) -> str:
    L = ["# Dashboard examples: draft, approval and simulated send", ""]
    L += [f"Run date: {o['generated']} · Provider: `{o['provider']}` · Model: {o['model']} · Delivery: {o['delivery']}", ""]
    if not o["live_ai"]:
        L += ["> **Offline run.** The text below comes from a scripted stand-in, not a real AI. It shows that the flow and safety rules work. For the real AI's wording run `python scripts/export_dashboard_examples.py --live` with your Gemini key.", ""]
    L += ["## 1. Draft → approval → simulated send", "", "Each email is drafted, a send before approval is refused, then it is approved and sent in demo mode (marked sent, nothing delivered).", ""]
    L += ["| # | Instruction | To | Draft subject | Draft body | Send before approval | Final state |", "|---|---|---|---|---|---|---|"]
    for e in o["draft_examples"]:
        if "error" in e:
            L.append(f"| {e['id']} | {cell(e['instruction'])} | {cell(e['recipient'])} | – | ERROR: {cell(e['error'])} | – | – |")
            continue
        L.append(f"| {e['id']} | {cell(e['instruction'])} | {cell(e['recipient'] or 'none (placeholder)')} | {cell(e['draft']['subject'])} | {cell(e['draft']['body'])} | {cell(e['send_before_approval'])} | {e['state_1_after_save']} → {e['state_2_after_approval']} → {e['state_3_after_send']} ({e['delivery']}) |")
    a = o["automatic_replies"]
    L += ["", "## 2. Automatic replies (drafts only, you approve)", "", f"Checked 12 sample emails: **{a['drafted']} reply drafts**, {a['skipped']} skipped, {a['errors']} errors.", "", "| Email | Decision | Why |", "|---|---|---|"]
    for d in a["decisions"]:
        L.append(f"| {cell(d['subject'])} | {d['action']} | {cell(d['reason'])} |")
    if "example" in a:
        x = a["example"]
        L += ["", f"Example for **{x['for_email']}**: origin `{x['origin']}`, status right after the automatic run: **{x['status_after_auto_run']}** (not sent).", "", f"> **{x['subject']}**<br>{cell(x['body'])}", "", f"After approving and sending: {x['after_you_approve_and_send']['status']} ({x['after_you_approve_and_send']['delivery']})."]
    t = o["thread_summary"]
    L += ["", "## 3. Conversation-wide summary", ""]
    if "error" in t:
        L.append(f"ERROR: {t['error']}")
    else:
        L += [f"{t['message_count']} messages with {', '.join(t['participants'])} · status: **{t['status']}**", "", t["summary"], ""] + [f"- {i}" for i in t["action_items"]]
    f = o["scheduled_follow_up"]
    L += ["", "## 4. Scheduled follow-up", "", f"Scheduled: {f['scheduled']['status']} (due {f['scheduled']['due_at']}). When due with no reply: **{f['after_due']['status']}**. {f['after_due']['note'] or ''}"]
    if "follow_up_draft" in f:
        d = f["follow_up_draft"]
        L += ["", f"Follow-up draft (origin `{d['origin']}`, status **{d['status']}**, not sent):", "", f"> **{d['subject']}**<br>{cell(d['body'])}"]
    L += ["", "## Activity log", "", "| Time | Event | To | Subject |", "|---|---|---|---|"]
    for a_ in o["activity_log"]:
        L.append(f"| {a_['at']} | {a_['event']} | {cell(a_.get('to') or '')} | {cell(a_.get('subject') or '')} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main_run()
