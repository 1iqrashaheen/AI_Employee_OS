'use client';

import { useState, type FormEvent } from 'react';
import { apiRequest } from '@/lib/api';
import { Button, data, download, Feedback, formData, json, modulePath, Panel, Rows, useAction, value } from './shared';

type ActionItem = { task: string; owner: string | null; deadline: string | null };
type MeetingResult = { summary: string; key_decisions: string[]; action_items: ActionItem[] };
type ImportResult = { created: { id: string; title: string; warnings?: string[] }[]; skipped: { title: string; reason: string }[]; failed: { title: string; reason: string }[] };

export function Meetings() {
  const [mode, setMode] = useState('text');
  const [result, setResult] = useState<MeetingResult | null>(null);
  const [transcript, setTranscript] = useState('');
  const [imported, setImported] = useState<ImportResult | null>(null);
  const action = useAction();
  const importing = useAction();

  function summarize(event: FormEvent<HTMLFormElement>) {
    const form = formData(event);
    setResult(null); setTranscript(''); setImported(null);
    void action.run(async () => {
      if (mode === 'audio') {
        const reply = await apiRequest<{ transcript: string; result: MeetingResult }>(
          modulePath('meetings', '/meetings/summarize-audio'), { method: 'POST', body: form },
        );
        setResult(reply.result); setTranscript(reply.transcript);
      } else {
        setResult(await apiRequest<MeetingResult>(modulePath('meetings', '/meetings/summarize'), json({
          transcript: value(form, 'transcript'), meeting_date: value(form, 'meeting_date') || null,
          participants: value(form, 'participants') || null,
        })));
      }
    }, 'Meeting summarized.');
  }

  return <>
    <Panel title="Summarize a meeting">
      <form onSubmit={summarize}>
        <div className="module-fields">
          <label>Input type<select value={mode} onChange={(event) => setMode(event.target.value)} disabled={action.busy}>
            <option value="text">Transcript</option><option value="audio">Audio recording</option>
          </select></label>
          <label>Meeting date<input type="date" name="meeting_date" /></label>
          <label>Participants<input name="participants" placeholder="Names separated by commas" /></label>
        </div>
        {mode === 'audio' ? <label>Audio recording<input type="file" name="file" accept=".wav,.mp3,.m4a,.aac,.ogg,.flac,.mp4" required /></label>
          : <label>Transcript<textarea name="transcript" required /></label>}
        <Button busy={action.busy}>Summarize meeting</Button>
      </form>
      <Feedback action={action} />
    </Panel>
    {result && <Panel title="Meeting results">
      {transcript && <details><summary>Transcribed audio</summary><p className="module-prewrap">{transcript}</p></details>}
      <p className="module-prewrap">{result.summary}</p>
      <h3>Decisions</h3>
      <Rows items={result.key_decisions.map((decision, index) => <li key={index}>{decision}</li>)} empty="No decisions identified." />
      <h3>Action items</h3>
      <Rows items={result.action_items.map((item, index) => <li key={index}>{item.task} · {item.owner ?? 'Unassigned'} · {item.deadline ?? 'No deadline'}</li>)} empty="No action items identified." />
      {!!result.action_items.length && <Button busy={importing.busy || action.busy} onClick={() => void importing.run(async () => {
        const created = await data<ImportResult>(modulePath('tasks', '/tasks/from-action-items'), json({ action_items: result.action_items }));
        setImported(created);
      })}>Import action items into Tasks</Button>}
      <Feedback action={importing} />
      {imported && <>
        <p role="status">{imported.created.length} created · {imported.skipped.length} skipped · {imported.failed.length} failed</p>
        <Rows empty="No skipped items, failures, or assignment warnings." items={[
          ...imported.created.flatMap((task) => (task.warnings ?? []).map((warning) => <li key={`${task.id}-${warning}`}>{task.title}: {warning}</li>)),
          ...[...imported.skipped, ...imported.failed].map((task, index) => <li key={index}>{task.title}: {task.reason}</li>),
        ]} />
      </>}
    </Panel>}
  </>;
}

type DocumentRecord = { id: string; title: string; filename: string; status: string; extraction_method: string; warnings: string[] };
type SearchHit = { document_id: string; document_title: string; page: number | null; snippet: string };
type Answer = { answer: string; found: boolean; citations: SearchHit[]; generated_by: string };
type Summary = { summary: string; key_points: string[]; generated_by: string };
const documentsPath = (path = '') => modulePath('documents', '/documents' + path);

