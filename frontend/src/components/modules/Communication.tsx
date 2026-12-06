'use client';

import { useState, type FormEvent } from 'react';
import { apiRequest } from '@/lib/api';
import { Button, data, Feedback, formData, json, modulePath, Panel, useAction, value } from './shared';

type AssistantReply = {
  session_id: string;
  revision: number;
  reply: string;
  approval_pending: boolean;
  workflow_steps_remaining: number;
};
type ChatMessage = { who: string; text: string };

export function Chat({ assistant }: { assistant: boolean }) {
  const [conversation, setConversation] = useState<AssistantReply | null>(null);
  const [session, setSession] = useState('');
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const action = useAction();

  function send(message: string) {
    if (!message.trim()) return;
    void action.run(async () => {
      let reply: string;
      if (assistant) {
        const payload = { message, ...(conversation ? { session_id: conversation.session_id, revision: conversation.revision } : {}) };
        const result = await data<AssistantReply>(modulePath('assistant', '/assistant/chat'), json(payload));
        setConversation(result);
        reply = result.reply;
      } else {
        const sessionId = session || crypto.randomUUID();
        setSession(sessionId);
        const result = await apiRequest<{ reply: string }>(modulePath('whatsapp', '/chat'), json({ message, session_id: sessionId }));
        reply = result.reply;
      }
      setMessages((previous) => [...previous, { who: 'You', text: message }, { who: 'Assistant', text: reply }]);
      setInput('');
    });
  }

  return (
    <Panel title={assistant ? 'Executive Assistant chat' : 'WhatsApp sandbox chat'}>
      {!assistant && <p>Messages are handled by the local WhatsApp module. This screen does not send messages to WhatsApp.</p>}
      <div aria-live="polite" className="module-chat">
        {messages.map((message, index) => <p key={index}><strong>{message.who}</strong><br />{message.text}</p>)}
      </div>
      <form onSubmit={(event) => { event.preventDefault(); send(input); }}>
        <label>Message<textarea required value={input} onChange={(event) => setInput(event.target.value)} /></label>
        <div className="module-actions">
          <Button busy={action.busy}>Send message</Button>
          {conversation?.approval_pending && <>
            <Button busy={action.busy} onClick={() => send('approve')}>Approve</Button>
            <Button busy={action.busy} onClick={() => send('cancel')}>Cancel draft</Button>
          </>}
          {!!conversation?.workflow_steps_remaining && !conversation.approval_pending &&
            <Button busy={action.busy} onClick={() => send('next')}>Next workflow step</Button>}
          {messages.length > 0 && <button className="text-link" type="button" disabled={action.busy} onClick={() => {
            setConversation(null); setSession(''); setMessages([]); setInput('');
          }}>New conversation</button>}
        </div>
      </form>
      <Feedback action={action} />
    </Panel>
  );
}

type DraftRecord = { id: string; status: string };
type EmailResult = {
  subject?: string; body?: string; summary?: string; action_items?: string[];
  priority?: string; category?: string; reason?: string; suspicious?: boolean;
};

export function Email() {
  const [mode, setMode] = useState('draft');
  const [result, setResult] = useState<EmailResult | null>(null);
  const [draft, setDraft] = useState<DraftRecord | null>(null);
  const action = useAction();
  const review = useAction();

  function submit(event: FormEvent<HTMLFormElement>) {
    const form = formData(event);
    setResult(null);
    setDraft(null);
    const text = value(form, 'content');
    const payload = mode === 'draft' ? { instruction: text } : { subject: value(form, 'subject'), body: text };
    void action.run(async () => setResult(await apiRequest<EmailResult>(modulePath('email', '/' + mode), json(payload))));
  }

  return <Panel title="Draft and analyze email">
    <form onSubmit={submit}>
      <label>Action<select aria-label="Email action" value={mode} disabled={action.busy || review.busy} onChange={(event) => { setMode(event.target.value); setResult(null); }}>
        <option value="draft">Draft an email</option><option value="summarize">Summarize an email</option><option value="classify">Classify an email</option>
      </select></label>
      {mode !== 'draft' && <label>Subject<input name="subject" /></label>}
      <label>{mode === 'draft' ? 'Draft instructions' : 'Email text'}<textarea name="content" required /></label>
      <Button busy={action.busy || review.busy}>Run email action</Button>
    </form>
    <Feedback action={action} />
    {result && <div className="module-result">
      {mode === 'draft' && result.body ? (
        <form key={result.subject + result.body} onSubmit={(event) => {
          const form = formData(event);
          void review.run(async () => setDraft(await apiRequest<DraftRecord>(modulePath('email', '/drafts'), json({
            recipient: value(form, 'recipient'), subject: value(form, 'subject'), body: value(form, 'body'),
          }))), 'Draft saved for review.');
        }}>
          <label>Recipient<input name="recipient" type="email" required disabled={!!draft} /></label>
          <label>Draft subject<input name="subject" defaultValue={result.subject} required disabled={!!draft} /></label>
          <label>Draft body<textarea name="body" defaultValue={result.body} required disabled={!!draft} /></label>
          {!draft && <Button busy={review.busy}>Save email draft</Button>}
          {draft && <Button busy={review.busy} onClick={() => {
            const operation = draft.status === 'approved' ? 'revoke-approval' : 'approve';
            void review.run(async () => setDraft(await apiRequest<DraftRecord>(
              modulePath('email', `/drafts/${draft.id}/${operation}`), { method: 'POST' },
            )), operation === 'approve' ? 'Draft approved.' : 'Approval revoked.');
          }}>{draft.status === 'approved' ? 'Revoke approval' : 'Approve email draft'}</Button>}
          <Feedback action={review} />
        </form>
      ) : <p className="module-prewrap">{result.summary ?? result.reason}</p>}
      {result.priority && <p>Priority: {result.priority} · Category: {result.category}</p>}
      {typeof result.suspicious === 'boolean' && <p>Suspicious message: {result.suspicious ? 'Yes' : 'No'}</p>}
      {!!result.action_items?.length && <ul>{result.action_items.map((item, index) => <li key={index}>{item}</li>)}</ul>}
    </div>}
  </Panel>;
}
