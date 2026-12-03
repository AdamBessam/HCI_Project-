// Calls to the backend API (backend/routes/participant.py).

import type { ClientEvent, RevealedHint, RunResult, SessionState, Texts } from "./types";

const RETRY_DELAY_MS = 2000;

/** The server answered with an error status (404 unknown session, 409 step already submitted, ...). */
export class HttpError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

/** JSON request. Without a body it is a GET, with a body a POST (unless `method` says otherwise). */
export async function request<T>(path: string, body?: unknown, method?: string): Promise<T> {
  const response = await fetch(path, {
    method: method ?? (body === undefined ? "GET" : "POST"),
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    throw new HttpError(response.status, await response.text());
  }
  return (await response.json()) as T;
}

/**
 * Repeat `action` until it succeeds. Network failures and server errors (5xx) are retried;
 * other errors (404, 409, ...) are thrown. `onRetry` is called before each new try.
 */
export async function withRetry<T>(action: () => Promise<T>, onRetry?: () => void): Promise<T> {
  for (;;) {
    try {
      return await action();
    } catch (error) {
      if (error instanceof HttpError && error.status < 500) throw error;
      onRetry?.();
      await new Promise((resolve) => setTimeout(resolve, RETRY_DELAY_MS));
    }
  }
}

export function sessionUrl(token: string, action: string): string {
  return `/api/session/${encodeURIComponent(token)}/${action}`;
}

export interface SubmitBody {
  step_index: number;
  answers?: string[]; // problem steps
  reason?: "submit" | "timeout"; // problem steps
  data?: Record<string, unknown>; // other steps
}

export const getTexts = () => request<Texts>("/api/texts");

export const getState = (token: string) => request<SessionState>(sessionUrl(token, "state"));

/** Submit the current step; the server answers with the next step's state. */
export const submitStep = (token: string, body: SubmitBody) => request<SessionState>(sessionUrl(token, "submit"), body);

export const runCode = (token: string, stepIndex: number, answers: string[]) =>
  request<RunResult>(sessionUrl(token, "run"), { step_index: stepIndex, answers });

export const postEvents = (token: string, events: ClientEvent[]) =>
  request<{ stored: number }>(sessionUrl(token, "events"), { events });

/** Ask the tutor for one hint level. The server checks the block's mode and returns every hint shown so far. */
export const requestHelp = (token: string, stepIndex: number, level: number) =>
  request<{ revealed: RevealedHint[] }>(sessionUrl(token, "help"), {
    step_index: stepIndex,
    level,
    ts_client: Date.now(),
  });
