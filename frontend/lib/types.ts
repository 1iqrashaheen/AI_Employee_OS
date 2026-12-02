export type Priority = "High" | "Medium" | "Low";
export type Status = "unread" | "read" | "draft" | "approved" | "sent";

export interface Email {
  id: string;
  thread_id: string;
  from: string;
  subject: string;
  body: string;
  date: string;
  summary: string | null;
  priority: Priority | null;
  status: Status;
}

export interface SummaryResult {
  summary: string;
  action_items: string[];
  truncated: boolean;
}

export interface ClassifyResult {
  priority: Priority;
  category: string;
  reason: string;
  suspicious: boolean;
  truncated: boolean;
}

export type Tone = "professional" | "friendly" | "formal" | "firm" | "apologetic" | "concise";
export const TONES: Tone[] = ["professional", "friendly", "formal", "firm", "apologetic", "concise"];

export interface DraftSuggestion {
  subject: string;
  body: string;
  recipient: string | null;
  status: string;
  notes: string[];
}

export type DraftStatus = "draft" | "approved" | "sent";

export interface DraftRecord {
  id: string;
  subject: string;
  body: string;
  recipient: string | null;
  reply_to_email_id: string | null;
  instruction: string | null;
  status: DraftStatus;
  created_at: string;
  updated_at: string;
  approved_at: string | null;
  sent_at: string | null;
  delivery: string | null; // "mock" (demo) or "gmail" (really sent)
  delivery_id: string | null;
  history: { at: string; event: string }[];
  origin: "auto_reply" | "follow_up" | null;
  origin_note: string | null;
}

export type EmailSource = "sample" | "gmail";

export interface Health {
  status: string;
  mode: "sample" | "gmail";
  google_configured: boolean;
  google_connected: boolean;
  llm_configured: boolean;
  send_mode: "mock" | "real" | "needs_permission" | "reconnect";
}

export interface AuthStatus {
  configured: boolean;
  missing: string[]; // names of the settings still missing in .env
  connected: boolean;
  email: string | null;
  scopes: string[];
  can_read: boolean;
  can_send: boolean;
  reauth_required: boolean; // the connection expired or was revoked: reconnect
  redirect_uri: string;
}

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export interface ActivityEntry {
  at: string;
  event: string;
  label: string;
  draft_id?: string;
  to?: string | null;
  subject?: string;
  delivery?: string;
  detail?: string;
  account?: string;
}

export interface ThreadSummary {
  thread_id: string;
  message_count: number;
  participants: string[];
  summary: string;
  action_items: string[];
  status: "waiting_on_you" | "waiting_on_them" | "resolved" | "unclear";
  truncated: boolean;
}

export interface AutoReplySettings {
  enabled: boolean;
  auto_send_demo: boolean;
  source: EmailSource;
  style: string;
}

export interface AutoReplyResult {
  email_id: string;
  subject: string;
  sender: string;
  action: "drafted" | "skipped" | "error";
  reason: string;
  draft_id: string | null;
  priority: string | null;
  auto_sent: boolean;
  at: string;
}

export interface AutoRunOutcome {
  results: AutoReplyResult[];
  drafted: number;
  skipped: number;
  errors: number;
}

export interface FollowUp {
  id: string;
  draft_id: string;
  email_id: string | null;
  recipient: string | null;
  subject: string;
  instruction: string;
  due_at: string;
  status: "scheduled" | "drafted" | "not_needed" | "cancelled" | "error";
  note: string | null;
  followup_draft_id: string | null;
  attempts: number;
  created_at: string;
  updated_at: string;
}
