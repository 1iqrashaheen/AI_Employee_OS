# Automatic replies, conversation summaries and scheduled follow-ups

**Rule for all three: they prepare, you decide.** Nothing here sends an email without your approval. (Optional exception: *demo auto-send*, only while no Gmail is connected, so nothing is delivered.)

## Conversation summary
`POST /summarize/thread` (Inbox → *Summarize conversation*). All messages of the thread, oldest first, are given to the AI as fenced, untrusted data. Result: summary, action items, who must act next (`waiting_on_you`, `waiting_on_them`, `resolved`, `unclear`). Participants and message count come from the data, not the AI. Very long threads keep the first and newest messages.

## Automatic replies
`POST /auto-replies/run` or the background check (Automation tab → *Check emails automatically*, every `SCHEDULER_INTERVAL_SECONDS`, default 60). For each new email:
1. Skip your own messages and no-reply senders.
2. Classify. Skip suspicious emails (never answered), newsletters/marketing/spam/notifications and Low priority.
3. Ask the AI whether a reply is needed. If yes, write a reply draft (style from settings). Status `draft`, origin `auto_reply`.
Each decision is stored with its reason; an email is processed once (*Start over* resets). Stops early after 3 AI failures in a row; failed emails are retried next time.

## Scheduled follow-ups
After sending (Compose, or `POST /followups`): choose a time (or `in_minutes`). When due, the app checks the conversation for a reply from someone else. Reply found → `not_needed`. None (or the check is impossible, which is noted) → a follow-up draft is created (origin `follow_up`) for you to approve. Also: *Draft it now*, *They replied*, *Cancel*. One active follow-up per sent draft. Three failures mark it `error`.

## Files and settings
`data/automation.json` (settings, decisions, follow-ups; gitignored), `.env`: `SCHEDULER_INTERVAL_SECONDS` (0 = off), `AUTOMATION_FILE`, `SAMPLE_OWNER_EMAIL`. Sample conversations: `data/sample_threads.json`.

## Examples
`docs/dashboard_examples.md` / `.json`, produced by `backend/scripts/export_dashboard_examples.py` (add `--live` for your real AI).
