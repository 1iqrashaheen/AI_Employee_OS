"use client";

import { useCallback, useEffect, useState } from "react";
import {
  cancelFollowUp,
  getAutoReplies,
  listFollowUps,
  markFollowUpReplied,
  resetAutoReplies,
  runAutoReplies,
  runFollowUpNow,
  saveAutoSettings,
} from "@/lib/api";
import { formatDate } from "@/lib/format";
import { AutoReplyResult, AutoReplySettings, DraftRecord, EmailSource, FollowUp } from "@/lib/types";

const FU_LABEL: Record<FollowUp["status"], string> = {
  scheduled: "Waiting",
  drafted: "Follow-up drafted",
  not_needed: "Reply arrived",
  cancelled: "Cancelled",
  error: "Failed",
};

export default function Automation(props: { active: boolean; demoSending: boolean; onChanged: () => void; onOpenDrafts: () => void }) {
  const [settings, setSettings] = useState<AutoReplySettings | null>(null);
  const [results, setResults] = useState<AutoReplyResult[]>([]);
  const [fups, setFups] = useState<FollowUp[]>([]);
  const [style, setStyle] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [a, f] = await Promise.all([getAutoReplies(), listFollowUps()]);
      setSettings(a.settings);
      setStyle((s) => s || a.settings.style);
      setResults(a.results);
      setFups(f);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load automation.");
    }
  }, []);

  useEffect(() => {
    if (props.active) load();
  }, [props.active, load]);

  const act = async (name: string, fn: () => Promise<unknown>, done?: () => string) => {
    setBusy(name);
    setError(null);
    setMsg(null);
    try {
      const r = await fn();
      if (done) setMsg(done.call(r));
      await load();
      props.onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "That did not work.");
    } finally {
      setBusy(null);
    }
  };

  const update = (patch: Partial<AutoReplySettings>) => settings && act("settings", () => saveAutoSettings({ ...settings, ...patch, style: style.trim() || settings.style }));

  return (
    <div className="page">
      <div className="page-inner">
      <section className="card">
        <h2>Automatic replies</h2>
        <p className="note">
          The assistant looks at new emails, skips newsletters, no-reply senders and suspicious messages, and writes a reply draft for the rest. Drafts always wait for your approval.
        </p>
        {settings && (
          <>
            <label className="check">
              <input type="checkbox" checked={settings.enabled} onChange={(e) => update({ enabled: e.target.checked })} /> Check for new emails automatically (every minute)
            </label>
            <label className="check">
              <input type="checkbox" checked={settings.auto_send_demo} disabled={!props.demoSending} onChange={(e) => update({ auto_send_demo: e.target.checked })} /> Also approve and &ldquo;send&rdquo; in demo mode (nothing is delivered)
            </label>
            {!props.demoSending && <p className="note">Auto-send is only possible in demo mode. With a real Gmail account every reply waits for you.</p>}
            <div className="field">
              <label htmlFor="auto-style">How replies should be written</label>
              <input id="auto-style" value={style} maxLength={500} onChange={(e) => setStyle(e.target.value)} onBlur={() => settings && style.trim() !== settings.style && style.trim().length >= 3 && update({})} />
            </div>
            <div className="field">
              <label htmlFor="auto-source">Look at</label>
              <select id="auto-source" value={settings.source} onChange={(e) => update({ source: e.target.value as EmailSource })}>
                <option value="sample">Sample emails</option>
                <option value="gmail">My Gmail inbox</option>
              </select>
            </div>
          </>
        )}
        <div className="actions">
          <button
            className="btn btn-primary"
            disabled={!!busy || !settings}
            onClick={() => settings && act("run", () => runAutoReplies(settings.source), function (this: unknown) {
              const r = this as { drafted: number; skipped: number; errors: number };
              return `${r.drafted} reply draft(s) created, ${r.skipped} skipped${r.errors ? `, ${r.errors} failed` : ""}.`;
            })}
          >
            {busy === "run" ? "Checking…" : "Check emails now"}
          </button>
          <button className="btn" disabled={!!busy} onClick={() => act("reset", resetAutoReplies, () => "Forgot earlier decisions. Existing drafts are kept.")}>
            Start over
          </button>
          <button className="btn" onClick={props.onOpenDrafts}>
            Open Drafts
          </button>
        </div>
        {msg && <p role="status">{msg}</p>}
        {error && (
          <p className="note" role="alert">
            {error}
          </p>
        )}
        {results.length > 0 && (
          <ul className="activity-list">
            {results.map((r) => (
              <li key={r.email_id + r.at}>
                <span className={`badge badge-${r.action === "drafted" ? "approved" : r.action === "error" ? "suspicious" : "draft"}`}>{r.action}</span> <strong>{r.subject}</strong>
                <div className="note">{r.reason}</div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="card">
        <h2>Scheduled follow-ups</h2>
        <p className="note">Schedule one after sending an email (Compose). If nobody answered, a follow-up draft is prepared. It is never sent automatically.</p>
        {fups.length === 0 ? (
          <p className="note">No follow-ups yet.</p>
        ) : (
          <ul className="activity-list">
            {fups.map((f) => (
              <li key={f.id}>
                <span className={`badge ${f.status === "drafted" ? "badge-approved" : "badge-draft"}`}>{FU_LABEL[f.status]}</span> <strong>{f.subject}</strong>
                {f.recipient && <> to {f.recipient}</>}
                <div className="note">
                  {f.status === "scheduled" ? `Due ${formatDate(f.due_at)}` : f.note}
                </div>
                {f.status === "scheduled" && (
                  <div className="actions">
                    <button className="btn" disabled={!!busy} onClick={() => act("fu" + f.id, () => runFollowUpNow(f.id))}>
                      Draft it now
                    </button>
                    <button className="btn" disabled={!!busy} onClick={() => act("fu" + f.id, () => markFollowUpReplied(f.id))}>
                      They replied
                    </button>
                    <button className="btn" disabled={!!busy} onClick={() => act("fu" + f.id, () => cancelFollowUp(f.id))}>
                      Cancel
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
      </div>
    </div>
  );
}
