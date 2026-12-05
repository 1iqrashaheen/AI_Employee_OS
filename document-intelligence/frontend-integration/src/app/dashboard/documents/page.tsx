'use client';
import { useCallback, useEffect, useRef, useState } from 'react';
import DashboardShell from '@/components/DashboardShell';
import styles from './documents.module.css';
import {
  type Answer, type Capabilities, type DocumentItem, type PageText, type SearchHit, type Summary,
  askAllDocuments, askDocument, deleteDocument, downloadDocument, formatSize, friendlyError, getCapabilities,
  getDocumentText, listDocuments, searchDocuments, summarizeDocument, uploadDocument,
} from '@/lib/documents';

type Msg = { kind: 'ok' | 'err'; text: string };

function AnswerCard({ a, onOpen }: { a: Answer; onOpen?: (id: string) => void }) {
  return (
    <div className={`${styles.answer} ${a.found ? '' : styles.nf}`}>
      <p className={styles.p}>{a.answer}</p>
      <div className={styles.meta} style={{ marginTop: 8 }}>
        <span className={`${styles.pill} ${a.generated_by === 'ai' ? styles.ai : ''}`}>
          {a.generated_by === 'ai' ? 'AI answer' : a.generated_by === 'rules' ? 'Rules-based answer' : 'No answer found'}
        </span>
      </div>
      {a.warnings.map((w) => <div key={w} className={styles.meta} style={{ marginTop: 6 }}>⚠ {w}</div>)}
      {a.citations.map((c, i) => (
        <div className={styles.cite} key={`${c.document_id}-${c.chunk_index}-${i}`}>
          <b>{c.document_title}{c.page ? ` · page ${c.page}` : ''}</b>
          {onOpen && <> · <button className="text-link" style={{ border: 0, background: 'none', color: 'var(--purple)', padding: 0 }} onClick={() => onOpen(c.document_id)}>open</button></>}
          <div>{c.snippet}</div>
        </div>
      ))}
    </div>
  );
}

