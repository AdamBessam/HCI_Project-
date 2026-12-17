// Calls to the experimenter API (backend/routes/admin.py) and the shapes it returns.

import { HttpError, request } from "../api";

export interface Forms { pre: string; post: string }

export type Block = [string, string]; // [version, subtopic]

/** Screenshot and copy protection counters (SPEC §4.1): the blocks.csv columns added up over the 3 blocks. */
export interface Integrity {
  focus_lost_count: number;
  time_away_s: number;
  screenshot_key_count: number;
  paste_blocked_count: number;
  fullscreen_exit_count: number;
  longest_post_away_s: number; // the longest time away during one post-test problem
  away_limit_s: number; // INTEGRITY_AWAY_LIMIT_S x the session's TIME_SCALE
  away_warning: boolean; // longest_post_away_s > away_limit_s
}

export interface SessionSummary {
  code: string;
  number: number;
  url: string; // "/s/<token>"
  order_letter: string;
  rotation: number;
  blocks: Block[];
  forms?: Forms[] | null;
  time_scale: number;
  session_key: string | null;
  protocol_version: string | null;
  is_pilot: boolean | null;
  status: "created" | "in_progress" | "completed";
  current_step: number;
  total_steps: number;
  step_type: string;
  block_index: number | null;
  created_at_ms: number;
  started_at_ms: number | null;
  completed_at_ms: number | null;
  needs_review_count: number;
  llm_messages: number; // version 1 chat messages
  llm_errors: number; // failed LLM calls: the session is flagged
  llm_cost_usd: number; // estimated
  integrity: Integrity | null; // null right after creating a session
  participant_url?: string; // with this laptop's LAN address (create and detail only)
}

export interface LlmTest {
  reachable: boolean;
  latency_ms: number;
  error: string | null;
  tested_at_ms: number;
}

export interface LlmStatus {
  provider: string;
  model: string;
  base_url: string | null;
  key_set: boolean | null; // null for the fake provider
  max_messages: number;
  last_test: LlmTest | null;
}

export interface AttemptInfo {
  id: number;
  step_index: number;
  block_index: number | null;
  problem_id: string;
  role: string;
  answers: string[];
  step_results: boolean[];
  score: number;
  full_program_passed: boolean;
  needs_review: boolean;
  scorer_version?: string;
  grading_context?: string | null;
  review_reasons?: string[];
  score_provisional?: boolean;
  submit_reason: string;
  duration_s: number;
}

export interface SessionDetail extends SessionSummary {
  attempts: AttemptInfo[];
  responses: { step_index: number; step_type: string; block_index: number | null; data: Record<string, unknown> }[];
  provenance: Record<string, unknown> | null;
  block_metrics: Record<string, string | number | boolean | null>[];
}

export interface NextSession {
  order_choices: string[];
  rotation_choices: number[];
  synthetic: boolean;
  number: number;
  code: string;
  default_order_letter: string;
  default_rotation: number;
  order_letter: string;
  rotation: number;
  blocks: Block[];
  forms?: Forms[] | null;
}

/** Admin requests: if the login is lost (401), reload the page, which shows the PIN form again. */
async function adminRequest<T>(path: string, body?: unknown, method?: string): Promise<T> {
  try {
    return await request<T>(`/api/admin${path}`, body, method);
  } catch (error) {
    if (error instanceof HttpError && error.status === 401) window.location.reload();
    throw error;
  }
}

export const getMe = () => request<{ time_scale: number }>("/api/admin/me"); // 401 = not logged in
export const login = (pin: string) => request<{ ok: boolean }>("/api/admin/login", { pin });
export const logout = () => request<{ ok: boolean }>("/api/admin/logout", {});

export function previewNextSession(orderLetter: string | null, rotation: number | null) {
  const params = new URLSearchParams();
  if (orderLetter !== null) params.set("order_letter", orderLetter);
  if (rotation !== null) params.set("rotation", String(rotation));
  return adminRequest<NextSession>(`/next-session?${params}`);
}

export const createSession = (orderLetter: string | null, rotation: number | null, isPilot: boolean) =>
  adminRequest<SessionSummary>("/sessions", { order_letter: orderLetter, rotation, is_pilot: isPilot });

export const listSessions = () => adminRequest<SessionSummary[]>("/sessions");
export const getSession = (code: string) => adminRequest<SessionDetail>(`/sessions/${code}`);
export const skipStep = (code: string, stepIndex: number) =>
  adminRequest<SessionSummary>(`/sessions/${code}/skip`, { step_index: stepIndex });
export const deleteSession = (code: string) => adminRequest<{ deleted: string }>(`/sessions/${code}`, undefined, "DELETE");
export const withdrawSession = (code: string, sessionKey: string, pin: string) =>
  adminRequest<{ deleted: string }>(`/sessions/${code}/withdraw`, { session_key: sessionKey, pin });

export const getLlmStatus = () => adminRequest<LlmStatus>("/llm");
export const testLlm = () => adminRequest<LlmTest>("/llm/test", {});

export const EXPORT_FILES = ["participants.csv", "blocks.csv", "attempts.csv", "quiz_items.csv", "events.csv", "responses.csv", "answers.csv", "dump.json"];
export const exportUrl = (fileName: string) => `/api/admin/export/${fileName}`;
