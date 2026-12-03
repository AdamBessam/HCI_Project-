// Calls to the experimenter API (backend/routes/admin.py) and the shapes it returns.

import { HttpError, request } from "../api";

export type Block = [string, string]; // [version, subtopic]

export interface SessionSummary {
  code: string;
  number: number;
  url: string; // "/s/<token>"
  order_letter: string;
  rotation: number;
  blocks: Block[];
  time_scale: number;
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
  override_score: number | null;
  final_score: number;
  full_program_passed: boolean;
  needs_review: boolean;
  submit_reason: string;
  duration_s: number;
}

export interface SessionDetail extends SessionSummary {
  attempts: AttemptInfo[];
  responses: { step_index: number; step_type: string; block_index: number | null; data: Record<string, unknown> }[];
  block_metrics: Record<string, string | number | boolean | null>[];
}

export interface NextSession {
  number: number;
  code: string;
  default_order_letter: string;
  default_rotation: number;
  order_letter: string;
  rotation: number;
  blocks: Block[];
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

export const createSession = (orderLetter: string | null, rotation: number | null) =>
  adminRequest<SessionSummary>("/sessions", { order_letter: orderLetter, rotation });

export const listSessions = () => adminRequest<SessionSummary[]>("/sessions");
export const getSession = (code: string) => adminRequest<SessionDetail>(`/sessions/${code}`);
export const skipStep = (code: string, stepIndex: number) =>
  adminRequest<SessionSummary>(`/sessions/${code}/skip`, { step_index: stepIndex });
export const deleteSession = (code: string) => adminRequest<{ deleted: string }>(`/sessions/${code}`, undefined, "DELETE");
export const setOverride = (attemptId: number, overrideScore: number | null) =>
  adminRequest<AttemptInfo>(`/attempts/${attemptId}/override`, { override_score: overrideScore }, "PUT");

export const getLlmStatus = () => adminRequest<LlmStatus>("/llm");
export const testLlm = () => adminRequest<LlmTest>("/llm/test", {});

export const EXPORT_FILES = ["participants.csv", "blocks.csv", "attempts.csv", "events.csv", "dump.json"];
export const exportUrl = (fileName: string) => `/api/admin/export/${fileName}`;