export default function DocumentsPage() {
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [uploading, setUploading] = useState(false);
  const [over, setOver] = useState(false);
  const [caps, setCaps] = useState<Capabilities | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [summaryBusy, setSummaryBusy] = useState(false);
  const [question, setQuestion] = useState('');
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [asking, setAsking] = useState(false);
  const [pages, setPages] = useState<PageText[] | null>(null);
  const [allQ, setAllQ] = useState('');
  const [allAnswer, setAllAnswer] = useState<Answer | null>(null);
  const [allBusy, setAllBusy] = useState(false);
  const [q, setQ] = useState('');
  const [hits, setHits] = useState<SearchHit[] | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  const selected = docs.find((d) => d.id === selectedId) || null;

  const reload = useCallback(async (selectId?: string) => {
    try {
      const r = await listDocuments(1, '');
      setDocs(r.data); setTotal(r.meta.total);
      if (selectId) setSelectedId(selectId);
    } catch (e) { setMsgs([{ kind: 'err', text: friendlyError(e) }]); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { reload(); getCapabilities().then((r) => setCaps(r.data)).catch(() => undefined); }, [reload]);

  useEffect(() => { setSummary(null); setAnswer(null); setPages(null); setQuestion(''); }, [selectedId]);

  async function handleFiles(files: FileList | File[]) {
    setUploading(true); setMsgs([]);
    const out: Msg[] = [];
    let last: string | undefined;
    for (const file of Array.from(files)) {
      try {
        const r = await uploadDocument(file);
        last = r.data.id;
        out.push({ kind: 'ok', text: `${file.name}: ready (${r.data.page_count} page${r.data.page_count === 1 ? '' : 's'}${r.data.ocr_confidence != null ? `, OCR ${Math.round(r.data.ocr_confidence)}%` : ''}).` });
      } catch (e) { out.push({ kind: 'err', text: `${file.name}: ${friendlyError(e)}` }); }
    }
    setMsgs(out); setUploading(false);
    await reload(last);
  }

  async function onSummary(refresh = false) {
    if (!selected) return;
    setSummaryBusy(true);
    try { setSummary((await summarizeDocument(selected.id, refresh)).data); await reload(); }
    catch (e) { setMsgs([{ kind: 'err', text: friendlyError(e) }]); }
    finally { setSummaryBusy(false); }
  }

  async function onAsk() {
    if (!selected || !question.trim()) return;
    setAsking(true);
    try { setAnswer((await askDocument(selected.id, question)).data); }
    catch (e) { setMsgs([{ kind: 'err', text: friendlyError(e) }]); }
    finally { setAsking(false); }
  }

  async function onAskAll() {
    if (!allQ.trim()) return;
    setAllBusy(true);
    try { setAllAnswer((await askAllDocuments(allQ)).data); }
    catch (e) { setMsgs([{ kind: 'err', text: friendlyError(e) }]); }
    finally { setAllBusy(false); }
  }

  async function onSearch() {
    if (!q.trim()) { setHits(null); return; }
    try { setHits((await searchDocuments(q)).data); }
    catch (e) { setMsgs([{ kind: 'err', text: friendlyError(e) }]); }
  }

  async function onDelete() {
    if (!selected || !window.confirm(`Delete "${selected.title}"? This cannot be undone.`)) return;
    try { await deleteDocument(selected.id); setSelectedId(null); await reload(); setMsgs([{ kind: 'ok', text: 'Document deleted.' }]); }
    catch (e) { setMsgs([{ kind: 'err', text: friendlyError(e) }]); }
  }

  const shownSummary = summary?.summary ?? selected?.summary ?? null;
  const shownPoints = summary?.key_points ?? selected?.key_points ?? [];
  const summaryBy = summary?.generated_by ?? selected?.summary_generated_by ?? null;

  return (
    <DashboardShell title="Document Intelligence" subtitle="Upload documents, then summarise, search and ask questions about them.">
      {caps && !caps.ocr_available && <div className={styles.notice}>Scanned PDFs and images need OCR, which is not installed on this server. Text-based PDFs, Word and text files still work.</div>}
      {caps && caps.llm === 'rules' && <div className={styles.notice} style={{ background: '#eef3ff', color: '#3b5bb5', borderColor: '#cfdafb' }}>AI mode is off (no Gemini key). Summaries and answers use the document’s own sentences.</div>}
      {msgs.map((m, i) => <div key={i} className={`${styles.notice} ${m.kind === 'err' ? styles.err : styles.ok}`}>{m.text}</div>)}

      <div className={styles.grid}>
        <div className={styles.stack}>
          <section className={styles.card}>
            <h3>Upload</h3>
            <p className={styles.sub}>PDF, Word, text or image · up to {caps?.max_upload_mb ?? 15} MB</p>
            <div className={`${styles.drop} ${over ? styles.over : ''}`} role="button" tabIndex={0}
              onClick={() => fileInput.current?.click()} onKeyDown={(e) => e.key === 'Enter' && fileInput.current?.click()}
              onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
              onDrop={(e) => { e.preventDefault(); setOver(false); if (e.dataTransfer.files.length) handleFiles(e.dataTransfer.files); }}>
              <b>{uploading ? 'Processing… scanned files can take a few seconds' : 'Drop files here or click to choose'}</b>
              <span>.pdf .docx .txt .png .jpg</span>
            </div>
            <input ref={fileInput} type="file" multiple hidden accept=".pdf,.docx,.txt,.png,.jpg,.jpeg"
              onChange={(e) => { if (e.target.files?.length) handleFiles(e.target.files); e.target.value = ''; }} />
          </section>

          <section className={styles.card}>
            <h3>Ask all documents</h3>
            <p className={styles.sub}>Answers come only from your uploaded documents.</p>
            <div className={styles.row}>
              <input className={styles.input} placeholder="e.g. How many days of annual leave do we get?" value={allQ}
                onChange={(e) => setAllQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && onAskAll()} />
              <button className={styles.btn} disabled={allBusy || !allQ.trim()} onClick={onAskAll}>{allBusy ? '…' : 'Ask'}</button>
            </div>
            {allAnswer && <AnswerCard a={allAnswer} onOpen={setSelectedId} />}
          </section>

          <section className={styles.card}>
            <h3>Search</h3>
            <p className={styles.sub}>Find the exact passage across every document.</p>
            <div className={styles.row}>
              <input className={styles.input} placeholder="Search words…" value={q} onChange={(e) => setQ(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && onSearch()} />
              <button className={styles.ghost} onClick={onSearch}>Search</button>
            </div>
            {hits && hits.length === 0 && <div className={styles.empty}>No matches.</div>}
            {hits?.map((h, i) => (
              <div className={styles.hit} key={`${h.document_id}-${h.chunk_index}-${i}`} onClick={() => setSelectedId(h.document_id)}>
                <b>{h.document_title}{h.page ? ` · page ${h.page}` : ''}</b><div>{h.snippet}</div>
              </div>
            ))}
          </section>
        </div>

        <div className={styles.stack}>
          <section className={styles.card}>
            <h3>Your documents ({total})</h3>
            {loading ? <div className={styles.empty}>Loading…</div> : docs.length === 0 ? <div className={styles.empty}>No documents yet. Upload one to get started.</div> : (
              <div className={styles.list}>
                {docs.map((d) => (
                  <button key={d.id} className={`${styles.item} ${d.id === selectedId ? styles.active : ''}`} onClick={() => setSelectedId(d.id)}>
                    <b>{d.title}</b>
                    <span className={styles.meta}>
                      <span className={styles.pill}>{d.file_type}</span>
                      {d.extraction_method.includes('ocr') && <span className={`${styles.pill} ${styles.ocr}`}>OCR</span>}
                      <span>{d.page_count} page{d.page_count === 1 ? '' : 's'}</span><span>{formatSize(d.size_bytes)}</span>
                      <span>{new Date(d.created_at).toLocaleDateString()}</span>
                    </span>
                  </button>
                ))}
              </div>
            )}
          </section>

          {selected && (
            <section className={styles.card}>
              <div className={styles.head}>
                <div>
                  <h2>{selected.title}</h2>
                  <div className={styles.meta}><span>{selected.filename}</span><span>{selected.char_count.toLocaleString()} characters</span><span>{selected.chunk_count} sections</span>
                    {selected.ocr_confidence != null && <span>OCR confidence {Math.round(selected.ocr_confidence)}%</span>}</div>
                </div>
                <div className={styles.row}>
                  <button className={styles.ghost} onClick={() => downloadDocument(selected).catch((e) => setMsgs([{ kind: 'err', text: friendlyError(e) }]))}>Download</button>
                  <button className={`${styles.ghost} ${styles.danger}`} onClick={onDelete}>Delete</button>
                </div>
              </div>
              {selected.warnings.map((w) => <div key={w} className={styles.notice}>{w}</div>)}

              <h3>Summary</h3>
              {shownSummary ? (
                <>
                  <p className={styles.p}>{shownSummary}</p>
                  {shownPoints.length > 0 && <ul className={styles.points}>{shownPoints.map((p) => <li key={p}>{p}</li>)}</ul>}
                  <div className={styles.meta} style={{ marginTop: 10 }}>
                    <span className={`${styles.pill} ${summaryBy === 'ai' ? styles.ai : ''}`}>{summaryBy === 'ai' ? 'AI summary' : 'Rules-based summary'}</span>
                    <button className={styles.ghost} disabled={summaryBusy} onClick={() => onSummary(true)}>{summaryBusy ? '…' : 'Regenerate'}</button>
                  </div>
                  {summary?.warnings.map((w) => <div key={w} className={styles.meta} style={{ marginTop: 6 }}>⚠ {w}</div>)}
                </>
              ) : <button className={styles.btn} disabled={summaryBusy} onClick={() => onSummary(false)}>{summaryBusy ? 'Summarising…' : 'Generate summary'}</button>}

              <h3 style={{ marginTop: 22 }}>Ask this document</h3>
              <div className={styles.row}>
                <input className={styles.input} placeholder="Ask a question about this document" value={question}
                  onChange={(e) => setQuestion(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && onAsk()} />
                <button className={styles.btn} disabled={asking || !question.trim()} onClick={onAsk}>{asking ? '…' : 'Ask'}</button>
              </div>
              {answer && <AnswerCard a={answer} />}

              <h3 style={{ marginTop: 22 }}>Extracted text</h3>
              {pages ? pages.map((p, i) => (
                <div key={i}>{p.page && <div className={styles.pagelabel}>PAGE {p.page}</div>}<div className={styles.text}>{p.text}</div></div>
              )) : <button className={styles.ghost} onClick={() => getDocumentText(selected.id).then((r) => setPages(r.data)).catch((e) => setMsgs([{ kind: 'err', text: friendlyError(e) }]))}>Show extracted text</button>}
            </section>
          )}
        </div>
      </div>
    </DashboardShell>
  );
}
