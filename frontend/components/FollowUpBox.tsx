"use client";

import { useState } from "react";
import { scheduleFollowUp } from "@/lib/api";
import { DraftRecord, FollowUp } from "@/lib/types";

const CHOICES = [
  { label: "in 1 minute (demo)", minutes: 1 },
  { label: "in 1 day", minutes: 1440 },
  { label: "in 3 days", minutes: 4320 },
  { label: "in 1 week", minutes: 10080 },
];

/** Shown after an email was sent: ask for a follow-up draft if nobody answers in time. It never sends anything. */
export default function FollowUpBox({ record, onScheduled }: { record: DraftRecord; onScheduled: () => void }) {
  const [minutes, setMinutes] = useState(4320);
  const [instruction, setInstruction] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<FollowUp | null>(null);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      setDone(await scheduleFollowUp({ draft_id: record.id, in_minutes: minutes, instruction: instruction.trim() }));
      onScheduled();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not schedule the follow-up.");
    } finally {
      setBusy(false);
    }
  };

  if (done) {
    return (
      <div className="card" role="status">
        <h3>Follow-up scheduled</h3>
        <p className="note">
          If there is no reply by {new Date(done.due_at).toLocaleString()}, a follow-up draft appears in Drafts. You approve it before anything is sent.
        </p>
      </div>
    );
  }
  return (
    <div className="card">
      <h3>Follow up if nobody replies</h3>
      <div className="field">
        <label htmlFor="fu-when">Check for a reply</label>
        <select id="fu-when" value={minutes} onChange={(e) => setMinutes(Number(e.target.value))}>
          {CHOICES.map((c) => (
            <option key={c.minutes} value={c.minutes}>
              {c.label}
            </option>
          ))}
        </select>
      </div>
      <div className="field">
        <label htmlFor="fu-note">What should the follow-up say? (optional)</label>
        <input id="fu-note" value={instruction} maxLength={500} onChange={(e) => setInstruction(e.target.value)} placeholder="Politely ask for an update" />
      </div>
      {error && <p className="note" role="alert">{error}</p>}
      <button className="btn" onClick={submit} disabled={busy}>
        {busy ? "Scheduling…" : "Schedule follow-up"}
      </button>
    </div>
  );
}
