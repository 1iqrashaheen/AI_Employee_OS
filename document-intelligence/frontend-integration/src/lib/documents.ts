// Document Intelligence API calls. Uses the shared apiRequest (login, token refresh, standard error format).
import { apiRequest, apiDownload, type ApiEnvelope } from '@/lib/api';

export type DocumentItem = {
  id: string; title: string; filename: string; file_type: string; size_bytes: number; status: string;
  page_count: number; char_count: number; chunk_count: number; extraction_method: string; ocr_confidence: number | null;
  warnings: string[]; summary: string | null; key_points: string[]; summary_generated_by: string | null;
  uploaded_by: string | null; created_at: string;
};
export type PageText = { page: number | null; text: string };
export type Summary = { document_id: string; summary: string; key_points: string[]; generated_by: string; cached: boolean; warnings: string[] };
export type Citation = { document_id: string; document_title: string; chunk_index: number; page: number | null; snippet: string };
export type Answer = { question: string; answer: string; found: boolean; citations: Citation[]; generated_by: string; warnings: string[] };
export type SearchHit = { document_id: string; document_title: string; chunk_index: number; page: number | null; score: number; snippet: string };
export type Capabilities = { ocr_available: boolean; ocr_lang: string; llm: string; llm_model: string; supported_types: string[]; max_upload_mb: number; max_pages: number };
export type PageMeta = { page: number; limit: number; total: number; total_pages: number };
export type ListEnvelope = ApiEnvelope<DocumentItem[]> & { meta: PageMeta };

const json = (body: unknown): RequestInit => ({ method: 'POST', body: JSON.stringify(body) });

export const listDocuments = (page = 1, search = '', limit = 50) =>
  apiRequest<ListEnvelope>(`/documents?page=${page}&limit=${limit}${search ? `&search=${encodeURIComponent(search)}` : ''}`);
export const getCapabilities = () => apiRequest<ApiEnvelope<Capabilities>>('/documents/status');
export function uploadDocument(file: File, title?: string) {
  const form = new FormData();
  form.append('file', file);
  if (title) form.append('title', title);
  return apiRequest<ApiEnvelope<DocumentItem>>('/documents', { method: 'POST', body: form });
}
export const getDocumentText = (id: string) => apiRequest<ApiEnvelope<PageText[]>>(`/documents/${id}/text`);
export const summarizeDocument = (id: string, refresh = false) => apiRequest<ApiEnvelope<Summary>>(`/documents/${id}/summary?refresh=${refresh}`, { method: 'POST' });
export const askDocument = (id: string, question: string) => apiRequest<ApiEnvelope<Answer>>(`/documents/${id}/ask`, json({ question }));
export const askAllDocuments = (question: string) => apiRequest<ApiEnvelope<Answer>>('/documents/ask', json({ question }));
export const searchDocuments = (q: string) => apiRequest<ApiEnvelope<SearchHit[]>>(`/documents/search?q=${encodeURIComponent(q)}&limit=10`);
export const deleteDocument = (id: string) => apiRequest<ApiEnvelope<null>>(`/documents/${id}`, { method: 'DELETE' });

export async function downloadDocument(doc: DocumentItem) {
  const blob = await apiDownload(`/documents/${doc.id}/file`);
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = doc.filename; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

const FRIENDLY: Record<string, string> = {
  FILE_TOO_LARGE: 'This file is too large.',
  UNSUPPORTED_FILE_TYPE: 'Only PDF, Word (.docx), text (.txt) and image (.png, .jpg) files are supported.',
  FILE_TYPE_MISMATCH: 'The file content does not match its extension.',
  DOCUMENT_DUPLICATE: 'You have already uploaded this exact file.',
  NO_TEXT_FOUND: 'No readable text was found in this file.',
  OCR_UNAVAILABLE: 'This server cannot read text from images yet (OCR is not installed).',
  PDF_PASSWORD_PROTECTED: 'This PDF is password protected. Remove the password and try again.',
  TOO_MANY_PAGES: 'This PDF has too many pages.',
  FILE_CORRUPT: 'This file looks damaged and could not be opened.',
  EMPTY_FILE: 'This file is empty.',
};
export function friendlyError(e: unknown): string {
  const err = e as { code?: string; message?: string };
  return (err.code && FRIENDLY[err.code]) || err.message || 'Something went wrong.';
}
export const formatSize = (n: number) => (n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`);