export function Documents() {
  const [docs, setDocs] = useState<DocumentRecord[] | null>(null);
  const [hits, setHits] = useState<SearchHit[] | null>(null);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [summary, setSummary] = useState<{ title: string; result: Summary } | null>(null);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const action = useAction();
  const queryAction = useAction();

  async function load(requestedPage = 1) {
    const result = await apiRequest<{ data: DocumentRecord[]; meta: { total_pages: number } }>(
      documentsPath(`?page=${requestedPage}`),
    );
    setDocs(result.data); setPage(requestedPage); setPages(result.meta.total_pages);
  }

  function upload(event: FormEvent<HTMLFormElement>) {
    const form = formData(event);
    const element = event.currentTarget;
    void action.run(async () => {
      const uploaded = await data<DocumentRecord>(documentsPath(), { method: 'POST', body: form });
      setDocs((existing) => [uploaded, ...(existing ?? []).filter((item) => item.id !== uploaded.id)]);
      element.reset();
    }, 'Document uploaded.');
  }

  return <>
    <Panel title="Document library">
      <p>Use sample or approved test documents in this local standalone service.</p>
      <form onSubmit={upload} className="module-fields">
        <label>Document title<input name="title" maxLength={200} /></label>
        <label>File<input name="file" type="file" required accept=".pdf,.docx,.txt,.md,.png,.jpg,.jpeg,.webp,.tiff" /></label>
        <Button busy={action.busy}>Upload document</Button>
      </form>
      <Button busy={action.busy} onClick={() => void action.run(() => load())}>Load documents</Button>
      <Feedback action={action} />
      {docs && <Rows empty="No documents found." items={docs.map((doc) => <li key={doc.id}>
        <b>{doc.title}</b> · {doc.status} · {doc.extraction_method}
        {!!doc.warnings?.length && <p>{doc.warnings.join(' · ')}</p>}
        <div className="module-actions">
          <Button busy={action.busy} onClick={() => void action.run(async () => {
            setSummary({ title: doc.title, result: await data<Summary>(documentsPath(`/${doc.id}/summary`), { method: 'POST' }) });
          })}>Summarize document</Button>
          <Button busy={action.busy} onClick={() => void action.run(() => download(documentsPath(`/${doc.id}/file`), doc.filename))}>Download original</Button>
        </div>
      </li>)} />}
      {pages > 1 && <div className="module-actions">
        <Button busy={action.busy || page <= 1} onClick={() => void action.run(() => load(page - 1))}>Previous page</Button>
        <span>Page {page} of {pages}</span>
        <Button busy={action.busy || page >= pages} onClick={() => void action.run(() => load(page + 1))}>Next page</Button>
      </div>}
      {summary && <><h3>{summary.title}</h3><p>{summary.result.summary}</p><p>Source: {summary.result.generated_by}</p>
        <Rows empty="No key points returned." items={summary.result.key_points.map((point, index) => <li key={index}>{point}</li>)} /></>}
    </Panel>
    <Panel title="Search and ask">
      <form className="module-actions" onSubmit={(event) => {
        const form = formData(event);
        setHits(null);
        void queryAction.run(async () => setHits(await data<SearchHit[]>(documentsPath(`/search?q=${encodeURIComponent(value(form, 'search'))}`))));
      }}>
        <label>Search text<input name="search" required maxLength={200} /></label>
        <Button busy={queryAction.busy}>Search documents</Button>
      </form>
      <form onSubmit={(event) => {
        const form = formData(event);
        setAnswer(null);
        void queryAction.run(async () => setAnswer(await data<Answer>(documentsPath('/ask'), json({ question: value(form, 'question') }))));
      }}>
        <label>Question<textarea name="question" required maxLength={1000} /></label>
        <Button busy={queryAction.busy}>Ask documents</Button>
      </form>
      <Feedback action={queryAction} />
      {hits && <Citations hits={hits} empty="No matching documents." />}
      {answer && <><h3>{answer.found ? 'Answer' : 'No supported answer'}</h3><p>{answer.answer}</p>
        <Citations hits={answer.citations} empty="No citations returned." /></>}
    </Panel>
  </>;
}

function Citations({ hits, empty }: { hits: SearchHit[]; empty: string }) {
  return <Rows items={hits.map((hit, index) => <li key={index}><b>{hit.document_title}</b>
    {hit.page != null && <> · page {hit.page}</>}<p>{hit.snippet}</p></li>)} empty={empty} />;
}

type Report = {
  source: string; currency: string;
  summary: { revenue: number; unpaid: number; invoices: number; expenses: number; profit: number; has_expenses: boolean };
  monthly: { month: string; revenue: number }[];
  customers: { customer: string; total: number }[];
  forecast: { ok: boolean; message?: string; forecast?: { month: string; revenue: number }[] };
  explanations: Record<string, { text?: string; source?: string } | string>;
};

export function Reports() {
  const [report, setReport] = useState<Report | null>(null);
  const action = useAction();

  function run() {
    setReport(null);
    void action.run(async () => setReport(await apiRequest<Report>(modulePath('reports', '/report'))));
  }

  const amount = (number: number) => `${report?.currency} ${number.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;

  return <Panel title="Workspace reports">
    <Button busy={action.busy} onClick={run}>Load workspace report</Button>
    <Feedback action={action} />
    {report && <div className="module-result">
      <p>Data source: {report.source}</p>
      <p><b>Revenue {amount(report.summary.revenue)}</b> · Unpaid {amount(report.summary.unpaid)} · {report.summary.invoices} invoices</p>
      {report.summary.has_expenses ? <p>Expenses {amount(report.summary.expenses)} · Profit {amount(report.summary.profit)}</p> : <p>Shared expense data is unavailable.</p>}
      <h3>Monthly revenue</h3>
      <Rows empty="No monthly revenue." items={report.monthly.map((row) => <li key={row.month}>{row.month} · {amount(row.revenue)}</li>)} />
      <h3>Top customers</h3>
      <Rows empty="No customers with invoiced revenue." items={report.customers.map((row) => <li key={row.customer}>{row.customer} · {amount(row.total)}</li>)} />
      <h3>Forecast</h3>
      {report.forecast.ok
        ? <Rows empty="No forecast figures returned." items={(report.forecast.forecast ?? []).map((row) => <li key={row.month}>{row.month} · {amount(row.revenue)}</li>)} />
        : <p>{report.forecast.message}</p>}
      {Object.entries(report.explanations).map(([topic, details]) => {
        const explanation = typeof details === 'string' ? details : details.text;
        return explanation && <p key={topic}><b>{topic}</b> · {explanation}</p>;
      })}
    </div>}
  </Panel>;
}
