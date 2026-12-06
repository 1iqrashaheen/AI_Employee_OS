'use client';

import { useState, type FormEvent, type ReactNode } from 'react';
import { apiDownload, apiRequest, type ApiEnvelope } from '@/lib/api';

export const modulePath = (service: string, path: string) => `/api/modules/${service}${path}`;
export const json = (body: unknown, method = 'POST'): RequestInit => ({ method, body: JSON.stringify(body) });
export const formData = (event: FormEvent<HTMLFormElement>) => {
  event.preventDefault();
  return new FormData(event.currentTarget);
};
export const value = (form: FormData, name: string) => String(form.get(name) ?? '').trim();
export const isoDate = (date: string) => date ? new Date(date).toISOString() : null;

export async function data<T>(path: string, options?: RequestInit) {
  return (await apiRequest<ApiEnvelope<T>>(path, options)).data;
}

export async function download(path: string, filename: string, options?: RequestInit) {
  const blob = await apiDownload(path, options);
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  async function run(action: () => Promise<void>, confirmation = '') {
    setBusy(true);
    setError('');
    setSuccess('');
    try {
      await action();
      setSuccess(confirmation);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'This action could not be completed.');
    } finally {
      setBusy(false);
    }
  }

  return { busy, error, success, run };
}

export function Feedback({ action }: { action: ReturnType<typeof useAction> }) {
  return (
    <>
      {action.busy && <p role="status">Working…</p>}
      {action.error && <p className="form-error" role="alert">{action.error}</p>}
      {action.success && <p role="status">{action.success}</p>}
    </>
  );
}

export function Panel({ title, children }: { title: string; children: ReactNode }) {
  return <section className="panel module-panel"><h2>{title}</h2>{children}</section>;
}

export function Button({ children, busy, onClick }: { children: ReactNode; busy: boolean; onClick?: () => void }) {
  return <button type={onClick ? 'button' : 'submit'} className="primary-btn" disabled={busy} onClick={onClick}>{children}</button>;
}

export function Rows({ items, empty }: { items: ReactNode[]; empty: string }) {
  return items.length ? <ul className="module-results">{items}</ul> : <p>{empty}</p>;
}
